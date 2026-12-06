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

Both pieces come from your package manager - nothing is installed with `pip`,
and no Garmin SDK is needed:

| System          | Command                                                             |
| --------------- | ----------------------------------------------------------------- |
| Debian / Ubuntu | `sudo apt install python3-tk libmtp9t64`                          |
| Fedora / RHEL   | `sudo dnf install python3-tkinter libmtp`                         |
| openSUSE        | `sudo zypper install python3-tk libmtp9`                           |
| Arch            | `sudo pacman -S python libmtp` (Arch's `python` already has tkinter) |

Older Debian and Ubuntu releases call the library package `libmtp9`; the
device rules the library needs come along with it on every one of these.

## How to run

```sh
python3 -m edge_caching
```

| Button             | Function                                                                            |
| ------------------ | ----------------------------------------------------------------------------------- |
| **Read from Edge** | Read in all locations currently saved on Edge                                       |
| **Import List**    | File picker to load `.loc` files from geocaching.com (Your downloaded pocket query) |
| **Apply**          | Writes the entire table to the device                                               |
| **Restore backup** | Restores a previously stored backup if something fucked up                          |

## Output

- Each cache becomes one saved location named by its **geocache code** (`GC8W5EP`)
- The cache name and its uploader go in the comment field (Visible in the location's details)

## Donations

**If you like my work please consider [supporting me](https://github.com/Chrismettal#donations)!**

## License

This work is licensed under a <a rel="GPLlicense" href="https://www.gnu.org/licenses/gpl-3.0.html">GNU GPLv3 License</a>.

 <a rel="GPLlicense" href="https://www.gnu.org/licenses/gpl-3.0.html"><img alt="GPLv3" style="border-width:0" src="https://www.gnu.org/graphics/gplv3-or-later.png" /></a><br />
