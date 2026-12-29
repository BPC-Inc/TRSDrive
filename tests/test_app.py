# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Tests the window of TRSDrive by pressing its buttons: python tests/test_app.py
Needs a screen. With a file name, leaves a picture of the window there, which takes pillow."""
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
with open(os.path.join(folder, "DRIVE.CMD"), "w") as file:
    file.write("OLD ONE")
it.programs_button.invoke()
assert not errors and sorted(os.listdir(folder)) == ["DRIVE.CMD", "Replaced"]
assert open(os.path.join(folder, "Replaced", os.listdir(os.path.join(folder, "Replaced"))[0])).read() == "OLD ONE"
got = fetch("@GDRIVE/CMD")
assert got[8:12] == b"\x01\x02\x00\x52" and b"TRSDRIVE PC=192.168.1.23\0" in got[:270]
it.programs_button.invoke() # nothing new, nothing replaced
assert len(os.listdir(os.path.join(folder, "Replaced"))) == 1
until(lambda: "127.0.0.1 fetched DRIVE/CMD" in it.activity.get("end") or "fetched" in str(it.activity.get(0, "end")), "tells what happened")

# Another address
trsdrive.own_address = lambda: "192.168.1.99"
it.look.set()
until(lambda: "was 192.168.1.23 and is now 192.168.1.99" in it.programs["text"], "sees the new address")
trsdrive.own_address = lambda: "192.168.1.23"
it.look.set()
until(lambda: "was" not in it.programs["text"], "sees the old address")
picture("ready-")

# Sending files to DRIVE WAIT
def tell(line):
    got = fetch(line)
    it.root.update()
    return got


mine = tempfile.mkdtemp()
paths = [os.path.join(mine, name) for name in ("My Game.cmd", "note.txt", "empty.txt")]
for path, content in zip(paths, (b"\x01GAME", b"ONE\nTWO\n", b"")):
    with open(path, "wb") as file:
        file.write(content)
assert "Type DRIVE WAIT" in it.sending["text"] and it.cancel_button.instate(["disabled"])
app.filedialog.askopenfilenames = lambda **more: paths
it.send_button.invoke()
assert errors.pop() == "empty.txt is empty." and not errors
assert it.sending["text"] == "2 files to go. Type DRIVE WAIT on the TRS-80 to get them."
assert tell("@W") == b"+0000001MYGAME/CMD  " == tell("@W")
until(lambda: "is getting them" in it.sending["text"], "sees the TRS-80")
picture("send-")
assert tell("@SMYGAME/CMD") == b"+0000005\x01GAME" and tell("@DSMYGAME/CMD") == b"+0000000"
assert tell("@W")[8:] == b"NOTE/TXT    " and tell("@SNOTE/TXT") == b"+0000008ONE\rTWO\r"
questions = []
app.messagebox.askyesno = lambda title, text, **more: questions.append(text) or True
assert tell("@DTNOTE/TXT") == b"+0000000"
until(lambda: it.server.outbox.items, "asks and sends it again")
assert len(questions) == 1 and "NOTE/TXT" in questions[0]
assert tell("@W") == b"+0000002NOTE/TXT    " and tell("@DSNOTE/TXT") and tell("@W") == b"+0000000"
until(lambda: "is waiting for files" in it.sending["text"], "waits")
it.send_button.invoke()
errors.clear()
it.cancel_button.invoke()
assert tell("@W") == b"+0000000" and tell("@SNOTE/TXT")[:1] == b"-"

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

heard = []
system.listen("test", lambda: heard.append(1))
assert system.tell_other("test"), "one copy at a time"
until(lambda: heard, "hears another copy")
if system.MAC:
    was = system.starts_along()
    system.start_along(True); assert system.starts_along()
    system.start_along(False); assert not system.starts_along()
    system.start_along(False) # twice is fine
    if was:
        system.start_along(True)
    told = []
    app.messagebox.showinfo = lambda title, text, **more: told.append(text)
    it.close()
    it.root.update()
    assert it.root.state() == "withdrawn" and "Dock" in told[0] and fetch("@L1")[:1] == b"-", "keeps running"
    it.root.tk.call("tk::mac::ReopenApplication") # a click in the Dock
    it.root.update()
    assert it.root.state() == "normal"
if system.WINDOWS:
    assert it.tray.shown, "the icon next to the clock"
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
