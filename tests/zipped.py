# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Runs TRSDrive from TRSDrive-Python.zip, the way a double click does, and checks that Windows has a valid
signature for every file it loads, as Smart App Control wants: python tests/zipped.py dist/TRSDrive-Python.zip
Only for a Windows computer with nothing else on port 8089. Needs only Python."""
import json, os, socket, subprocess, sys, tempfile, time, zipfile

place, folder = tempfile.mkdtemp(), tempfile.mkdtemp()
zipfile.ZipFile(sys.argv[1]).extractall(place)
config = os.path.join(place, "config.json")
with open(config, "w") as file:
    json.dump({"folder": folder}, file)
with open(os.path.join(folder, "hello.txt"), "w") as file:
    file.write("HELLO\n")
start = [os.path.join(os.path.dirname(sys.executable), "pythonw.exe"), os.path.join(place, "TRSDrive", "TRSDrive.pyw")]
environment = dict(os.environ, TRSDRIVE_CONFIG=config)
running = subprocess.Popen(start, env=environment)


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


end = time.monotonic() + 30
while fetch("@GHELLO/TXT") != b"+0000006HELLO\r":
    assert running.poll() is None and time.monotonic() < end, "it doesn't run"
    time.sleep(.3)
time.sleep(2)
command = (f"(Get-Process -Id {running.pid}).Modules.FileName | Sort-Object -Unique | Get-AuthenticodeSignature | "
           "ForEach-Object { \"$($_.Status)|$($_.Path)\" }")
# Without PSModulePath, as that of a newer PowerShell around this one breaks it
clean = {name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"}
done = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True, env=clean)
assert not done.returncode, done.stderr
found = done.stdout.split("\n")
found = [line.strip() for line in found if line.strip()]
print("\n".join(line for line in found if "ython" in line))
bad = [line for line in found if not line.startswith("Valid|")]
assert any("_tkinter" in line for line in found) and any("_ctypes" in line for line in found), found
subprocess.run(start, env=environment, check=True, timeout=30) # a second copy only shows the first
assert running.poll() is None and fetch("@L1")
with open(config) as file:
    about = json.load(file)
about["running"][0] = "0.1"
with open(config, "w") as file: # as if the one that runs were an old version
    json.dump(about, file)
old, running = running, subprocess.Popen(start, env=environment)
old.wait(30)
end = time.monotonic() + 30
while fetch("@L1") is None:
    assert running.poll() is None and time.monotonic() < end, "the new one doesn't take over"
    time.sleep(.3)
subprocess.run(start + ["--quit"], env=environment, check=True, timeout=30)
running.wait(15)
assert fetch("@L1") is None, "it still runs"
assert not bad, bad
print(f"PASS: {len(found)} files, all signed")
