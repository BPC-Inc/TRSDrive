# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Sets up TRSDrive the way a Raspberry Pi gets it, uses it and starts it again: python tests/pi.py dist/TRSDrive-Pi.zip
Only for a computer to try things on, with systemd and apt, and for a user who may use sudo. A folder takes the place of
Google Drive."""
import os, pwd, socket, subprocess, sys, tempfile, time, zipfile

place, there = tempfile.mkdtemp(), tempfile.mkdtemp()
zipfile.ZipFile(sys.argv[1]).extractall(place)
home, user = os.path.expanduser("~"), pwd.getpwuid(os.getuid()).pw_name
folder = os.path.join(home, "TRS80")


def run(*command, **more):
    done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **more)
    assert not done.returncode, f"{command}:\n{done.stdout}"
    return done.stdout


def ask(line, data=b"", address="127.0.0.1"):
    with socket.create_connection((address, 8089), 10) as peer:
        peer.sendall(line.encode() + b"\r")
        got = b""
        if data:
            assert peer.recv(8) == b"+0000000"
            peer.sendall(data)
        while (part := peer.recv(4000)):
            got += part
    return got


def answers(seconds=30):
    end = time.monotonic() + seconds
    while True:
        try:
            return ask("@L1")
        except OSError:
            assert time.monotonic() < end, "it doesn't answer"
            time.sleep(.3)


def windows(command):
    return run("smbclient", f"//{address}/TRS80", "-U", f"{user}%try-this", "-c", command, cwd=place)


run("sudo", "apt-get", "update", "-q")
run("sudo", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-qy", "samba", "smbclient")
run("sudo", "smbpasswd", "-s", "-a", user, input="try-this\ntry-this\n") # setup.sh asks, if there's none
setup = os.path.join(place, "TRSDrive", "pi", "setup.sh")
said = run("bash", setup)
print(said)
address = said.split("type DRIVE, press A, and type ")[1].split()[0]
assert b"TRSDRIVE PC=" + address.encode() + b"\0" in open(os.path.join(folder, "DRIVE.CMD"), "rb").read()
assert b"DRIVE/CMD" in ask("@L1", address=address)

with open(os.path.join(place, "from windows.txt"), "w") as file:
    file.write("HELLO\r\n")
windows('put "from windows.txt"')
assert ask("@GFROMWIND/TXT") == b"+0000006HELLO\r"
assert ask("@PBACK/TXT 5", b"ONE\rT") == b"+0000000"
windows("get BACK.TXT")
assert open(os.path.join(place, "BACK.TXT"), "rb").read() == b"ONE\r\nT"
windows('del "from windows.txt"') # so it may also change what TRSDrive made
windows("rename BACK.TXT B.TXT")
assert os.listdir(folder).count("B.TXT") == 1
refused = subprocess.run(["smbclient", f"//{address}/TRS80", "-N", "-c", "ls"], capture_output=True)
assert refused.returncode, "it needs a password"

run("sudo", "systemctl", "kill", "-s", "KILL", "trsdrive")
time.sleep(1)
answers()
assert run("systemctl", "is-enabled", "trsdrive", "smbd").split() == ["enabled"] * 2

os.makedirs(os.path.join(home, ".config", "rclone"), exist_ok=True)
with open(os.path.join(home, ".config", "rclone", "rclone.conf"), "w") as file:
    file.write(f"[gdrive]\ntype = alias\nremote = {there}\n")
print(run("bash", "/opt/trsdrive/pi/google.sh"))
drive = os.path.join(there, "TRS80")
assert "DRIVE.CMD" in os.listdir(drive)
with open(os.path.join(drive, "cloud.txt"), "w") as file:
    file.write("CLOUD\n")
assert ask("@PB/TXT 3", b"TWO") == b"+0000000"
end = time.monotonic() + 200 # by itself
while ask("@GCLOUD/TXT") != b"+0000006CLOUD\r" or open(os.path.join(drive, "B.TXT")).read() != "TWO":
    assert time.monotonic() < end, "it doesn't sync"
    time.sleep(2)
assert [name for name in os.listdir(os.path.join(drive, "Replaced")) if name.startswith("B ")]

run("bash", setup) # a new version
assert b"CLOUD/TXT" in answers()
assert run("sudo", "grep", "-c", "trsdrive.conf", "/etc/samba/smb.conf").strip() == "1"
windows("ls")
run("systemctl", "is-active", "trsdrive-google.timer")
print("PASS on", os.uname().machine)
