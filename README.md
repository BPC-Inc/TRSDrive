# TRSDrive

Google Drive for a TRS-80 Model I or III with [TRS-IO](https://github.com/apuder/TRS-IO): fetch files
from it and send files to it, without taking out the SD card.

| | |
|---|---|
| `trs80/GET.BAS` | on the TRS-80: lists the files and saves the one you pick on disk |
| `trs80/PUT.BAS` | on the TRS-80: sends a file |
| `windows/` | on a Windows PC in the same home: an app that gives them a folder that Google Drive keeps in sync |
| `trsdrive.py` | what the app runs on. By itself it does the same without a window, on any computer with Python |

The computer is needed because Google wants https, which TRS-IO doesn't have. Any other folder works
too, with or without Google Drive.

## Set it up on Windows
1. Install [Google Drive for desktop](https://www.google.com/drive/download/) and sign in.
2. Run `TRSDrive-Setup.exe` (Windows 10 or 11, 64-bit). Windows doesn't know who made it, so it may warn you:
   choose **More info**, then **Run anyway**.
3. In TRSDrive, choose **Use G:\My Drive\TRS80**, or another folder just for this.
4. Choose **Put GET and PUT in the folder**. They get the address of your PC filled in. Give the PC a
   fixed address in your router, so that it stays right. TRSDrive tells you when it has changed.
5. Copy `GET.BAS` to the TRS-80 the way you're used to. It can fetch `PUT.BAS`.
6. On the TRS-80, with Disk BASIC, for example that of LDOS 5.3.1: `BASIC RUN"GET/BAS"` or `BASIC RUN"PUT/BAS"`

Closing the window leaves TRSDrive running next to the clock. Right-click it there to quit. The PC has to be
on and awake when the TRS-80 needs it.

If the TRS-80 can't reach the PC, check that Windows calls your home network **Private** (Settings >
Network & internet). The installer lets the TRS-80 through the firewall on private networks only.

## Set it up without the app
1. Install [Python](https://www.python.org/downloads/) 3.8 or later.
2. `python trsdrive.py setup "G:\My Drive\TRS80"`, with your own folder. The app and this share their settings.
3. `python trsdrive.py`, and leave it running. If Windows asks, allow it on **private** networks.
4. Change `LOCALHOST` in line 30 of `GET.BAS` and `PUT.BAS` to the address that it shows.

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

## Build and test
GitHub makes `TRSDrive-Setup.exe` for each change, on Windows, and also installs, uses and removes it there. It's
under Actions, in the newest run. To make it yourself: `powershell -ExecutionPolicy Bypass -File windows\build.ps1`

| Test | What it tests |
|---|---|
| `python tests/test_trsdrive.py` | `trsdrive.py` |
| `python tests/test_app.py` | the window of the app |
| `python tests/installed.py` | the installer, on a Windows computer to try things on |
| `python tests/ldos.py` | the BASIC programs under LDOS in [TRS-IO-Emulator](https://github.com/BPC-Inc/TRS-IO-Emulator), with or without the app. It tells what it needs |
