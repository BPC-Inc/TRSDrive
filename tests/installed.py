# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Installs TRSDrive-Setup.exe without asking anything, uses it, installs it again over the running one, and
removes it: python tests/installed.py dist/TRSDrive-Setup.exe PICTURE.png
Only for a Windows computer to try things on, as an administrator."""
import json, os, socket, subprocess, sys, tempfile, time, winreg
from PIL import ImageGrab

setup, picture = map(os.path.abspath, sys.argv[1:])
program = os.path.join(os.environ["ProgramFiles"], "TRSDrive", "TRSDrive.exe")
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
folder = tempfile.mkdtemp()
config = os.path.join(tempfile.mkdtemp(), "config.json")
os.environ["TRSDRIVE_CONFIG"] = config
json.dump({"folder": folder}, open(config, "w"))
open(os.path.join(folder, "hello.txt"), "w").write("HELLO\n")


def fetch(line):
    try:
        with socket.create_connection(("127.0.0.1", 8089), 2) as peer:
            peer.sendall(line.encode() + b"\r")
            got = b""
            while (part := peer.recv(4000)):
                got += part
        return got
    except OSError:
        return None


def until(true, what):
    end = time.monotonic() + 30
    while not true():
        if time.monotonic() > end:
            ImageGrab.grab().save(picture)
            sys.exit("FAILED: " + what)
        time.sleep(.3)


def rule():
    return subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=TRSDrive", "verbose"],
                          capture_output=True, text=True).stdout


def running():
    return "TRSDrive.exe" in subprocess.run(["tasklist"], capture_output=True, text=True).stdout


def install():
    subprocess.run([setup, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True, timeout=180)


install()
until(lambda: os.path.exists(program), "installs")
assert "8089" in rule() and "Private" in rule() and "Public" not in rule() and program.lower() in rule().lower(), rule()
if not running(): # it's silent, so it may not have started it
    subprocess.Popen([program])
until(lambda: fetch("@GHELLO/TXT") == b"+0000006HELLO\r", "gives a file")
time.sleep(3)
ImageGrab.grab().save(picture)
subprocess.run([program], check=True, timeout=30) # a second copy only shows the first
assert fetch("@L1")[:1] == b"+"

with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
    winreg.SetValueEx(key, "TRSDrive", 0, winreg.REG_SZ, f'"{program}" --hidden')
install() # over the running one
if not running():
    subprocess.Popen([program, "--hidden"]) # as Windows does
until(lambda: fetch("@L1") is not None, "runs after installing it again")
subprocess.run([program, "--quit"], check=True, timeout=30)
until(lambda: not running() and fetch("@L1") is None, "quits")

subprocess.Popen([program, "--hidden"])
until(lambda: fetch("@L1") is not None, "starts hidden")
subprocess.run([os.path.join(os.path.dirname(program), "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES"], check=True, timeout=120)
until(lambda: not running() and not os.path.exists(program), "is removed while it runs")
assert "8089" not in rule()
with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
    try:
        winreg.QueryValueEx(key, "TRSDrive")
        sys.exit("FAILED: it still starts with Windows")
    except FileNotFoundError:
        pass
assert os.listdir(folder) == ["hello.txt"] and json.load(open(config))["folder"] == folder
print("PASS")
