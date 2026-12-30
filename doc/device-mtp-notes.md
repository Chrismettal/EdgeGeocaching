# Talking to the Edge over MTP: measured device notes

Every fact below was measured on the unit (Edge 1050, firmware 3322) through
libmtp 1.1.23. `edge_caching/device.py` encodes the same things. Where a fact
is a decision rather than a measurement, it says so - the decision record is
[`../AGENTS.md`](../AGENTS.md).

## Transport

* The Edge exposes **no mountable filesystem**: every read and write goes over
  the device's transfer protocol, MTP, the same one Windows Explorer uses when
  you plug the unit in. Python does not implement MTP, so the app drives the
  system's **libmtp** through `ctypes`. Never through `lsblk` or `udisksctl`;
  `jmtpfs` is out (not packaged on this host, and third-party repos are
  discouraged there).
* The unit's VID/PID is not in libmtp's table, yet it is listed - Manufacturer
  Garmin, Model Edge 1050, firmware 3322 - because the MTP interface string
  identifies it. `mtp-detect`, `mtp-filetree` and `mtp-getfile` all worked
  with the desktop file manager open.
* libmtp reads the C library's locale, so the app fixes the locale **for its
  own process** before libmtp initialises. Nothing in the user's locale setup
  is touched.
* libmtp has no FIT file type: its enum ends at `LIBMTP_FILETYPE_UNKNOWN = 44`
  and `find_filetype` assigns that to `.fit`. The Edge accepted the upload with
  it, so 44 works for sending. Whether the device's boot-time parser cares about
  the type tag at all, or only the name and extension, is untested.

## Opening the device

`LIBMTP_Detect_Raw_Devices` then `LIBMTP_Open_Raw_Device_Uncached`, always
**uncached**: the cached route is the KDE desktop's device object, and it
refuses `LIBMTP_Get_Files_And_Folders` ("tried to use LIBMTP_Get_Files_And_Folders
on a cached device!"). A KDE MTP service can hold the device; the app detects
that and tells you what to do. It never works around it silently, and it never
closes your file manager. On the development host nothing ever held the unit,
so that branch has never run - it exists, untested by design.

**Device hazard, measured:** a watcher that waited for the unit to reappear
after a replug and then listed it seconds later crashed the Edge. So: no
auto-connect, no reconnect loop, no timer-driven re-read anywhere. One explicit
session per user action, each closing its own device, and the tkinter freeze
during a session is accepted.

## Listing, ids and handles

* The folder tree is walked with the same call used for files:
  `LIBMTP_Get_Files_And_Folders(dev, storage_id, folder_id)` with **folder id
  0** returns the whole index (measured: 1247 entries, folders included).
  `LIBMTP_Get_Folder_List` returns NULL on an uncached device, the header's
  root sentinel `0xffffffff` returned only the two storage roots, and
  `LIBMTP_Get_Filelisting` is deprecated and returned 0 items.
* `mtp-sendfile` is **broken on this unit**: it resolves a remote path by
  enumerating every object's metadata, and this Edge rejects that
  (`error 02fe: get_all_metadata_fast(): could not get proplist of all objects`),
  failing with 2009 even though `mtp-newfolder` succeeds. So objects are always
  sent with **explicit handles** - `LIBMTP_Send_File_From_File` with a filled-in
  `LIBMTP_file_t` whose `parent_id`, `storage_id`, `filename` and `filetype`
  you set yourself.
* Storage ids come from `LIBMTP_Get_Storage` plus a raw byte read of
  `LIBMTP_mtpdevice_struct::storage` (offset 24) and `LIBMTP_devicestorage_struct`
  (72 bytes: id at 0, `StorageDescription` at 40, `VolumeIdentifier` at 48,
  `next` at 56) through `ctypes.string_at`. Mirroring those two structs with
  `ctypes.Structure` **segfaulted this process**; the file struct and the raw
  device struct mirror fine, so the workaround is specific to these two.
* In `LIBMTP_file_struct` the `next` field must be typed
  `POINTER(_FileStruct)`: a `c_void_p` there yields an int and the linked-list
  walk dies with `'int' object has no attribute 'contents'`.
* **Folder and object ids shift between sessions, and ids of deleted objects
  get reused.** Nothing is remembered across runs: each session re-lists.
  Folders used in measurements: `GARMIN` 1, storage `Internal Storage`
  0x00010001, `GARMIN/Locations` 23, `GARMIN/NewFiles` 43.

## Where a file may be written

| Folder | Read | Create | Delete |
| --- | --- | --- | --- |
| `GARMIN/Locations` | yes | no: `PTP Layer error 200f: ACCESS DENIED` | yes |
| `GARMIN/NewFiles` | yes | yes | - |

So the removal route, measured end to end: **delete the
`GARMIN/Locations/Locations.fit` object over MTP, then send the rewritten
file to the inbox.** After `LIBMTP_Delete_Object` the folder re-listed empty
in the same session, which is the check the app runs before pushing anything:
a silent failure would merge the new file into the records meant to die.

## What the inbox does with the file

Measured, and the reason the app's plan is delete-then-push rather than push:

* An 8-record file whose codes were disjoint from the 20 already on the unit
  took the unit from 20 to **28** saved locations, and the file read back held
  28 records: the inbox **adds**.
* A later test pushed the device's own 8 Ahrtalbahn records as the whole file,
  expecting the 28 to fall to 8. The screen still showed **28**: omission does
  not delete. A whole-file rewrite is only half a sync; the other half is the
  delete above.
* After a real Apply (delete verified, then inbox push) and one unplug, the
  saved-locations screen showed **exactly the new list** - 20 records, nothing
  stale - and the file read back held exactly the 20 pushed (field 254 renumbered
  0..19 in the unit's own order).
* The read-back file is **not byte-identical** to what was sent: the unit
  re-orders the records and renumbers field 254, so checksums differ while the
  record set is the same. Compare by code set.
* Open question, still unmeasured: what a merge does with a code it already
  has. Once reading off the bytes suggested the unit **keeps its own record**
  (one pushed record kept the unit's latitude, one semicircle off the list's).
  Not blocking, because the apply path deletes the file first, so updates land
  as new records; it only decides whether a push alone can ever re-point
  something.

## What a failed publish reports

Three device reports are open, and nothing was changed to "fix" them blind:
saved locations missing from the table after a read, a publish refused after
most of the read list was unchecked, and a publish refused when the whole list
was unchecked. Every `Locations.fit` kept under `_gitignored/device-run/`
parses message by message and round-trips byte-identically through the writer,
so none of the three is reproducible from the local artifacts, and the answer
has to come from the unit.

What the app now puts on the status line so a run can be read on the screen:

* A read names the file's byte size and, when the file's own reading left
  anything out, what it left out; and when the file holds one Name twice it
  says so, because the table has one row per Name and a record that collapses
  is exactly the "missing from the table" symptom.
* A send that fails names the byte count it offered, the local file's path
  and the folder, with libmtp's error stack appended verbatim
  (`Error (ptp/cms 17) ...`, `PTP Layer error ...`, `LIBMTP error ...`).
* After a failed send the inbox is listed again **in the same session**, and
  what it holds is appended: a half object is the only sign this window has
  that a push did not land, and no second session is opened to look.
* A push that fails **after** the delete names the backup file to send back,
  because at that point the unit's own file is gone: the line spells out
  "unplug the Edge, then send <backup> back with Restore backup".
* A send that succeeded is checked against the inbox listing taken in the
  same session: if `Locations.fit` is absent or a different length than the
  bytes sent, the line says so. It is a report, not a gate.
* `EDGE_CACHING_MTP_DEBUG=1` in the environment of a run started from a
  terminal turns on libmtp's own trace (`LIBMTP_Set_Debug(0xFF)` before
  `LIBMTP_Init`), so the PTP and USB chatter of the refused command lands on
  stderr next to the app's line.

One probe was measured while looking for the publish failures: sending a
whole `Locations.fit` into `GARMIN/Locations` (folder 40 in that session,
`GARMIN` folder 1) is refused outright - `PTP Layer error 200f: ACCESS DENIED`
with storage id `0x00010001`, and the same refusal with storage id `0`, so no
storage choice makes that folder accept a new object. That is the folder rule
measured before, re-measured here; it says nothing about the inbox failures,
which is where the app sends.

## Around the write

* Files written to the device are only indexed when the device is unplugged,
  so the loop ends with an unplug instead of a re-read.
* The device's file is downloaded and parsed **before** the delete, so a boot
  that comes back wrong can be re-opened in a new session.
* Nothing re-reads the unit afterwards to confirm the boot: the file is checked
  before it is sent and the delete is verified in the same session. Whether the
  unit keeps a previous `Locations.fit` in `Debug/Backup` is parked - the app's
  own downloaded copy is the rollback.
