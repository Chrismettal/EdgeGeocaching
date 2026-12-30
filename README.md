# Edge Geocaching

![Logo](/share/icons/hicolor/scalable/apps/edge-caching.svg)

Helper GUI to manage Geocaches on Garmin Edge devices. (Tested on Edge 1050 but no reason it shouldn't work on any other edge device)

Relies on the `Saved Locations` feature to commit downloaded pocket queries onto your Edge.

Super ugly, vibecoded, and mostly shared for reference.

[![License: GPLv3](https://img.shields.io/badge/license-GPLv3-red?style=flat-square)](https://www.gnu.org/licenses/gpl-3.0.html)
[![Donations: Coffee](https://img.shields.io/badge/donations-Coffee-brown?style=flat-square)](https://github.com/Chrismettal#donations)

![Screenshot](/doc/Screenshot.png)

## Requirements

- Python 3.11 or newer, with `tkinter`
- `libmtp` installed as a system library
- The Edge plugged in with its USB cable (in MTP mode, showing the USB Cable on screen)
- A cache list from geocaching.com, pocket query or straight download, as a `*.gpx` or `*.loc` file.

| System          | Command                                                              |
| --------------- | -------------------------------------------------------------------- |
| Debian / Ubuntu | `sudo apt install python3-tk libmtp9t64`                             |
| Fedora / RHEL   | `sudo dnf install python3-tkinter libmtp`                            |
| Arch            | `sudo pacman -S python libmtp` (Arch's `python` already has tkinter) |

## Installation

Run the following in order to install with python. You can delete the repo after.

```sh
git clone https://github.com/chrismettal/EdgeGeocaching
cd EdgeGeocaching
pip install --user .
```

If you don't want to install you can also just run `python3 -m edge_caching` in this repo root.

## Usage

1. Start the app with, should be installed as edge-caching with a `.desktop` file deployed. Alternatively `edge-caching` in terminal.

2. Connect and read from the device with `Read from Edge`

3. Use `Import List` to grab your new geocaches

4. Use the `Keep` Column to select which caches to import, and which existing location to delete from the Edge

5. Hit `Apply` to write the list to your Edge

6. Unplug your device once done. The Edge will ingress the new fit file only after restarting into user mode from MTP mode.

### UI

| Button             | Function                                                                            |
| ------------------ | ----------------------------------------------------------------------------------- |
| **Read from Edge** | Read in all locations currently saved on Edge                                       |
| **Import List**    | File picker to load `.gpx`/`.loc` cache lists from geocaching.com (pocket query or straight download, several files in one go)   |
| **Apply**          | Writes the entire table to the device                                               |
| **Restore backup** | Restores a previously stored backup if something fucked up                          |
| **Clear**          | Wipes the table and the session state back to a fresh start. The Edge is untouched  |

**Import List**, **Apply** and **Restore backup** stay greyed out until **Read from Edge** has been used.

Right-clicking a row opens a menu that stays on screen: click **Save this row as .gpx** in it, and a save dialog opens with `GC8W5EP - <cache name>.gpx` already typed in, so you pick the folder and you may rename the file there. It starts in the folder the last file of this session went to. One row per go, and a file that is already there is replaced. A click anywhere else in the window closes that menu without saving anything.

## Output

- Each cache becomes one saved location named by its **geocache code** (`GC8W5EP`)
- The cache name and its uploader go in the comment field (Visible in the location's details)

## AI Usage

The Sourcecode was mostly done using `Qwen 3.8-Flash-Next` running through `Strata` locally. I've allowed the clanker to list itself as a co-author for their commits.

## Donations

**If you like my work please consider [supporting me](https://github.com/Chrismettal#donations)!**

## License

This work is licensed under a <a rel="GPLlicense" href="https://www.gnu.org/licenses/gpl-3.0.html">GNU GPLv3 License</a>.

 <a rel="GPLlicense" href="https://www.gnu.org/licenses/gpl-3.0.html"><img alt="GPLv3" style="border-width:0" src="https://www.gnu.org/graphics/gplv3-or-later.png" /></a><br />
