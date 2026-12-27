# TRSDrive

Google Drive for a TRS-80 Model I or III with [TRS-IO](https://github.com/apuder/TRS-IO): fetch files
from it and send files to it, without taking out the SD card.

| | |
|---|---|
| `trs80/GET.BAS` | on the TRS-80: lists the files and saves the one you pick on disk |
| `trs80/PUT.BAS` | on the TRS-80: sends a file |
| `trsdrive.py` | on a computer in the same home: gives them a folder that Google Drive keeps in sync |

The computer is needed because Google wants https, which TRS-IO doesn't have. Any other folder works
too, with or without Google Drive.

## Set it up
**On the computer** (Windows, Mac or Linux)
1. Install [Python](https://www.python.org/downloads/) 3.8 or later, and
   [Google Drive for desktop](https://www.google.com/drive/download/).
2. Make a folder in Google Drive just for this, for example `TRS80`.
3. Tell TRSDrive about it: `python trsdrive.py setup "G:\My Drive\TRS80"`
4. `python trsdrive.py`, and leave it running. If Windows asks, allow it on **private** networks.

**On the TRS-80,** with Disk BASIC, for example that of LDOS 5.3.1

5. Change `LOCALHOST` in line 30 of `GET.BAS` and `PUT.BAS` to the address that TRSDrive shows.
   Give the computer a fixed address in your router, so that it stays right.
6. Copy `GET.BAS` to the TRS-80 the way you're used to. It can fetch `PUT.BAS`.
7. `BASIC RUN"GET/BAS"` or `BASIC RUN"PUT/BAS"`

## Fetch files
The newest come first. To choose the drive, type a name with it: `PANEL/BAS:1`. Files get names that
fit a TRS-80: `Control Panel.bas` becomes `CONTROLP/BAS`. Text, such as BASIC programs, gets the line
ends of a TRS-80. Programs (`.cmd`) and everything else stay as they are. Google's own documents
aren't listed, as they're only links: download them as plain text first.

## Send files
Type the name of a file, or `DIR` or `DIR :1` to see what's on a disk. A file can be up to 65535
characters. Save a BASIC program with `SAVE"NAME/BAS",A` to be able to read and change it on a PC.

It asks before it replaces a file. The old one goes to the subfolder `Replaced`, with the date and time
in its name. In Google Drive, nothing is ever deleted.

## Safety
There's no password: everyone on the home network can fetch, add and replace files in that folder, so
keep only files for the TRS-80 in it. Callers from outside are refused. Don't forward the port (8089)
in your router. Subfolders and the rest of Google Drive aren't shared.

## On a Raspberry Pi
It has no Google Drive program, but [rclone](https://rclone.org/drive/) can do it (not tried yet). After
`rclone config` and `rclone bisync --resync gdrive:TRS80 /home/pi/TRS80` once, add to `crontab -e`:

```
@reboot python3 /home/pi/trsdrive/trsdrive.py >/tmp/trsdrive.log 2>&1
*/5 * * * * rclone bisync gdrive:TRS80 /home/pi/TRS80
```

## Test
`python tests/test_trsdrive.py` tests `trsdrive.py`. `tests/ldos.py` runs the BASIC programs under LDOS
in [TRS-IO-Emulator](https://github.com/BPC-Inc/TRS-IO-Emulator), and tells what it needs.
