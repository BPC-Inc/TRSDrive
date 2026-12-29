# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Runs GET.BAS and PUT.BAS under LDOS 5.3.1 in the emulator: fetches a file, sends it back and
compares. Takes about a minute and leaves pictures of the screen in tests/out.

  python tests/ldos.py EMULATOR ROM LDOS-DISK [app]

EMULATOR is sdltrs from TRS-IO-Emulator, ROM that of a Model III and
LDOS-DISK the ld3-531.dsk from https://www.tim-mann.org/misosys.html. It works on a copy.
With app, the window of the Windows app answers the TRS-80, instead of trsdrive.py alone.
The TRS-80 programs get the address of this computer filled in.
Linux only. Needs Xvfb, xdotool, xclip and ImageMagick.
"""
import os, random, shutil, subprocess, sys, time

app = sys.argv[4:] == ["app"]
if len(sys.argv) != 4 and not app:
    sys.exit(__doc__)
emulator, rom, disk = map(os.path.abspath, sys.argv[1:4])
here = os.path.dirname(os.path.abspath(__file__))
top = os.path.dirname(here)
sys.path.insert(0, top)
import trsdrive
out = os.path.join(here, "out", "app" if app else "alone")
SCREEN, PORT = (":98", "8098") if app else (":97", "8097") # so that both can run at once
address = trsdrive.own_address()
if address == "?":
    address = "LOCALHOST"
shutil.rmtree(out, ignore_errors=True)
folder = os.path.join(out, "folder")
os.makedirs(folder)
shutil.copy(disk, os.path.join(out, "ldos.dsk"))
os.chmod(os.path.join(out, "ldos.dsk"), 0o644)
DATA = bytes(range(256)) + random.Random(1).randbytes(1500)
with open(os.path.join(folder, "all bytes.bin"), "wb") as file:
    file.write(DATA)

env = dict(os.environ, DISPLAY=SCREEN, SDL_AUDIODRIVER="dummy", HOME=out,
           TRSDRIVE_CONFIG=os.path.join(out, "config.json"), TRSDRIVE_PORT=PORT)
quiet = dict(env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
started = []


def start(*command, **more):
    started.append(subprocess.Popen(command, cwd=out, **{**quiet, **more}))


def key(name):
    subprocess.run(["xdotool", "key", "--delay", "120", name], **quiet)


def enter(text, wait):
    if text:
        subprocess.run(["xdotool", "type", "--delay", "130", text], **quiet)
    key("Return")
    time.sleep(wait)


def program(name):
    with open(os.path.join(top, "trs80", name.replace("/", ".")), encoding="ascii") as file:
        text = file.read().replace("LOCALHOST", address)
    text = "NEW\n" + text.replace("P=8089", "P=" + PORT)
    subprocess.Popen(["xclip", "-selection", "clipboard"], stdin=subprocess.PIPE, **quiet).communicate(text.encode())
    key("alt+v")
    time.sleep(7)
    enter("run", 4)


def picture(name):
    subprocess.run(["import", "-window", "root", os.path.join(out, name)], **quiet)


try:
    subprocess.run([sys.executable, os.path.join(top, "trsdrive.py"), "setup", folder], check=True, **quiet)
    start("Xvfb", SCREEN, "-screen", "0", "700x440x24")
    if app: # on a screen of its own, so that it doesn't get the keys
        start("Xvfb", ":99", "-screen", "0", "700x900x24")
        time.sleep(1.5)
        start(sys.executable, os.path.join(top, "windows", "app.py"), env=dict(env, DISPLAY=":99"))
    else:
        start(sys.executable, os.path.join(top, "trsdrive.py"))
    time.sleep(1.5)
    start(emulator, "-model", "3", "-romfile3", rom, "-disk0", "ldos.dsk")
    time.sleep(4)
    subprocess.run(["xdotool", "mousemove", "300", "200", "click", "1"], **quiet)
    enter("", 1.5) # the time
    enter("basic", 3)
    program("GET/BAS")
    enter("1", 1)
    enter("back/bin", 9)
    picture("get.png")
    enter("q", 1.5)
    program("PUT/BAS")
    enter("back/bin", 9)
    picture("put.png")
    if app:
        subprocess.run(["import", "-window", "root", os.path.join(out, "app.png")], **{**quiet, "env": dict(env, DISPLAY=":99")})
finally:
    for process in reversed(started):
        process.kill()

back = os.path.join(folder, "BACK.BIN")
if not os.path.exists(back):
    sys.exit("FAILED: it didn't come back. See tests/out.")
with open(back, "rb") as file:
    if file.read() != DATA:
        sys.exit("FAILED: it came back different. See tests/out.")
print("PASS")
