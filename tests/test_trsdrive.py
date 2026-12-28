"""Tests trsdrive.py the way GET.BAS and PUT.BAS use it: python tests/test_trsdrive.py"""
import os, random, shutil, socket, subprocess, sys, tempfile, threading, time

os.environ["TRSDRIVE_CONFIG"] = os.path.join(tempfile.mkdtemp(), "config.json")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import trsdrive

trsdrive.log = lambda message: None
server = trsdrive.Server(("127.0.0.1", 0), trsdrive.Handler)
server.files = trsdrive.Files(None)
threading.Thread(target=server.serve_forever, daemon=True).start()

# ---- Files ----

def fetch(line):
    with socket.create_connection(server.server_address, 10) as peer:
        peer.sendall(line.encode() + b"\r")
        got = b""
        while (part := peer.recv(4000)):
            got += part
    return got


assert fetch("@L1") == b"-       NO FOLDER IS SET UP. RUN SETUP."
shared = tempfile.mkdtemp()
trsdrive.setup(shared)
assert trsdrive.read_config() == {"folder": shared}
server.files = trsdrive.Files(shared)
assert fetch("@L1") == b"-       THE FOLDER IS EMPTY."
ALL = bytes(range(256)) * 9


def put(name, data, age=0):
    path = os.path.join(shared, name)
    with open(path, "wb") as file:
        file.write(data)
    os.utime(path, (time.time() - age,) * 2)


put("control panel.bas", b'10 PRINT "\xe2\x80\x9cHI\xe2\x80\x9d"\r\n20 END\n', 50)
put("Control Panel 2.bas", b"\xff\n\r\n", 40)      # as SAVE writes it: not text
put("game.cmd", ALL, 30); put("text.cmd", b"A\nB", 35)
put("2nd caf\u00e9.txt", "caf\u00e9\n".encode(), 20)
put(".hidden", b"x"); put("Letter.gdoc", b"{}"); put("desktop.ini", b"x")
os.mkdir(os.path.join(shared, "folder"))
if hasattr(os, "symlink") and os.name != "nt":
    os.symlink(trsdrive.CONFIG, os.path.join(shared, "key.txt"))
got = fetch("@L1").decode()
rows = [got[8:][i:i + 58] for i in range(0, len(got) - 8, 58)]
assert got.startswith("+0501   ") and len(rows) == 5, got
assert [row[:12].strip() for row in rows] == ["NDCAFE/TXT", "GAME/CMD", "TEXT/CMD", "CONTROLP/BAS", "CONTROL2/BAS"], rows
assert fetch("@GGAME/CMD") == b"+0002304" + ALL
assert fetch("@GTEXT/CMD") == b"+0000003A\nB"
assert fetch("@GNDCAFE/TXT") == b"+0000005cafe\r"
names = {fetch("@GCONTROLP/BAS"), fetch("@GCONTROL2/BAS")}
assert names == {b'+000002110 PRINT "HI"\r20 END\r'.replace(b'"HI"', b'""HI""').replace(b"0021", b"0023"), b"+0000004\xff\n\r\n"}, names
for bad in ("@GKEY/TXT", "@G../config", "@G" + trsdrive.CONFIG, "@GFOLDER", "@G"):
    assert fetch(bad).startswith(b"-"), bad
for n in range(20):
    put(f"f{n}.txt", b"x")
assert fetch("@L2").startswith(b"+1103") and fetch("@L99").startswith(b"+0303") and fetch("@Lx").startswith(b"+1103")
os.rename(shared, shared + "x")
assert b"CAN'T OPEN THE FOLDER" in fetch("@L1")

# ---- Files that are sent ----

os.rename(shared + "x", shared)


def send(name, data, size=None):
    with socket.create_connection(server.server_address, 10) as peer:
        peer.sendall(f"@P{name} {len(data) if size is None else size}\r".encode())
        got = peer.recv(8)
        if got[:1] == b"+":
            peer.sendall(data)
            peer.shutdown(socket.SHUT_WR)
            got = b""
        while (part := peer.recv(4000)):
            got += part
    return got


def on_pc(name):
    with open(os.path.join(shared, name), "rb") as file:
        return file.read()


OLD = os.path.join(shared, "Replaced")
assert fetch("@ENEW/BIN") == b"+0000000" and fetch("@EGAME/CMD") == b"+0000001"
assert send("NEW/BIN", ALL) == b"+0000000" and on_pc("NEW.BIN") == ALL and fetch("@ENEW/BIN") == b"+0000001"
assert send("NOTE/TXT", b"ONE\rTWO\r") == b"+0000000" and on_pc("NOTE.TXT") == b"ONE\r\nTWO\r\n"
assert fetch("@GNOTE/TXT") == b"+0000008ONE\rTWO\r"
send("NEW/BIN", ALL); assert not os.path.exists(OLD) # the same again
before = on_pc("control panel.bas")
send("CONTROLP/BAS", b"\xffNEW"); assert on_pc("control panel.bas") == b"\xffNEW" or on_pc("Control Panel 2.bas") == b"\xffNEW"
for n in range(3): # each old one is kept
    assert send("GAME/CMD", b"\x01%d" % n) == b"+0000000"
assert on_pc("game.cmd") == b"\x012" and len(os.listdir(OLD)) == 4
assert ALL in [on_pc(os.path.join("Replaced", name)) for name in os.listdir(OLD)]
listed = sorted(os.listdir(shared))
for bad in ("../X", "A/../B", "A.B", "KEY\\X", "CON/TXT", "NUL", "TOOLONGNAME", "", "1A", "A/TOOL"):
    assert send(bad, b"x")[:1] == b"-", bad
assert send("BIG", b"x", 2_000_001)[:1] == b"-" and send("BIG", b"x", 0)[:1] == b"-" and send("BIG", b"x", "x")[:1] == b"-"
assert b"DIDN'T ALL GET HERE" in send("HALF/BIN", b"abc", 10)
assert sorted(os.listdir(shared)) == listed
if hasattr(os, "symlink") and os.name != "nt": # doesn't write through a link
    os.symlink(trsdrive.CONFIG, os.path.join(shared, "L.TXT"))
    before = open(trsdrive.CONFIG).read()
    assert send("L/TXT", b"x")[:1] == b"-" and open(trsdrive.CONFIG).read() == before
rnd = random.Random(1)
for _ in range(3000): # what was sent comes back the same
    data = bytes(rnd.choice(b"\r\r\n\t A1\x1a\x00\xc3\xa9" if rnd.random() < .3 else b"\r\tAB \x1a") for _ in range(rnd.randrange(1, 12)))
    if b"\n" not in data and b"\xc3" not in data:
        assert trsdrive.for_trs80("A/TXT", trsdrive.for_pc("A/TXT", data)) == data, data

# ---- The programs for the TRS-80 ----

source = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "trs80")
made = trsdrive.programs(source, "192.168.1.23")
assert sorted(made) == ["DRIVE/CMD", "GET/BAS", "PUT/BAS"]
again = trsdrive.drive(made["DRIVE/CMD"], "10.0.0.5")
assert len(again) == len(made["DRIVE/CMD"]) == os.path.getsize(os.path.join(source, "DRIVE.CMD"))
assert b"PC=10.0.0.5\0\0\0\0\0" in again[:256] and trsdrive.drive(again, "192.168.1.23") == made["DRIVE/CMD"]
if shutil.which("z80asm"):
    subprocess.run([sys.executable, os.path.join(source, "build.py"), "--check"], check=True)
print("PASS")
