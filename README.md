# Edge Caching

Helper GUI to manage Geocaches on Garmin Edge devices.
Relies on the `Saved Locations` feature to commit downloaded pocket queries onto your Edge.

[![License: GPLv3](https://img.shields.io/badge/license-GPLv3-red?style=flat-square)](https://www.gnu.org/licenses/gpl-3.0.html)
[![Donations: Coffee](https://img.shields.io/badge/donations-Coffee-brown?style=flat-square)](https://github.com/Chrismettal#donations)

## Requirements

- Python 3.11 or newer, with `tkinter`
- `libmtp` installed as a system library
- The Edge plugged in with its USB cable
- Your pocket query downloaded from geocaching.com as a `*.loc` file.

| System          | Command                                                              |
| --------------- | -------------------------------------------------------------------- |
| Debian / Ubuntu | `sudo apt install python3-tk libmtp9t64`                             |
| Fedora / RHEL   | `sudo dnf install python3-tkinter libmtp`                            |
| Arch            | `sudo pacman -S python libmtp` (Arch's `python` already has tkinter) |

Optional, for nicer dialogs: the app asks the desktop's own dialog tool for its
file pickers and its yes/no questions - `kdialog` on KDE, `zenity` on GNOME,
`sudo apt install kdialog` / `sudo dnf install kdialog` / `sudo pacman -S kdialog`.
Without either one, the app still works and uses tkinter's own dialogs.

## Usage

1. Start the app with:

```sh
python3 -m edge_caching
```

2. Connect and read from the device with `Read from Edge`

3. Use `Import List` to grab your new geocaches

4. Use the `Keep` Column to select which caches to import, and which existing location to delete from the Edge

5. Hit `Apply` to write the list to your Edge

6. Unplug your device once done. The Edge will ingress the new fit file only after restarting into user mode from MTP mode.

### UI

| Button             | Function                                                                            |
| ------------------ | ----------------------------------------------------------------------------------- |
| **Read from Edge** | Read in all locations currently saved on Edge                                       |
| **Import List**    | File picker to load `.loc` files from geocaching.com (Your downloaded pocket query) |
| **Apply**          | Writes the entire table to the device                                               |
| **Restore backup** | Restores a previously stored backup if something fucked up                          |

**Import List**, **Apply** and **Restore backup** stay greyed out until **Read from Edge** has been used.
The right end of the button row shows `Connected` or `Not connected - Read required`,
reads `Connecting..` while a read is running, and after a send it reads `List sent, unplug Edge` with every button off until you unplug the Edge.

## Install

The commands below assume Arch's own Python, which refuses a plain
`pip install --user` ("externally managed environment"), so the app goes in
through `pipx`:

```sh
pipx install .
```

That puts `edge-caching` in `~/.local/bin` - run it from there, or add that
folder to your PATH.

To get it into your desktop's application menu, install the launcher file
and the icon it points at:

```sh
install -Dm644 share/applications/edge-caching.desktop -t ~/.local/share/applications
install -Dm644 share/icons/hicolor/scalable/apps/edge-caching.svg \
               ~/.local/share/icons/hicolor/scalable/apps/edge-caching.svg
install -Dm644 share/icons/hicolor/48x48/apps/edge-caching.png \
               ~/.local/share/icons/hicolor/48x48/apps/edge-caching.png
update-desktop-database ~/.local/share/applications
```

The desktop session's PATH does not include `~/.local/bin`, so in *your copy*
of the launcher file replace `Exec=edge-caching` with the full path
`~/.local/bin/edge-caching`; the file in this repository stays generic.

## Output

- Each cache becomes one saved location named by its **geocache code** (`GC8W5EP`)
- The cache name and its uploader go in the comment field (Visible in the location's details)

## Donations

**If you like my work please consider [supporting me](https://github.com/Chrismettal#donations)!**

## License

This work is licensed under a <a rel="GPLlicense" href="https://www.gnu.org/licenses/gpl-3.0.html">GNU GPLv3 License</a>.

 <a rel="GPLlicense" href="https://www.gnu.org/licenses/gpl-3.0.html"><img alt="GPLv3" style="border-width:0" src="https://www.gnu.org/graphics/gplv3-or-later.png" /></a><br />
