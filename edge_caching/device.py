"""The device layer: libmtp 1.1.23 over ctypes, nothing else.

Why this shape (all measured on the unit, see AGENTS.md):

* The Edge 1050 exposes no mountable filesystem; every file operation goes over
  MTP. libmtp is already installed on this host, so the app uses it through
  ``ctypes``.
* ``mtp-sendfile`` is unusable: it enumerates the metadata of every object to
  resolve a remote path and this Edge rejects that. So objects are always sent
  with **explicit handles** - parent folder id, storage id, name - never by
  remote path.
* The device refuses object creation inside ``GARMIN/Locations``
  (``ACCESS DENIED``). The inbox ``GARMIN/NewFiles`` accepts it; the device
  absorbs the file at its next boot. The Locations folder is still the place
  files are *read* from - and measured: it allows *deletion*, which is how
  removal works (see :meth:`Device.delete_file`).
* The device is opened **uncached** (detect raw device, then open it): the
  cached route is the one the KDE desktop's MTP service uses, and a cached
  device refuses ``LIBMTP_Get_Files_And_Folders`` outright with
  "tried to use LIBMTP_Get_Files_And_Folders on a cached device!".
* libmtp reads the C library's locale, so it is fixed for this process before
  libmtp initialises. Nothing on the user's system is touched.
* A KDE desktop service can hold the device; the app detects that and instructs
  - it never works around it silently and never closes the user's file manager.
"""

from __future__ import annotations

import ctypes as C
import os
import struct
import tempfile

FTYPE_FOLDER = 0
FTYPE_UNKNOWN = 44  # what libmtp assigns to ".fit"; the Edge stores with it
LC_ALL = 6  # the C library's category constant

# Offsets inside libmtp's public structs, from /usr/include/libmtp.h.
DEVICE_STRUCT_READ = 32  # bytes of LIBMTP_mtpdevice_struct to read
STORAGE_AT = 24  # LIBMTP_mtpdevice_struct::storage
STORAGE_STRUCT_READ = 72  # sizeof LIBMTP_devicestorage_struct
STORAGE_NEXT_AT = 56  # ::next (StorageDescription @40, ::VolumeIdentifier @48)


class DeviceError(Exception):
    """An MTP operation failed; the message carries libmtp's own error text."""


def _libc_setlocale_utf8():
    """Fix the locale for this process only (libmtp reads the C locale)."""

    libc = C.CDLL(None)
    libc.setlocale(C.c_int(LC_ALL), b"C.UTF-8")
    os.environ["LC_ALL"] = "C.UTF-8"


_LIBMTP = None


def _load_libmtp():
    # The bare libmtp.so is the linker name: Arch ships it in the one libmtp
    # package, Debian's libmtp9t64 and Fedora's libmtp ship only the versioned
    # soname, so both names are tried before the absolute paths.
    global _LIBMTP
    if _LIBMTP is not None:
        return _LIBMTP
    for candidate in ("libmtp.so", "libmtp.so.9", "/usr/lib/libmtp.so",
                      "/usr/lib64/libmtp.so"):
        try:
            _LIBMTP = C.CDLL(candidate)
            return _LIBMTP
        except OSError:
            continue
    raise DeviceError("libmtp is not installed (package libmtp)")


def _mtp_debug(lib):
    """libmtp's own diagnostics, on only when the user asks for them.

    A send that the device refuses needs libmtp's side of it, which this app
    otherwise keeps to the one error-stack line: with ``EDGE_CACHING_MTP_DEBUG``
    set in the environment the library's own PTP and USB trace goes to this
    process's stderr, so a run started from a terminal shows what was asked and
    what came back. Set before ``LIBMTP_Init``, so the library's startup lines
    are in it too. Off by default: it is a knob for a failed publish, not a
    second status line.
    """

    if not os.environ.get("EDGE_CACHING_MTP_DEBUG"):
        return
    setter = lib.LIBMTP_Set_Debug
    setter.restype = C.c_int
    setter.argtypes = [C.c_int]
    setter(0xFF)  # LIBMTP_DEBUG_ALL in the header: PTP, playlists, USB, data


class _FileStruct(C.Structure):
    pass


_FileStruct._fields_ = [
    ("item_id", C.c_uint32),
    ("parent_id", C.c_uint32),
    ("storage_id", C.c_uint32),
    ("filename", C.c_char_p),
    ("filesize", C.c_uint64),
    ("modificationdate", C.c_long),
    ("filetype", C.c_int32),
    ("next", C.POINTER(_FileStruct)),
]


class _DeviceEntryStruct(C.Structure):
    _fields_ = [
        ("vendor", C.c_char_p),
        ("vendor_id", C.c_uint16),
        ("product", C.c_char_p),
        ("product_id", C.c_uint16),
        ("device_flags", C.c_uint32),
    ]


class _RawDeviceStruct(C.Structure):
    _fields_ = [
        ("entry", _DeviceEntryStruct),
        ("bus_location", C.c_uint32),
        ("devnum", C.c_uint8),
    ]


def _detect_raw_devices(lib):
    """The bus enumeration ``connect`` starts with: nothing is opened here."""

    detect = lib.LIBMTP_Detect_Raw_Devices
    detect.restype = C.c_int32
    detect.argtypes = [C.POINTER(C.POINTER(_RawDeviceStruct)),
                       C.POINTER(C.c_int32)]
    array = C.POINTER(_RawDeviceStruct)()
    count = C.c_int32(0)
    detect(C.byref(array), C.byref(count))
    return array, count


def edge_on_bus() -> bool:
    """Is an MTP device still on the bus? No session, no folder listing.

    The only device check this app runs outside an MTP session, and the GUI
    calls it from one place: the poll that waits out ``List sent, unplug Edge``.
    The crash measured in ``AGENTS.md`` came from opening the unit and listing
    it seconds after a replug, which this is not - the handle is the same
    ``LIBMTP_Detect_Raw_Devices`` call ``connect`` makes first. The caveat read
    off libmtp's own detect path: for a device whose VID/PID is not in its table
    - this Edge - the enumeration reads the USB interface descriptors for the
    MTP string, so the bus is looked at, not merely counted.
    """

    _libc_setlocale_utf8()
    lib = _load_libmtp()
    lib.LIBMTP_Init()
    array, count = _detect_raw_devices(lib)
    return bool(count.value and array)


class Device:
    """One connected Edge, addressed by ids resolved in this session."""

    def __init__(self, lib, dev, raw=None):
        self.lib = lib
        self.dev = dev
        self._raw = raw  # must stay referenced while the device is open

    @classmethod
    def connect(cls):
        """Open the Edge without going through the desktop's device cache."""

        _libc_setlocale_utf8()
        lib = _load_libmtp()
        _mtp_debug(lib)  # only the sessions: the unplug poll stays quiet
        lib.LIBMTP_Init()

        array, count = _detect_raw_devices(lib)
        if not count.value or not array:
            raise DeviceError(
                "no MTP device found. Is the Edge plugged in? If the KDE "
                "desktop's MTP service is holding the device, it must be stopped "
                "before this app can connect - close it yourself, this app will "
                "not do it for you."
            )

        open_uncached = lib.LIBMTP_Open_Raw_Device_Uncached
        open_uncached.restype = C.c_void_p
        open_uncached.argtypes = [C.POINTER(_RawDeviceStruct)]
        dev = open_uncached(array)
        if not dev:
            raise DeviceError(
                "the Edge is on the bus but could not be opened; something else "
                "is holding it (usually the KDE MTP service). Stop that yourself: "
                "this app does not close the file manager for you."
            )
        return cls(lib, dev, raw=(array, count))

    def _decl(self, name, restype, *argtypes):
        fn = getattr(self.lib, name)
        fn.restype = restype
        fn.argtypes = [C.c_void_p] + list(argtypes)
        return fn

    def _check(self, rc, what):
        """One libmtp return code, turned into this app's own error.

        :meth:`_error_text` dumps the error stack, so it must be read right
        after the call it reports on - which is why every call in this class
        runs through here instead of checking its own code.
        """

        if not rc:
            return
        raise DeviceError(f"{what} failed ({rc}): {self._error_text()}")

    def _walk(self, head):
        """Follow a linked list of _FileStruct from the C side."""

        items, node = [], head
        while node:
            f = node.contents
            items.append(
                {
                    "item_id": f.item_id,
                    "parent_id": f.parent_id,
                    "storage_id": f.storage_id,
                    "name": f.filename.decode("utf-8", "replace"),
                    "filesize": f.filesize,
                    "filetype": f.filetype,
                }
            )
            node = f.next
        return items

    def list_children(self, folder_id, storage_id):
        """Files and folders under one folder id in one storage.

        Folder id 0 is the tree root, which returns the whole index in one
        call; anything else yields that folder's own children.
        """

        fn = self._decl(
            "LIBMTP_Get_Files_And_Folders", C.POINTER(_FileStruct),
            C.c_uint32, C.c_uint32,
        )
        head = fn(self.dev, storage_id, folder_id)
        items = self._walk(head)
        if not items:
            text = self._error_text()
            if "cached device" in text:
                raise DeviceError(
                    "libmtp served a cached device: the KDE desktop's MTP "
                    "session is holding the Edge. Stop it, then reconnect - "
                    "this app does not close the file manager for you."
                )
            if text and text != "(no text)":
                raise DeviceError(f"listing folder {folder_id} failed: {text}")
        return items

    def storages(self):
        """The device's storages: ``Internal Storage`` (measured id 0x10001).

        ``LIBMTP_Get_Storage`` builds the list; the public
        ``LIBMTP_mtpdevice_struct`` / ``LIBMTP_devicestorage_struct`` fields
        are then read as raw bytes with :func:`ctypes.string_at`. Mirroring
        those two structs with :class:`ctypes.Structure` and dereferencing
        segfaulted the process on this host (the file and raw-device structs
        mirror fine), so the byte offsets from the header are used instead.
        """

        prep = self._decl("LIBMTP_Get_Storage", C.c_int, C.c_int)
        self._check(prep(self.dev, 0), "reading the storage list")
        address = struct.unpack_from(
            "<Q", C.string_at(self.dev, DEVICE_STRUCT_READ), STORAGE_AT
        )[0]
        out = []
        while address:
            blob = C.string_at(address, STORAGE_STRUCT_READ)
            out.append({"storage_id": struct.unpack_from("<I", blob, 0)[0]})
            address = struct.unpack_from("<Q", blob, STORAGE_NEXT_AT)[0]
        if not out:
            raise DeviceError("the device reported no storage at all")
        return out

    def listing(self):
        """Every file and folder the device indexes, flat.

        Folder id 0 is what works on this unit: one call hands back the whole
        index (measured: 1247 entries, including folders). The header's own
        root sentinel ``LIBMTP_FILES_AND_FOLDERS_ROOT`` (0xffffffff) returned
        only the two storage roots here, so it is not used. Ids shift between
        sessions, so this is re-read rather than remembered across runs.
        """

        return self.list_children(0, self.storages()[0]["storage_id"])

    def resolve_folder(self, *names, items):
        """Walk ``Garmin``/``Locations`` etc. by name; ids are never hardcoded.

        Matching is case-folded: the folder metadata's own capitalisation is
        ``Garmin`` and ``NewFiles``, while the filetree display shows them in
        upper case, so a case-sensitive compare finds nothing.
        """

        current = None
        for name in names:
            folded = name.casefold()
            found = None
            for f in items:
                if f["filetype"] != FTYPE_FOLDER:
                    continue
                if f["name"].casefold() == folded and (
                    current is None or f["parent_id"] == current["item_id"]
                ):
                    found = f
                    break
            if found is None:
                raise DeviceError(
                    "folder %s not found on the device" % "/".join(names))
            current = found
        return current

    def children_of(self, parent_id, items):
        """The files and folders inside one folder, from a full listing.

        The listing is passed in, not re-fetched: walking the 1247-entry index
        costs a full MTP round trip, and a session that resolves two folders and
        then looks inside both should read the tree once.
        """

        return [i for i in items if i["parent_id"] == parent_id]

    def describe(self):
        """What the device says it is, for the debug box's header line."""

        parts = []
        for fn in ("LIBMTP_Get_Manufacturername", "LIBMTP_Get_Modelname"):
            getter = getattr(self.lib, fn)
            getter.restype = C.c_char_p
            getter.argtypes = [C.c_void_p]
            value = getter(self.dev)
            if value:
                parts.append(value.decode("utf-8", "replace"))
        return " ".join(parts) or "(unnamed MTP device)"

    def get_file(self, object_id, local_path):
        """Download one object to a local file (byte-exact, no unplug needed)."""

        fn = self._decl(
            "LIBMTP_Get_File_To_File", C.c_int, C.c_uint32, C.c_char_p,
            C.c_void_p, C.c_void_p,
        )
        self._check(
            fn(self.dev, object_id, os.fsencode(local_path), None, None),
            f"getting file {object_id}")

    def send_file(self, local_path, parent_id, storage_id, remote_name):
        """Upload a local file into a folder, with explicit handles.

        Never use libmtp's remote-path resolution: this Edge rejects the
        metadata enumeration it is built on (``mtp-sendfile`` fails with 2009
        for that reason), so ``parent_id``, ``storage_id``, ``filename`` and
        ``filetype`` are filled into the struct by hand.
        """

        fn = self._decl(
            "LIBMTP_Send_File_From_File", C.c_int, C.c_char_p,
            C.POINTER(_FileStruct), C.c_void_p, C.c_void_p,
        )
        meta = _FileStruct()
        meta.item_id = 0
        meta.parent_id = parent_id
        meta.storage_id = storage_id
        meta.filename = os.fsencode(remote_name)
        meta.filesize = size = os.path.getsize(local_path)
        meta.modificationdate = int(os.path.getmtime(local_path))
        meta.filetype = FTYPE_UNKNOWN
        meta.next = None
        # the byte count and the local file are in the failure line on purpose:
        # a publish this Edge refuses is worth reading against the bytes that
        # were offered, and the file is kept, so both stay available after the
        # run - see the status line the GUI builds from this message.
        self._check(
            fn(self.dev, os.fsencode(local_path), C.pointer(meta), None, None),
            f"sending {remote_name} ({size} bytes, {local_path}) to folder "
            f"{parent_id}")

    def delete_object(self, object_id):
        """Delete one object. The proof it went is the caller's re-list."""

        fn = self._decl("LIBMTP_Delete_Object", C.c_int, C.c_uint32)
        self._check(fn(self.dev, object_id), f"deleting object {object_id}")

    def delete_file(self, folder, name):
        """Delete one named file on the device and prove it went.

        Measured on this Edge: ``GARMIN/Locations`` refuses object *creation*
        (``PTP Layer error 200f: ACCESS DENIED``) and allows *deletion* -
        after ``LIBMTP_Delete_Object`` the folder was listed again in the same
        session and held nothing.

        The re-list is not decoration. The inbox file **merges** (measured),
        so a delete that quietly failed would leave the old records on the
        unit and the push that follows would merge into them. Raises
        :class:`DeviceError` when the folder still holds the name, so the
        caller can abort before sending anything.
        """

        items = self.listing()
        targets = [i for i in self.children_of(folder["item_id"], items)
                   if i["name"] == name]
        for item in targets:
            self.delete_object(item["item_id"])
        left = [i for i in self.children_of(folder["item_id"], self.listing())
                if i["name"] == name]
        if left:
            raise DeviceError(
                f"deleted {name} and {folder['name']} still holds it "
                f"(objects {[i['item_id'] for i in left]}): refusing to push a "
                "rewrite, because the inbox file merges into what is already "
                "on the unit")
        return [i["item_id"] for i in targets]

    def _error_text(self):
        """libmtp's error stack, printed by its own function, captured."""

        fn = self._decl("LIBMTP_Dump_Errorstack", None)
        with tempfile.TemporaryFile() as sink:
            real = os.dup(2)
            os.dup(sink.fileno(), 2)
            try:
                fn(self.dev)
            finally:
                os.dup(real, 2)
                os.close(real)
            sink.seek(0)
            return sink.read().decode("utf-8", "replace").strip() or "(no text)"

    def close(self):
        if self.dev:
            fn = self._decl("LIBMTP_Release_Device", None)
            fn(self.dev)
            self.dev = None
