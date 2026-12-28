"""Tests the window of TRSDrive by pressing its buttons: python tests/test_app.py
Needs a screen, pillow and pystray (only on Windows). With a file name, leaves a picture of the window there."""
import os, socket, sys, tempfile, time

os.environ["TRSDRIVE_CONFIG"] = os.path.join(tempfile.mkdtemp(), "config.json")
with socket.socket() as probe:
    probe.bind(("", 0))
    PORT = probe.getsockname()[1]
os.environ["TRSDRIVE_PORT"] = str(PORT)
top = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [top, os.path.join(top, "windows")]
import app, system, trsdrive

errors = []
app.messagebox.showerror = lambda title, text, **more: errors.append(text)
app.messagebox.showwarning = app.messagebox.showerror
drive = os.path.join(tempfile.mkdtemp(), "My Drive")
os.mkdir(drive)
system.google_drive = lambda: drive
system.network_is_public = lambda address: False
trsdrive.own_address = lambda: "192.168.1.23"
it = app.App()


def until(true, what):
    end = time.monotonic() + 20
    while not true():
        assert time.monotonic() < end, what
        it.root.update()
        time.sleep(.02)


def fetch(line):
    with socket.create_connection(("127.0.0.1", PORT), 10) as peer:
        peer.sendall(line.encode() + b"\r")
        got = b""
        while (part := peer.recv(4000)):
            got += part
    return got


def picture(name):
    if sys.argv[1:]:
        from PIL import ImageGrab
        it.root.update()
        time.sleep(.5)
        it.root.update()
        x, y = it.root.winfo_rootx(), it.root.winfo_rooty()
        ImageGrab.grab((x, y, x + it.root.winfo_width(), y + it.root.winfo_height())).save(name + sys.argv[1])


# The first time
until(lambda: it.drive, "finds Google Drive")
assert it.title["text"] == "Choose a folder to start" and it.server is None
assert it.programs_button.instate(["disabled"]) and it.open_button.instate(["disabled"])
picture("first-")
app.filedialog.askdirectory = lambda **more: drive # not all of Google Drive
it.choose_button.invoke()
assert len(errors) == 1 and "just for this" in errors.pop() and not it.config
it.suggest.invoke()
folder = os.path.join(drive, "TRS80")
assert os.path.isdir(folder) and trsdrive.read_config()["folder"] == folder
until(lambda: it.title["text"] == "Ready", "gets ready")
assert "192.168.1.23" in it.detail["text"] and not it.suggest.winfo_manager()

# The programs, and an older one that isn't lost
with open(os.path.join(folder, "GET.BAS"), "w") as file:
    file.write("OLD ONE")
it.programs_button.invoke()
assert not errors and sorted(os.listdir(folder)) == ["DRIVE.CMD", "GET.BAS", "PUT.BAS", "Replaced"]
assert open(os.path.join(folder, "Replaced", os.listdir(os.path.join(folder, "Replaced"))[0])).read() == "OLD ONE"
for name in ("GET", "PUT"):
    got = fetch(f"@G{name}/BAS")
    assert b'\r30 H$="192.168.1.23"\r' in got and b"LOCALHOST" not in got and b"\n" not in got
got = fetch("@GDRIVE/CMD")
assert got[8:12] == b"\x01\x02\x00\x52" and b"TRSDRIVE PC=192.168.1.23\0" in got[:270]
it.programs_button.invoke() # nothing new, nothing replaced
assert len(os.listdir(os.path.join(folder, "Replaced"))) == 1
until(lambda: "127.0.0.1 fetched PUT/BAS" in it.activity.get("end") or "fetched" in str(it.activity.get(0, "end")), "tells what happened")

# Another address
trsdrive.own_address = lambda: "192.168.1.99"
it.look.set()
until(lambda: "was 192.168.1.23 and is now 192.168.1.99" in it.programs["text"], "sees the new address")
trsdrive.own_address = lambda: "192.168.1.23"
it.look.set()
until(lambda: "was" not in it.programs["text"], "sees the old address")
picture("ready-")

# Google Drive stops and comes back
os.rename(folder, folder + "x")
it.look.set()
until(lambda: it.title["text"] == "Not ready" and "Google Drive" in it.detail["text"], "misses the folder")
os.rename(folder + "x", folder)
it.look.set()
until(lambda: it.title["text"] == "Ready", "finds the folder again")

# Another folder, at once
other = tempfile.mkdtemp()
app.filedialog.askdirectory = lambda **more: other
it.choose_button.invoke()
assert fetch("@L1") == b"-       THE FOLDER IS EMPTY."

if system.WINDOWS:
    was = system.starts_along()
    system.start_along(True); assert system.starts_along()
    system.start_along(False); assert not system.starts_along()
    system.start_along(False) # twice is fine
    if was:
        system.start_along(True)
    it.close()
    it.root.update()
    assert it.root.state() == "withdrawn" and fetch("@L1")[:1] == b"-", "keeps running"
    it.show()
    it.root.update()
    assert it.root.state() == "normal"
it.quit()
try:
    fetch("@L1")
except OSError:
    print("PASS")
else:
    sys.exit("FAILED: it still answers")
