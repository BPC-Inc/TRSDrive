# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Installs TRSDrive.dmg the way a person does, uses it, lets the Mac start it, and stops it:
  python3 tests/mac.py dist/TRSDrive.dmg PICTURE.png
Only for a Mac to try things on, with nothing on port 8089. It makes a folder where Google Drive would have it."""
import json, os, plistlib, shutil, socket, subprocess, sys, tempfile, time

image, picture = map(os.path.abspath, sys.argv[1:])
home = os.path.expanduser("~")
program = "/Applications/TRSDrive.app"
inside = program + "/Contents/MacOS/TRSDrive"
config = os.path.join(home, ".trsdrive.json")
agent = os.path.join(home, "Library/LaunchAgents/local.trsdrive.plist")
drive = os.path.join(home, "Library/CloudStorage/GoogleDrive-someone@example.com")
folder = os.path.join(drive, "My Drive", "TRS80")
for path in (program, config, agent, drive):
    assert not os.path.exists(path), path + " is there already"


def run(*command, **more):
    return subprocess.run(command, check=True, timeout=120, **more)


def fetch(line, host="127.0.0.1", data=None):
    try:
        with socket.create_connection((host, 8089), 5) as peer:
            peer.sendall(line.encode() + b"\r")
            if data:
                assert peer.recv(8) == b"+0000000"
                peer.sendall(data)
            got = b""
            while (part := peer.recv(4000)):
                got += part
        return got
    except OSError:
        return None


def until(true, what):
    end = time.monotonic() + 60
    while not true():
        if time.monotonic() > end:
            subprocess.run(["screencapture", "-x", picture])
            sys.exit("FAILED: " + what)
        time.sleep(.3)


def running():
    return subprocess.run(["pgrep", "-f", inside], capture_output=True, text=True).stdout.split()


place = tempfile.mkdtemp()
run("hdiutil", "attach", "-quiet", "-nobrowse", "-readonly", "-mountpoint", place, image)
assert os.path.realpath(os.path.join(place, "Applications")) == "/Applications"
run("ditto", os.path.join(place, "TRSDrive.app"), program)
run("hdiutil", "detach", "-quiet", place)
run("codesign", "--verify", "--deep", "--strict", program)

os.makedirs(folder)
with open(os.path.join(folder, "hello.txt"), "w") as file:
    file.write("HELLO\n")
with open(os.path.join(folder, "Icon\r"), "w") as file: # what a Mac puts in some folders
    file.write("x")
with open(config, "w") as file:
    json.dump({"folder": folder}, file)
try:
    # For each kind of processor that this Mac can run
    for arch in subprocess.run(["lipo", "-archs", inside], capture_output=True, text=True).stdout.split():
        if subprocess.run(["arch", "-" + arch, "/usr/bin/true"], capture_output=True).returncode:
            print(f"NOT TESTED: {arch}")
            continue
        run("open", "--arch", arch, program)
        until(lambda: fetch("@GHELLO/TXT") == b"+0000006HELLO\r", f"gives a file on {arch}")
        run(inside, "--quit")
        until(lambda: not running(), "quits")
        print(f"Runs on {arch}")

    run("open", program)
    until(lambda: fetch("@L1"), "starts")
    assert fetch("@L1")[:5] == b"+0101" and b"ICON" not in fetch("@L1"), fetch("@L1")
    assert fetch("@PSENT/BAS 9", data=b"10 PRINT\r") == b"+0000000"
    assert fetch("@PSENT/BAS 9", data=b"20 PRINT\r") == b"+0000000"
    assert open(os.path.join(folder, "SENT.BAS"), newline="").read() == "20 PRINT\r\n"
    assert len(os.listdir(os.path.join(folder, "Replaced"))) == 1
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import trsdrive
    address = trsdrive.own_address()
    print("Address:", address)
    if address != "?": # not only this Mac itself
        assert fetch("@GHELLO/TXT", address) == b"+0000006HELLO\r"
    time.sleep(3)
    run("screencapture", "-x", picture)

    before = running()
    run("open", program) # only shows it
    run(inside)
    assert running() == before and len(before) == 1, (before, running())
    run(inside, "--quit")
    until(lambda: not running() and fetch("@L1") is None, "quits when asked")

    # What the box in the window writes, and what the Mac does with it at the next login
    top = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "windows")
    sys.path.insert(0, top)
    import system
    sys.frozen, sys.executable = True, inside
    system.start_along(True)
    run("plutil", "-lint", agent)
    run("launchctl", "bootstrap", f"gui/{os.getuid()}", agent)
    until(lambda: fetch("@L1"), "starts along")
    assert len(running()) == 1
    time.sleep(2)
    run("screencapture", "-x", os.path.join(os.path.dirname(picture), "hidden-" + os.path.basename(picture)))
    run("osascript", "-e", 'tell application id "local.trsdrive.app" to quit') # as the Dock does, and at logout
    until(lambda: not running(), "quits from the Dock")
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/local.trsdrive"])
    system.start_along(False)
    assert not os.path.exists(agent)
finally:
    subprocess.run([inside, "--quit"], timeout=30)
print("PASS")
