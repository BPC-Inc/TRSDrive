"""Runs DRIVE under LDOS 5.3.1 in the emulator and checks what it does, on the screen and on the disks:

  python tests/drive.py MODEL EMULATOR ROM LDOS-DISK [PART...]

MODEL is 1 or 3. EMULATOR is sdltrs from TRS-IO-Emulator. LDOS-DISK is ld1-531.dsk or ld3-531.dsk from
https://www.tim-mann.org/misosys.html, and it works on a copy. ROM is one of that model. For a Model I it
can also be ld4-631.iii from the same place: rom1.py makes something of it that does the job.
The parts run at the same time, or name some: screen, driver, small, large, typos, replace, gone. Pictures of the screen go to tests/out.
Linux only. See machine.py for what it needs.
"""
import os, random, shutil, socket, sys, threading, time

from machine import HERE, Disk, Machine
os.environ["TRSDRIVE_CONFIG"] = os.devnull
import trsdrive

BIN = random.Random(1)
LDOS_ONLY = ("TED/CMD", "BACKUP/CMD", "FORMAT/CMD", "PATCH/CMD", "DATECONV/CMD") # not needed here


class Test:
    def __init__(self, part, number, model, emulator, rom, disk):
        self.out = os.path.join(HERE, "out", f"drive{model}-{part}")
        shutil.rmtree(self.out, ignore_errors=True)
        self.folder = os.path.join(self.out, "folder")
        os.makedirs(self.folder)
        self.log = []
        trsdrive.log = self.log.append
        self.serve()
        self.address = f"127.0.0.1:{self.port}"
        self.disks = [os.path.join(self.out, name) for name in ("0.dsk", "1.dsk")]
        self.disk = disk
        system, data = Disk(disk), Disk(disk)
        for name in LDOS_ONLY:
            system.kill(name)
        with open(os.path.join(HERE, "..", "trs80", "DRIVE.CMD"), "rb") as file:
            self.program = file.read()
        if part != "screen":
            self.program = trsdrive.drive(self.program, self.address)
        system.write("DRIVE/CMD", self.program)
        data.clear()
        self.prepare(system, data)
        system.save(self.disks[0])
        data.save(self.disks[1])
        self.machine = m = Machine(model, emulator, rom, self.disks, self.out, 100 + model * 10 + number)
        self.type, self.until, self.key = m.type, m.until, m.key
        try:
            self.until("Time ?")
            self.type("\n")
            self.until("LDOS Ready")
            getattr(self, part)()
        except BaseException:
            m.picture("failed.png")
            raise
        finally:
            m.stop()
        getattr(self, part + "_after", lambda *_: None)(Disk(self.disks[0]), Disk(self.disks[1]))

    def serve(self, port=0):
        self.server = trsdrive.Server(("127.0.0.1", port), trsdrive.Handler)
        self.port = self.server.server_address[1]
        self.server.files = trsdrive.Files(self.folder)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def prepare(self, system, data):
        pass

    def put(self, name, data, age=0):
        path = os.path.join(self.folder, name)
        with open(path, "wb") as file:
            file.write(data)
        os.utime(path, (time.time() - age,) * 2)
        return data

    def on_pc(self, name):
        with open(os.path.join(self.folder, name), "rb") as file:
            return file.read()

    def command(self, line, expect, seconds=60):
        """Types a command at LDOS Ready, after clearing the screen."""
        time.sleep(.7) # LDOS doesn't notice keys right away
        self.type("cls\n")
        time.sleep(.7)
        self.type(line + "\n")
        self.until(expect, seconds)
        end = time.monotonic() + 20
        while not self.machine.screen().rstrip("_ \n").endswith("LDOS Ready"):
            assert time.monotonic() < end, "it doesn't stop"
            time.sleep(.2)


class Screen(Test):
    """The full screen, from the first time on."""
    def prepare(self, system, data):
        self.new = self.put("Control Panel.bas", b"10 PRINT 1\n" * 300)
        self.old = self.put("game.cmd", BIN.randbytes(3000), 100)
        for n in range(12):
            self.put(f"f{n}.txt", b"HELLO\n", 200 + n)
        data.write("ZEBRA/BAS", b"\xffZEBRA" * 100)
        data.write("APPLE/TXT", b"ONE\rTWO\r")
        self.many = [f"M{n}/DAT" for n in range(12)]
        for name in self.many:
            data.write(name, b"M" * 256)

    def screen(self):
        m = self.machine
        self.type("drive\n")
        self.until("ADDRESS OF THE PC: _")
        m.picture("first.png")
        self.type("127.0.0.2:x")
        self.key("Left", "Left", "Left")
        self.type(self.address[8:] + "\n")
        text = self.until("PAGE 1 OF 2")
        rows = text.split("\n")
        assert rows[2].startswith(" > CONTROLP/BAS") and rows[3].startswith("   GAME/CMD"), text
        assert "3000" in rows[3] and rows[12].strip().startswith("F8/TXT"), text
        time.sleep(.5)
        m.picture("list.png")
        self.key("Up") # to the last one of the last page
        text = self.until("PAGE 2 OF 2")
        time.sleep(.3)
        text = m.screen()
        assert " > F11/TXT" in text and "F8/TXT" not in text, text
        self.key("Right")
        self.until("PAGE 1 OF 2")
        self.key("Down")
        self.until(" > GAME/CMD")
        self.key("Return")
        self.until("SAVE AS: GAME/CMD_")
        self.type(":1\n")
        self.until("SAVED GAME/CMD:1")
        self.key("Up", "Return")
        self.until("SAVE AS: CONTROLP/BAS_")
        self.key("Escape") # BREAK
        time.sleep(.5)
        assert "SAVE AS" not in m.screen()
        self.key("Return")
        self.type(":1\n")
        self.until("SAVED CONTROLP/BAS:1")
        m.picture("saved.png")

        self.type("s")
        self.until("DISK IN DRIVE 0")
        text = self.until("DRIVE/CMD")
        assert "SYS0" not in text
        self.type("1")
        text = self.until("APPLE/TXT")
        assert " > APPLE/TXT" in text and "PAGE 1 OF 2" in text, text
        names = [row.split()[0] for row in text.replace(">", " ").split("\n")[2:13]]
        assert names == sorted(names), names
        m.picture("disk.png")
        self.key("Return")
        self.until("SENT APPLE/TXT")
        assert self.on_pc("APPLE.TXT") == b"ONE\r\nTWO\r\n"
        self.key("Up")
        self.until(" > ZEBRA/BAS")
        self.key("Return")
        self.until("SENT ZEBRA/BAS")
        self.type("5")
        text = self.until("THERE'S NO DISK IN DRIVE 5.")
        assert "APPLE" not in text, text
        self.type("g")
        self.until(" > ZEBRA/BAS") # the newest
        self.type("q")
        self.until("LDOS Ready")
        self.type("drive\n") # it knows the address now
        self.until("PAGE 1 OF 2")
        self.type("a")
        self.until("ADDRESS OF THE PC: " + self.address + "_")
        self.key("Escape")
        self.type("q")
        self.until("LDOS Ready")

    def screen_after(self, system, data):
        program = system.read("DRIVE/CMD")
        assert program == trsdrive.drive(self.program, self.address), "only the address changes in the file"
        assert data.read("GAME/CMD") == self.old
        assert data.read("CONTROLP/BAS") == self.new.replace(b"\n", b"\r")
        assert self.on_pc("ZEBRA.BAS") == b"\xffZEBRA" * 100


class Driver(Screen):
    """The keys with KI/DVR of LDOS, which gives another code for some and repeats them itself."""
    def driver(self):
        m = self.machine
        self.command("set *ki to ki/dvr", "LDOS Ready")
        self.command("device", "*KI")
        self.type("drive\n")
        self.until("PAGE 1 OF 2")
        time.sleep(.5)
        for key, name in ("Down", "GAME/CMD"), ("Down", "F0/TXT"), ("Up", "GAME/CMD"), ("Right", "F9/TXT"), ("Left", "CONTROLP/BAS"):
            self.key(key)
            self.until(" > " + name)
        order = ["CONTROLP/BAS", "GAME/CMD"] + [f"F{n}/TXT" for n in range(12)]
        chosen = lambda: next(n for n, name in enumerate(order) if " > " + name in m.screen())
        steps = []
        for seconds in .8, 1, 1.2: # it can go around, so look more than once
            before = chosen()
            m.run("xdotool", "keydown", "Down")
            time.sleep(seconds)
            m.run("xdotool", "keyup", "Down")
            time.sleep(.7)
            steps.append((chosen() - before) % len(order))
        assert max(steps) > 1, steps
        
        self.key("Return")
        self.until("SAVE AS: ")
        self.key("Escape")
        time.sleep(.6)
        assert "SAVE AS" not in m.screen(), "BREAK doesn't work"
        self.key("Escape")
        self.until("LDOS Ready")

    def driver_after(self, system, data):
        pass


class Small(Test):
    """Files of all kinds of sizes, with commands: there, back and compared."""
    SIZES = 1, 255, 256, 257

    def small(self):
        for n in self.SIZES:
            data = self.put(f"s{n}.bin", BIN.randbytes(n))
            self.command(f"drive get s{n}/bin s{n}/bin:1", f"SAVED S{n}/BIN:1")
            os.rename(os.path.join(self.folder, f"s{n}.bin"), os.path.join(self.out, f"s{n}.bin"))
            self.command(f"drive put s{n}/bin:1", f"SENT S{n}/BIN")
            assert self.on_pc(f"S{n}.BIN") == data, n

    def small_after(self, system, data):
        for n in self.SIZES:
            with open(os.path.join(self.out, f"s{n}.bin"), "rb") as file:
                assert data.read(f"S{n}/BIN") == file.read(), n


class Large(Small):
    """5000 fits in memory, and 48000 doesn't."""
    SIZES = 5000, 48000
    large, large_after = Small.small, Small.small_after


class Typos(Test):
    def prepare(self, system, data):
        self.put("a.bin", b"\0NEW ONE")
        data.write("EMPTY/TXT", b"")

    def typos(self):
        self.command("drive get nothere/bas", "NOTHERE/BAS ISN'T THERE ANY MORE.")
        self.command("drive get", "DRIVE GET NAME/EXT")
        self.command("drive frob x", "DRIVE GET NAME/EXT")
        self.command("drive put nothere/bas", "NOTHERE/BAS File not in directory")
        self.command("drive put empty/txt:1", "THAT FILE IS EMPTY.")
        self.command("drive get a/bin 1bad", "llegal file name")


class Replace(Test):
    """Replacing files on both sides, and a file that doesn't fit on the disk."""
    def prepare(self, system, data):
        self.put("a.bin", b"\0NEW ONE")
        self.put("huge.bin", BIN.randbytes(60000))
        data.write("OLD/BIN", b"\0OLD ONE" * 100)
        data.write("FILLER", bytes(len(data.free()) * data.granule * 256 - 50000)) # more than fits in memory

    def replace(self):
        self.type("drive get a/bin old/bin:1\n")
        self.until("OLD/BIN:1 IS ON THE DISK. REPLACE IT (Y/N)?")
        self.type("n")
        self.until("NOT REPLACED.\n\nLDOS Ready")
        self.command("drive put old/bin:1", "SENT OLD/BIN")
        self.type("drive get a/bin old/bin\n") # finds it on drive 1
        self.until("OLD/BIN:1 IS ON THE DISK. REPLACE IT (Y/N)?")
        self.type("y")
        self.until("SAVED OLD/BIN:1\n\nLDOS Ready")
        self.type("drive put old/bin:1\n")
        self.until("OLD/BIN IS THERE. REPLACE IT AND KEEP THE OLD ONE (Y/N)?")
        self.type("y")
        self.until("SENT OLD/BIN\n\nLDOS Ready")
        self.command("drive get huge/bin huge/bin:1", "NOT SAVED: Disk space full")

    def replace_after(self, system, data):
        assert data.names() == ["BOOT/SYS", "DIR/SYS", "FILLER", "OLD/BIN"], data.names()
        assert data.read("OLD/BIN") == b"\0NEW ONE" == self.on_pc("OLD.BIN")
        kept = os.listdir(os.path.join(self.folder, "Replaced"))
        assert len(kept) == 1 and self.on_pc("Replaced/" + kept[0]) == b"\0OLD ONE" * 100


class Gone(Test):
    """The PC doesn't answer, stops halfway, and comes back."""
    def prepare(self, system, data):
        self.put("a.bin", b"\0NEW ONE")
        data.write("OLD/BIN", b"\0OLD ONE" * 100)

    def gone(self):
        # Something that stops halfway through a file, and then never answers
        self.server.shutdown()
        self.server.server_close()
        halfway = socket.create_server(("127.0.0.1", self.port))
        self.type("drive get a/bin old/bin:1\n")
        self.until("(Y/N)?")
        self.type("y")
        peer, _ = halfway.accept()
        peer.sendall(b"+0009000" + b"X" * 5000)
        time.sleep(1)
        peer.close()
        self.until("THE CONNECTION BROKE.")
        self.command("cls", "LDOS Ready")
        self.type("drive\n")
        peer, _ = halfway.accept()
        self.until("ONE MOMENT...")
        time.sleep(1)
        self.machine.run("xdotool", "keydown", "Escape") # BREAK
        time.sleep(1)
        self.machine.run("xdotool", "keyup", "Escape")
        self.until("NO ANSWER FROM THE PC.")
        peer.close()
        halfway.close()
        time.sleep(1)
        self.type("r")
        self.until("I CAN'T REACH THE PC")
        self.machine.picture("nopc.png")
        self.serve(self.port)
        self.type("r")
        self.until("PAGE 1 OF 1")
        self.type("q")
        self.until("LDOS Ready")

    def gone_after(self, system, data):
        assert data.read("OLD/BIN") == b"\0OLD ONE" * 100, "the old one is still there"


PARTS = {"screen": Screen, "driver": Driver, "small": Small, "large": Large, "typos": Typos, "replace": Replace, "gone": Gone}

if __name__ == "__main__":
    if len(sys.argv) < 5 or sys.argv[1] not in ("1", "3"):
        sys.exit(__doc__)
    model, paths, parts = int(sys.argv[1]), [os.path.abspath(path) for path in sys.argv[2:5]], sys.argv[5:] or list(PARTS)
    if len(parts) == 1:
        PARTS[parts[0]](parts[0], list(PARTS).index(parts[0]), model, *paths)
        print(f"PASS: Model {'I' * model}, {parts[0]}")
    else:
        import subprocess
        running = [subprocess.Popen([sys.executable, __file__, *sys.argv[1:5], part]) for part in parts]
        if any([process.wait() for process in running]):
            sys.exit("FAILED. See tests/out.")
