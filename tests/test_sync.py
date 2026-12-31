# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Tests pi/sync.sh with a folder in place of Google Drive: python tests/test_sync.py
Needs the rclone that pi/google.sh gets."""
import os, subprocess, sys, tempfile, time

home, there = tempfile.mkdtemp(), tempfile.mkdtemp()
PI, DRIVE = os.path.join(home, "TRS80"), os.path.join(there, "TRS80")
os.makedirs(PI), os.makedirs(DRIVE), os.makedirs(os.path.join(home, ".config", "rclone"))
with open(os.path.join(home, ".config", "rclone", "rclone.conf"), "w") as file:
    file.write(f"[gdrive]\ntype = alias\nremote = {there}\n")
script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pi", "sync.sh")
clock = time.time() - 5000


def put(side, name, data):
    global clock
    clock += 10
    path = os.path.join(side, name)
    with open(path, "w") as file:
        file.write(data)
    os.utime(path, (clock, clock))


def sync(*more, good=True):
    done = subprocess.run(["bash", script, *more], env={**os.environ, "HOME": home, "XDG_CONFIG_HOME": home + "/.config",
                                                        "XDG_CACHE_HOME": home + "/.cache"}, capture_output=True, text=True)
    assert (done.returncode == 0) == good, done.stdout + done.stderr
    return done.stderr


def files(side):
    found = {}
    for name in os.listdir(side):
        if os.path.isfile(os.path.join(side, name)):
            with open(os.path.join(side, name)) as file:
                found[name] = file.read()
    return found


def kept(side):
    old = os.path.join(side, "Replaced")
    return sorted(files(old).values()) if os.path.isdir(old) else []


def same(**wanted):
    wanted = {name.replace("_", "."): data for name, data in wanted.items()}
    assert files(PI) == wanted and files(DRIVE) == wanted, (files(PI), files(DRIVE))


put(PI, "pi.bas", "pi"); put(DRIVE, "drive.bas", "drive")
put(PI, "a.txt", "older"); put(DRIVE, "a.txt", "newest a")
put(DRIVE, "b.txt", "older b"); put(PI, "b.txt", "newest")
sync("--first")
same(pi_bas="pi", drive_bas="drive", a_txt="newest a", b_txt="newest")
assert kept(PI) == ["older"] and kept(DRIVE) == ["older b"], (kept(PI), kept(DRIVE))
put(PI, "pi.bas", "pi two"); put(DRIVE, "drive.bas", "drive two"); put(PI, "new.txt", "new")
put(PI, "x.123.partial", "half")
sync()
os.unlink(os.path.join(PI, "x.123.partial"))
same(pi_bas="pi two", drive_bas="drive two", a_txt="newest a", b_txt="newest", new_txt="new")
assert kept(PI) == ["drive", "older"] and kept(DRIVE) == ["older b", "pi"]
# Changed on both sides
put(PI, "a.txt", "from the pi"); put(DRIVE, "a.txt", "from drive, later")
put(DRIVE, "b.txt", "from drive"); put(PI, "b.txt", "from the pi, later")
sync()
same(pi_bas="pi two", drive_bas="drive two", a_txt="from drive, later", b_txt="from the pi, later", new_txt="new")
assert "from the pi" in kept(PI) + kept(DRIVE) and "from drive" in kept(PI) + kept(DRIVE), (kept(PI), kept(DRIVE))
# Most are deleted
for name in ("a.txt", "b.txt", "new.txt", "pi.bas"):
    os.unlink(os.path.join(PI, name))
sync()
same(drive_bas="drive two")
assert {"from drive, later", "from the pi, later", "new", "pi two"} <= set(kept(DRIVE)), kept(DRIVE)
# Google Drive is away for a while, and then goes on
put(PI, "later.txt", "later")
os.rename(there, there + "x")
os.mkdir(there), os.chmod(there, 0)
if os.getuid():
    sync(good=False)
os.chmod(there, 0o700), os.rmdir(there)
os.rename(there + "x", there)
sync()
same(drive_bas="drive two", later_txt="later")
# What it remembers is damaged, and the power went off halfway
memory = os.path.join(home, ".cache", "rclone", "bisync")
for name in os.listdir(memory):
    if name.endswith((".lst", ".lst-old")):
        open(os.path.join(memory, name), "w").close()
put(DRIVE, "drive.bas", "drive three")
sync()
sync()
same(drive_bas="drive three", later_txt="later")
assert "drive two" in kept(PI)
# Everything is deleted on one side: that comes back, as it may as well be a folder that isn't there
for name in files(PI):
    os.unlink(os.path.join(PI, name))
sync()
same(drive_bas="drive three", later_txt="later")
print("PASS")
