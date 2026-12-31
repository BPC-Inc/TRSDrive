# TRSDrive

By Steve Brown of 80retro.com with a solid assist from Claude.

Google Drive for a TRS-80 Model I or III with [TRS-IO](https://github.com/apuder/TRS-IO): fetch files
from it and send files to it, without taking out the SD card.

| | |
|---|---|
| `trs80/DRIVE.CMD` | on the TRS-80, with LDOS 5, NEWDOS/80 or DOSPLUS: lists the files, gets them and sends them |
| `trs80/GET.BAS` | gets files in BASIC. You need it once, to get `DRIVE.CMD` |
| `trs80/PUT.BAS` | sends files in BASIC, for what can't run `DRIVE` |
| `windows/` | on a Windows PC or a Mac in the same home: an app that gives them a folder that Google Drive keeps in sync |
| `mac/` | what makes a Mac program of it |
| `pi/` | sets it up on a Raspberry Pi, with or without Google Drive |
| `trsdrive.py` | what the app runs on. By itself it does the same without a window, on any computer with Python |

The computer is needed because Google wants https, which TRS-IO doesn't have. Any other folder works
too, with or without Google Drive.

## Set it up on Windows
1. Install [Google Drive for desktop](https://www.google.com/drive/download/) and sign in.
2. Download `TRSDrive-Setup.exe` from the [newest release](../../releases/latest) and run it (Windows 10 or 11, 64-bit). Windows doesn't know who made it, so it may warn you:
   choose **More info**, then **Run anyway**.
   If Smart App Control blocks it, use [Python](https://www.python.org/downloads/) instead: unzip `TRSDrive-Python.zip`,
   from the same page, to a folder where it can stay, and double-click `TRSDrive.pyw`. It's the same app. Everything it runs is signed.
3. In TRSDrive, choose **Use G:\My Drive\TRS80**, or another folder just for this.
4. Choose **Put DRIVE in the folder**. `DRIVE.CMD` gets the address of your PC filled in. Give the PC a fixed
   address in your router, so that it stays right. TRSDrive tells you when it has changed.
5. Only the first time: change `LOCALHOST` in line 30 of `trs80/GET.BAS` to the address that TRSDrive shows, and
   copy that file to the TRS-80 the way you're used to. With Disk BASIC, for example that of LDOS 5.3.1, type
   `BASIC RUN"GET/BAS"` and get `DRIVE/CMD`.
6. From then on, type `DRIVE` at `LDOS Ready`, `NEWDOS/80 READY` or `DOS PLUS`.

Closing the window leaves TRSDrive running next to the clock. Right-click it there to quit. The PC has to be
on and awake when the TRS-80 needs it.

If the TRS-80 can't reach the PC, check that Windows calls your home network **Private** (Settings >
Network & internet). The installer lets the TRS-80 through the firewall on private networks only.

## Set it up on a Mac
Nobody has used this with a real Google Drive or a real TRS-80 yet, only on a test Mac without them.

1. Install [Google Drive for desktop](https://www.google.com/drive/download/) and sign in.
2. Download `TRSDrive.dmg` from the [newest release](../../releases/latest), open it, drag TRSDrive to Applications, and open it there. It's for Apple silicon and Intel.
3. macOS says that it can't check the program, as Apple wants a paid account for that. Close that message, open
   **System Settings > Privacy & Security**, scroll down to Security and choose **Open Anyway**. That's only the
   first time for each version. The button is there for about an hour after you tried to open it.
4. In TRSDrive, choose **Use TRS80 in Google Drive**, or another folder just for this.
   If macOS asks whether TRSDrive may use those files, or accept incoming connections, allow it.
5. Go on with step 4 for Windows. Where that says PC, it's your Mac.

Closing the window leaves TRSDrive running. Click it in the Dock to see it again, and choose **Quit** there to stop
it. The Mac has to be on and awake when the TRS-80 needs it. Before you throw TRSDrive away, turn off **Start TRSDrive
when I log in**.

If the TRS-80 can't reach the Mac, look in **System Settings > Network > Firewall > Options**: TRSDrive has to be
allowed there, and **Block all incoming connections** has to be off.

With [Python](https://www.python.org/downloads/macos/) from python.org it also runs without step 3: unzip
`TRSDrive-Python.zip` from the [newest release](../../releases/latest) and type `python3 TRSDrive.pyw` in that folder in Terminal.

## Set it up on a Raspberry Pi
Then no PC or Mac has to be on. The files are in a folder on the Pi that you can open from Windows, and Google Drive is an
extra that you can add or leave out. It's made for a Pi Zero 2 W, which only has 2.4 GHz Wi-Fi. Nobody has
tried it on a real Pi yet, only on Linux test computers.

1. On the PC, write the SD card with [Raspberry Pi Imager](https://www.raspberrypi.com/software/). Choose your Pi and
   **Raspberry Pi OS Lite (64-bit)**, under **Raspberry Pi OS (other)**. At **Customisation**, set the hostname to
   `trsdrive`, make a user and a password, fill in your Wi-Fi, and turn on SSH with a password.
2. Put the card in the Pi and give it power. The first start takes a few minutes. Then type in a Command Prompt on the PC,
   with your own user: `ssh steve@trsdrive.local`
3. Type there:
   ```
   curl -LO https://github.com/BPC-Inc/TRSDrive/releases/latest/download/TRSDrive-Pi.zip
   python3 -m zipfile -e TRSDrive-Pi.zip .
   bash TRSDrive/pi/setup.sh
   ```
   It asks for a password for opening the folder from Windows, and at the end it shows the address of the Pi.
4. In `DRIVE` on the TRS-80, press A and type that address. If you don't have `DRIVE` there yet, see step 5 for Windows,
   with the address of the Pi. `GET.BAS` is in `TRSDrive/trs80`.
5. In File Explorer, open `\\` with the address and `\TRS80`, and drag files into it.

Give the Pi a fixed address in your router. It starts TRSDrive by itself. For a new version, do step 3 again.
`DRIVE WAIT` has nothing to wait for on a Pi: put the files in the folder and get them with `DRIVE`.

### Google Drive on the Pi
Google has no Drive program for a Pi, so [rclone](https://rclone.org/drive/) does it, about every 2 minutes. Google wants
you to make your own key for that, which is free:

1. Follow [rclone's steps](https://rclone.org/drive/#making-your-own-client-id) until you have a client ID and a secret. Don't
   skip **Publish app**: without it, the sign-in stops working after a week.
2. On the PC, type `ssh -L 53682:localhost:53682 steve@trsdrive.local`, and there `bash /opt/trsdrive/pi/google.sh`
3. Paste the ID and the secret, and open the link that it shows in the browser of the PC. The key can get into all of your
   Google Drive, and stays on the Pi. TRSDrive only uses the folder `TRS80`.

What's replaced or deleted on one side goes to the subfolder `Replaced` on the other. If a file has changed on both, the
newest wins, and the other one goes there too. A PC with TRSDrive can use the same folder of Google Drive.

## Set it up without the app
1. Install [Python](https://www.python.org/downloads/) 3.8 or later.
2. `python trsdrive.py setup "G:\My Drive\TRS80"`, with your own folder. The app and this share their settings.
3. `python trsdrive.py`, and leave it running. If Windows asks, allow it on **private** networks.
4. Change `LOCALHOST` in line 30 of `GET.BAS` to the address that it shows. `DRIVE` asks for it by itself, or
   `python trsdrive.py drive` puts a `DRIVE.CMD` in the folder that knows it.

## DRIVE
It works with:

| | Model I | Model III |
|---|---|---|
| LDOS 5.3.1 | yes | yes |
| NEWDOS/80 2.5 | yes, as on the hard disks for FreHD | yes, from those too, or from a floppy disk |
| DOSPLUS 3.5 | yes, as on the hard disks for FreHD | yes, from a floppy disk |

LDOS and NEWDOS/80 also work on the Model III that's part of TRS-IO++. DOSPLUS on a Model III has only been tried in the
emulator, and only from a floppy disk.

Each system disk needs its own copy of `DRIVE/CMD`. If it's one for FreHD with `IMPORT2` on it, put `DRIVE.CMD` on the SD card and
type `IMPORT2 DRIVE.CMD DRIVE/CMD:0`.

`DRIVE` shows the files in Google Drive on the whole screen, the newest first.

| Key | |
|---|---|
| Up, down | choose a file. Past the end is the next page |
| Left, right | the page before, the next page |
| ENTER | get it, or all that are marked. Change the name if you like, or add a drive: `PANEL/BAS:1` |
| S | the files on your disk, to send them with ENTER. 0 to 7 choose the drive, G goes back |
| SPACE | mark a file with a `*`, or not any more. ENTER then gets or sends all that are marked |
| M | mark a group too: `*/BAS`, `G*` or `G?/BAS`. Just ENTER marks everything, on all pages |
| R | look again. That also forgets the marks |
| A | the address of the PC. `DRIVE` keeps it in its own file |
| BREAK | stop what it's doing |
| Q | quit |

Or without the screen, for example in a JCL file:

```
DRIVE GET PANEL/BAS
DRIVE GET PANEL/BAS PANEL2/BAS:1
DRIVE GET */BAS :1
DRIVE PUT WHOIS/BAS:1
DRIVE PUT */BAS:1
DRIVE PUT :1
DRIVE WAIT :1
```

The last two send a group and a whole disk, and `DRIVE GET */* :1` gets everything. When a file is there already, Y
replaces it, N leaves it, A replaces this and all the others that are there, and BREAK stops. What isn't done stays marked on the screen, so ENTER
goes on with it. A whole disk is every file but the `/SYS` ones of the DOS and empty ones. Hidden and protected
programs, such as `BASIC/CMD`, are sent too, and the copies aren't hidden or protected. They all go to the same folder: a file of another disk with the same name takes the
place of the first, which goes to `Replaced`.

`DRIVE` gets at most 255 files at once. A file that it replaces on your disk is gone, unlike in Google Drive.

`DRIVE WAIT` is for sending files from the PC: choose **Send files** in TRSDrive, and the TRS-80 saves them on drive 1
here, or without `:1` where there's room. It goes on until you press BREAK, and the TRS-80 can't do anything else
meanwhile. The files can come from any folder. Text gets the line ends of a TRS-80, like always. If a file is on
the disk already, TRSDrive asks you on the PC whether to replace it. That needs version 0.13 or later on both sides.

A new file only takes the place of an old one on the disk after all of it has arrived, unless it's too big for
the memory. But if the new one doesn't fit on the disk, the old one is gone too.

`.CMD` also means something to Windows, so don't double-click `DRIVE.CMD` or other TRS-80 programs there.

## Names and text
Files get names that fit a TRS-80: `Control Panel.bas` becomes `CONTROLP/BAS`. Text, such as BASIC
programs, gets the line ends of a TRS-80. Programs (`.cmd`) and everything else stay as they are. Google's own documents
aren't listed, as they're only links: download them as plain text first.

A file you send can be up to 2 million characters, or 65535 with `PUT.BAS`. Save a BASIC
program with `SAVE"NAME/BAS",A` to be able to read and change it on a PC.

It asks before it replaces a file. The old one goes to the subfolder `Replaced`, with the date and time
in its name. In Google Drive, nothing is ever deleted.

## Safety
There's no password: everyone on the home network can fetch, add and replace files in that folder, so
keep only files for the TRS-80 in it. Callers from outside are refused. Don't forward the port (8089)
in your router. Subfolders and the rest of Google Drive aren't shared.

## Build and test
GitHub also makes `TRSDrive.dmg`, on a Mac, and tries it there. To make it yourself, on a Mac: `bash mac/build.sh`

GitHub sets up `TRSDrive-Pi.zip` on a Linux computer with an ARM processor, like that of a Pi, and uses it there.
`python windows/zip.py` makes it.

GitHub makes `TRSDrive-Setup.exe` for each change, on Windows, and also installs, uses and removes it there. It's
under Actions, in the newest run. To make it yourself: `powershell -ExecutionPolicy Bypass -File windows\build.ps1`

`python trs80/build.py` makes `DRIVE.CMD` of `DRIVE.ASM`. It needs `z80asm`, and both files are kept here.
Its title shows `VERSION` of `trsdrive.py`, so run it after changing that too.

To publish a new version, change `VERSION` in `trsdrive.py`, run `python trs80/build.py` and merge that into `main`. GitHub
then builds and tests everything again, and puts it on the [Releases page](../../releases). If a test fails, nothing is
published: the next merge tries again, or run **Release** under Actions by hand.

| Test | What it tests |
|---|---|
| `python tests/test_trsdrive.py` | `trsdrive.py` |
| `python tests/test_app.py` | the window of the app |
| `python tests/zipped.py` | the app with only Python, and whether everything it loads is signed |
| `python tests/installed.py` | the installer, on a Windows computer to try things on |
| `python tests/mac.py` | the Mac program, on a Mac to try things on |
| `python3 tests/test_sync.py` | `pi/sync.sh`, with a folder in place of Google Drive. Needs rclone |
| `python3 tests/pi.py` | the setup for a Raspberry Pi, on a Linux computer to try things on |
| `python tests/drive.py` | `DRIVE` under LDOS, NEWDOS/80 and DOSPLUS for the Model I and III, in the same emulator. It tells what it needs |
| `python tests/ldos.py` | the BASIC programs under LDOS in TRS-IO-Emulator, a version of sdltrs with TRS-IO that isn't public, with or without the app. It tells what it needs |

## License
[MIT](https://opensource.org/license/mit): use, change and share it as you like, but keep the copyright notice. Copyright (c) 2026 Steve Brown.
