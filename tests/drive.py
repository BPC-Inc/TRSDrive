# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Runs DRIVE in the emulator and checks what it does, on the screen and on the disks:

  python tests/drive.py MODEL EMULATOR ROM LDOS-DISK [PART...]
  python tests/drive.py newdos EMULATOR ROM NEWDOS25 FREHD.ROM [PART...]
  python tests/drive.py dosplus EMULATOR ROM DOSPLS35 FREHD.ROM [PART...]
  python tests/drive.py newdos3 EMULATOR ROM NEWDOS-DISK [FREHD.ROM] [PART...]
  python tests/drive.py dosplus3 EMULATOR ROM DOSPLUS-DISK [FREHD.ROM] [PART...]

The first is for LDOS 5.3.1, and MODEL is 1 or 3. The next two are for a Model I that starts from FreHD with NEWDOS/80 2.5
or DOSPLUS 3.5: the files are from the SD card for it, https://trs-80.com.au/trs80/downloads.htm. The last two are for a
Model III that starts one of these from a floppy disk, JV3 or DMK, or with FREHD.ROM from its hard disk for FreHD. That
FREHD.ROM is another one than for the Model I, and ROM has to start it, as model3-frehd.bin of TRS-IO does. EMULATOR is sdltrs from TRS-IO-Emulator. LDOS-DISK is ld1-531.dsk or ld3-531.dsk from
https://www.tim-mann.org/misosys.html, and it works on a copy. ROM is one of that model. For a Model I it
can also be ld4-631.iii from the same place: rom1.py makes something of it that does the job.
That isn't the same as the real one, though: BREAK works differently under NEWDOS/80. TRS-IO has level2.bin.
The parts run at the same time, or name some: screen, driver, small, large, typos, replace, group,
marks, programs, getgroup, getmarks, wait, gone. Pictures of the screen go to tests/out.
Linux only. See machine.py for what it needs.
"""
import copy, os, random, re, shutil, socket, sys, threading, time

from machine import HERE, Machine, freehd
from disk import Disk, HardDisk, NewdosFloppy
os.environ["TRSDRIVE_CONFIG"] = os.devnull
import trsdrive

BIN = random.Random(1)
READY = {"ldos": "LDOS Ready", "newdos": "NEWDOS/80 READY", "dosplus": "DOS PLUS"}
LDOS_ONLY = ("TED/CMD", "BACKUP/CMD", "FORMAT/CMD", "PATCH/CMD", "DATECONV/CMD") # not needed here


class Test:
    def __init__(self, part, number, model, emulator, rom, disk, frehd=None):
        self.dos = "ldos" if model in (1, 3) else model.rstrip("3")
        self.frehd = frehd
        self.floppy = NewdosFloppy if model == "newdos3" else Disk
        self.out = os.path.join(HERE, "out", f"drive{model}-{part}")
        shutil.rmtree(self.out, ignore_errors=True)
        self.folder = os.path.join(self.out, "folder")
        os.makedirs(self.folder)
        self.log = []
        trsdrive.log = self.log.append
        self.serve()
        self.address = f"127.0.0.1:{self.port}"
        self.disk, self.model = disk, {"newdos": 1, "dosplus": 1, "newdos3": 3, "dosplus3": 3}.get(model, model)
        if frehd:
            disks = freehd(self.out, disk, frehd, self.model)
            system, data = self.after()
        else:
            disks = self.disks = [os.path.join(self.out, name) for name in ("0.dsk", "1.dsk")]
            system, data = self.floppy(disk), self.floppy(disk)
        if self.dos == "ldos":
            for name in LDOS_ONLY:
                system.kill(name)
        elif part != "programs":
            for name in system.names(): # DOSPLUS starts with some, and TRAP/CMD is protected
                if not name.endswith(("/SYS", "/CFG", "/OVL")) and name not in ("M1DPBOOT/CMD", "TRAP/CMD"):
                    system.kill(name)
        with open(os.path.join(HERE, "..", "trs80", "DRIVE.CMD"), "rb") as file:
            self.program = file.read()
        if part != "screen":
            self.program = trsdrive.drive(self.program, self.address)
        system.write("DRIVE/CMD", self.program)
        self.before = copy.deepcopy(system)
        data.clear()
        self.prepare(system, data)
        if frehd:
            system.save()
            data.save()
        else:
            system.save(self.disks[0])
            data.save(self.disks[1])
        screen = 100 + 20 * {1: 0, 3: 1, "newdos": 2, "dosplus": 3, "newdos3": 4, "dosplus3": 5}[model] + number
        self.machine = m = Machine(self.model, emulator, rom, disks, self.out, screen)
        m.ready = READY[self.dos]
        self.type, self.until, self.key = m.type, m.until, m.key
        try:
            if frehd:
                m.freehd()
            else:
                if self.dos == "ldos":
                    self.until("Time ?")
                    self.type("\n")
            self.until("READY")
            getattr(self, part)()
        except BaseException:
            m.picture("failed.png")
            raise
        finally:
            m.stop()
        getattr(self, part + "_after", lambda *_: None)(*self.after())

    def after(self):
        """Both disks as they are now."""
        if not os.path.exists(os.path.join(self.out, "hard4-0")):
            return self.floppy(self.disks[0]), self.floppy(self.disks[1])
        return tuple(HardDisk(os.path.join(self.out, "hard4-0"), drive) for drive in (0, 1))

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
        """Types a command when the DOS is ready, after clearing the screen."""
        time.sleep(.7) # LDOS doesn't notice keys right away
        self.type("cls\n")
        time.sleep(.7)
        self.type(line + "\n")
        self.until(expect, seconds)
        end = time.monotonic() + 20
        while not self.machine.screen().rstrip("_# \n").endswith("READY"):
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
        assert re.fullmatch(rf"TRSDRIVE {re.escape(trsdrive.VERSION)}  +GOOGLE DRIVE  +PAGE 1 OF 2 *", rows[0]), rows[0]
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
        text = self.until(" > APPLE/TXT")
        assert " > APPLE/TXT" in text and "PAGE 1 OF 2" in text, text
        assert text.startswith(f"TRSDRIVE {trsdrive.VERSION} ") and "  DISK IN DRIVE 1  " in text, text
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
        self.type("7")
        text = self.until("THERE'S NO DISK IN DRIVE 7.")
        assert "APPLE" not in text, text
        self.type("g")
        self.until(" > ZEBRA/BAS") # the newest
        self.type("q")
        self.until("READY")
        self.type("drive\n") # it knows the address now
        self.until("PAGE 1 OF 2")
        self.type("a")
        self.until("ADDRESS OF THE PC: " + self.address + "_")
        self.key("Escape")
        self.type("q")
        self.until("READY")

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
        self.command("set *ki to ki/dvr", "READY")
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
        self.until("READY")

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
        absent = {"ldos": "File not in directory", "newdos": "FILE NOT IN DIRECTORY", "dosplus": "File not in directory"}[self.dos]
        # Without a drive some look on drives that have no disk
        anywhere = absent
        if self.dos == "newdos" and not self.frehd:
            anywhere = "DIRECTORY READ ERROR"
        elif self.dos == "dosplus" and self.frehd:
            anywhere = "Gat read error"
        self.command("drive get nothere/bas", "NOTHERE/BAS ISN'T THERE ANY MORE.")
        self.command("drive get", "DRIVE GET NAME/EXT")
        self.command("drive frob x", "DRIVE GET NAME/EXT")
        self.command("drive put nothere/bas", "NOTHERE/BAS " + anywhere)
        self.command("drive put empty/txt:1", "EMPTY/TXT:1 IS EMPTY.")
        self.command("drive put */bas", "ADD THE DRIVE, SUCH AS */BAS:1.")
        self.command("drive put */bas:1", "THERE ARE NO FILES LIKE THAT.")
        self.command("drive put a*b:1", "THAT ISN'T A NAME FOR A FILE.")
        self.command("drive put :9", "THAT ISN'T A NAME FOR A FILE.")
        self.command("drive put nothere/bas:1", "NOTHERE/BAS:1 " + absent)
        self.command("drive put :7", "THERE'S NO DISK IN DRIVE 7.")
        self.command("drive get a/bin 1bad", {"ldos": "llegal file name", "newdos": "BAD FILESPEC", "dosplus": "SAVED 1BAD"}[self.dos])


class Replace(Test):
    """Replacing files on both sides, and a file that doesn't fit on the disk."""
    def prepare(self, system, data):
        self.put("a.bin", b"\0NEW ONE")
        self.put("huge.bin", BIN.randbytes(60000))
        data.write("OLD/BIN", b"\0OLD ONE" * 100)
        data.fill(50000) # more than fits in memory

    def replace(self):
        self.type("drive get a/bin old/bin:1\n")
        self.until("OLD/BIN:1 IS ON THE DISK. REPLACE IT (Y/N)?")
        self.type("n")
        self.until("NOT REPLACED.\nREADY")
        self.command("drive put old/bin:1", "SENT OLD/BIN")
        self.type("drive get a/bin old/bin\n") # finds it on drive 1
        self.until("OLD/BIN:1 IS ON THE DISK. REPLACE IT (Y/N)?")
        self.type("y")
        self.until("SAVED OLD/BIN:1\nREADY")
        self.type("drive put old/bin:1\n")
        self.until("OLD/BIN IS THERE. REPLACE IT AND KEEP THE OLD ONE (Y/N)?")
        self.type("y")
        self.until("SENT OLD/BIN\nREADY")
        self.command("drive get huge/bin huge/bin:1", "NOT SAVED: " + {"ldos": "Disk space full", "newdos": "DISKETTE SPACE FULL", "dosplus": "Disk space full"}[self.dos])

    def replace_after(self, system, data):
        assert set(data.names()) - {"FILLER"} == {"BOOT/SYS", "DIR/SYS", "OLD/BIN"}, data.names()
        assert data.read("OLD/BIN") == b"\0NEW ONE" == self.on_pc("OLD.BIN")
        kept = os.listdir(os.path.join(self.folder, "Replaced"))
        assert len(kept) == 1 and self.on_pc("Replaced/" + kept[0]) == b"\0OLD ONE" * 100


class Group(Test):
    """A group of files and a whole disk, with commands."""
    def prepare(self, system, data):
        self.files = {f"G{n}/BAS": b"\xff" + BIN.randbytes(300 * n) for n in range(1, 5)}
        self.files.update({"GAME/CMD": BIN.randbytes(9000), "NOTES": b"\0NOTES", "G1/TXT": b"\0TXT"})
        for name, content in self.files.items():
            data.write(name, content, last=name in ("NOTES", "G4/BAS"))
        data.write("NOTHING/BAS", b"")
        self.put("G2.BAS", b"\0OLD 2")
        self.put("G3.BAS", b"\0OLD 3")

    def sent(self, *names):
        for name in names:
            assert self.on_pc(name.replace("/", ".")) == self.files[name], name

    def group(self):
        self.type("drive put g?/bas:1\n")
        self.until("G2/BAS IS THERE. REPLACE, KEEP THE OLD ONE (Y/N/A=ALL)?")
        self.type("n")
        self.until("G3/BAS IS THERE.")
        self.type("y")
        self.until("FILES SENT: 3   NOT SENT: 1\nREADY")
        self.machine.picture("group.png")
        self.sent("G1/BAS", "G3/BAS", "G4/BAS")
        assert self.on_pc("G2.BAS") == b"\0OLD 2"
        assert sorted(os.listdir(self.folder)) == ["G1.BAS", "G2.BAS", "G3.BAS", "G4.BAS", "Replaced"]
        self.type("cls\n")
        time.sleep(.7)
        self.type("drive put :1\n")
        self.until("G1/BAS IS THERE.")
        self.type("a")
        text = self.until("FILES SENT: 7   NOT SENT: 1\nREADY")
        assert "NOTHING/BAS:1 IS EMPTY." in text, text
        self.sent(*self.files)
        kept = os.listdir(os.path.join(self.folder, "Replaced"))
        assert len(kept) == 2, kept # the ones that are the same aren't replaced


class Marks(Test):
    """The same on the full screen, with a PC that goes away in between."""
    def prepare(self, system, data):
        self.names = [f"M{n:02}/DAT" for n in range(14)] + ["ZED/BAS", "ZOO/BAS"]
        for name in self.names:
            data.write(name, b"\0" + name.encode() * 100)
        data.write("NOTHING/BAS", b"")

    def on(self):
        return {name.replace(".", "/") for name in os.listdir(self.folder)}

    def marks(self):
        m = self.machine
        self.put("a.bin", b"\0A")
        self.type("drive\n")
        self.until("PAGE 1 OF 1")
        self.type("s")
        self.until("DRIVE/CMD")
        self.type("1")
        self.until(" > M00/DAT")
        time.sleep(.5)
        self.type(" ")
        self.until("  *M00/DAT")
        self.type(" ")
        self.until("  *M01/DAT")
        self.key("Up")
        self.until(" >*M01/DAT")
        self.type(" ") # not any more
        self.until("   M01/DAT")
        self.key("Up", "Up", "Up")
        self.until("PAGE 2 OF 2")
        self.key("Left")
        text = self.until("PAGE 1 OF 2")
        time.sleep(.5)
        assert "*M00/DAT" in m.screen() and "*M01" not in m.screen(), m.screen()
        self.type("m")
        self.until("*/*_")
        self.key("Left")
        self.type("bas\n")
        self.until("FILES MARKED: 4. ENTER SENDS THEM.")
        m.picture("marks.png")
        self.key("Return")
        self.until("FILES SENT: 3   NOT SENT: 1, STILL MARKED")
        assert self.on() == {"a/bin", "M00/DAT", "ZED/BAS", "ZOO/BAS"}, self.on()
        assert "*" not in m.screen(), m.screen()
        self.key("Right")
        self.until("*NOTHING/BAS")
        self.key("Return") # only that one is marked
        self.until("NOTHING/BAS:1 IS EMPTY.")
        self.type("m")
        self.until("*/*_")
        self.type("\n")
        self.until("FILES MARKED: 17.")
        self.server.shutdown()
        self.server.server_close()
        self.key("Return")
        self.until("I CAN'T REACH THE PC")
        self.serve(self.port)
        put = self.server.files.put
        self.server.files.put = lambda *file: (time.sleep(.4), put(*file)) # time to press BREAK
        self.key("Return")
        self.until("M00/DAT IS THERE. REPLACE, KEEP THE OLD ONE (Y/N/A=ALL)?")
        self.type("a")
        self.until("/17 SENDING")
        m.run("xdotool", "keydown", "Escape")
        time.sleep(2) # without looking, as F9 for that lets go of BREAK
        m.run("xdotool", "keyup", "Escape")
        time.sleep(1)
        text = m.screen()
        assert re.search("STOPPED|NO ANSWER", text), text # it depends on what it was doing
        assert len(self.on()) < 17, self.on()
        self.key("Return") # goes on with the rest
        self.until(" IS THERE.")
        self.type("a")
        self.until("NOT SENT: 1, STILL MARKED")
        for name in self.names:
            assert self.on_pc(name.replace("/", ".")) == b"\0" + name.encode() * 100, name
        self.type("q")
        self.until("READY")


class Programs(Test):
    """The programs of LDOS itself: some are hidden, and all may only be run."""
    def programs(self):
        self.other = {"ldos": "PR/FLT", "newdos": "EXTPDAPP/DAT", "dosplus": "KI/DVR"}[self.dos]
        self.command("drive put */cmd:0", "FILES SENT: ")
        assert "NOT SENT" not in self.machine.screen(), self.machine.screen()
        self.command(f"drive put {self.other.lower()}:0", "SENT " + self.other)
        self.command("drive get basic/cmd copy/cmd:1", "SAVED COPY/CMD:1")

    def programs_after(self, system, data):
        names = [name for name in system.names() if name.endswith("/CMD")] + [self.other]
        assert {"BASIC/CMD", "DRIVE/CMD"} < set(names), names
        assert len(names) == len(os.listdir(self.folder)), names
        for name in names:
            assert self.on_pc(name.replace("/", ".")) == system.read(name), name
        assert data.read("COPY/CMD") == system.read("BASIC/CMD")
        before = {name: bytes(entry[:22]) for _, name, entry in self.before.entries()}
        for _, name, entry in system.entries():
            assert name == "DRIVE/CMD" or before[name][16:22] == bytes(entry[16:22]), name # still protected


class GetGroup(Test):
    """Gets a group of files and all of them, with commands."""
    def prepare(self, system, data):
        self.files = {f"G{n}/BAS": self.put(f"G{n}.BAS", b"\xff" + BIN.randbytes(300 * n), n) for n in range(1, 10)}
        self.files["GAME/CMD"] = self.put("GAME.CMD", BIN.randbytes(40000), 20) # more than fits in memory
        self.files["NOTES"] = self.put("NOTES", b"\0NOTES", 21)
        self.put("NOTHING.TXT", b"")
        for name in "G2/BAS", "G3/BAS", "GAME/CMD":
            data.write(name, b"\0OLD")
        self.protected = {1: "SOLE/CMD", 3: "LOG/CMD"}[self.model] if self.dos == "ldos" else "TRAP/CMD"
        self.put(self.protected.replace("/", "."), b"\0NEW")

    def getgroup(self):
        self.type("drive get g?/bas :1\n")
        self.until("G2/BAS:1 IS ON THE DISK. REPLACE IT (Y/N/A=ALL)?")
        self.type("n")
        self.until("G3/BAS:1 IS ON")
        self.type("y")
        self.until("FILES SAVED: 8   NOT SAVED: 1\nREADY")
        self.command("drive get notes :1", "SAVED NOTES:1")
        self.command("drive get */zip :1", "THERE ARE NO FILES LIKE THAT.")
        self.command("drive get */bas :9", "THAT ISN'T A NAME FOR A FILE.")
        self.command("drive get */bas x/bas", "THAT ISN'T A NAME FOR A FILE.")
        self.type("cls\n")
        time.sleep(.7)
        self.type("drive get */*:1\n")
        self.until("IS ON THE DISK. REPLACE")
        self.type("a")
        text = self.until("FILES SAVED: 12   NOT SAVED: 1\nREADY", 40)
        assert "NOTHING/TXT IS EMPTY." in text, text
        if self.dos == "newdos": # it has passwords off
            return
        # A program of the DOS on drive 0 can't be replaced, but the rest can
        self.type("cls\n")
        time.sleep(.7)
        self.type("drive get */cmd\n")
        self.until("IS ON THE DISK. REPLACE")
        self.machine.picture("getgroup.png")
        self.type("n")
        self.until("IS ON THE DISK. REPLACE")
        self.type("y")
        self.until("FILES SAVED: 1   NOT SAVED: 1")

    def getgroup_after(self, system, data):
        for name, content in self.files.items():
            assert data.read(name) == content, name


class GetMarks(Test):
    """The same on the full screen."""
    def prepare(self, system, data):
        self.files = {f"F{n:02}/DAT": self.put(f"F{n:02}.DAT", b"\0" + bytes([n]) * 700, n) for n in range(14)}
        self.files["ZED/BAS"] = self.put("ZED.BAS", b"\0ZED", 50)

    def getmarks(self):
        m = self.machine
        self.type("drive\n")
        self.until("PAGE 1 OF 2")
        time.sleep(.5)
        self.type(" ")
        self.until("  *F00/DAT")
        self.type(" ")
        self.until("  *F01/DAT")
        self.key("Up")
        self.until(" >*F01/DAT")
        self.type(" ") # not any more
        self.until("   F01/DAT")
        self.key("Up", "Up", "Up") # to the last page
        self.until(" > ZED/BAS")
        self.type("m")
        self.until("*/*_")
        self.key("Left")
        self.type("bas\n")
        self.until("FILES MARKED: 2. ENTER GETS THEM.")
        text = m.screen()
        assert "PAGE 2 OF 2" in text and " >*ZED/BAS" in text, text
        self.key("Right")
        self.until("*F00/DAT")
        time.sleep(.5)
        assert "*F01" not in m.screen()
        m.picture("getmarks.png")
        self.key("Return")
        self.until("SAVE THEM ON WHICH DRIVE (0-7)?")
        self.key("Escape")
        time.sleep(.7)
        assert "SAVE THEM" not in m.screen()
        self.key("Return")
        self.until("SAVE THEM ON")
        self.type("1")
        self.until("FILES SAVED: 2")
        text = m.screen()
        assert "*" not in text and "PAGE 1 OF 2" in text, text
        self.type("m")
        self.until("*/*_")
        self.type("\n")
        self.until("FILES MARKED: 15.")
        get = self.server.files.get
        def broken(name):
            if name == "F05/DAT":
                raise trsdrive.Problem("I CAN'T READ F05/DAT. TRY AGAIN.")
            return get(name)
        self.server.files.get = broken
        self.key("Return")
        self.until("SAVE THEM ON")
        self.type("1")
        self.until("IS ON THE DISK.")
        self.type("a")
        text = self.until("FILES SAVED: 14   NOT SAVED: 1, STILL MARKED", 40)
        time.sleep(.3)
        text = m.screen()
        assert "*F05/DAT" in text and text.count("*") == 1, text
        self.server.files.get = get
        self.key("Return") # just that one
        self.until("SAVE THEM ON")
        self.type("1")
        self.until("SAVED F05/DAT:1")
        self.type("m")
        self.until("*/*_")
        self.type("\n")
        self.until("FILES MARKED: 15.")
        self.server.shutdown()
        self.server.server_close()
        self.key("Return")
        self.until("SAVE THEM ON")
        self.type("1")
        self.until("IS ON THE DISK.")
        self.type("a")
        self.until("I CAN'T REACH THE PC")
        assert "*F00/DAT" in m.screen()
        self.serve(self.port)
        self.type("r")
        time.sleep(1)
        assert "*" not in m.screen(), m.screen()
        self.type("s") # and the disk still works
        self.until("DRIVE/CMD")
        self.type("q")
        self.until("READY")

    def getmarks_after(self, system, data):
        for name, content in self.files.items():
            assert data.read(name) == content, name


class Wait(Test):
    """DRIVE WAIT: files that the PC sends."""
    def prepare(self, system, data):
        data.write("OLD/BIN", b"\0OLD ONE" * 100)
        data.write("KEPT/BIN", b"\0KEPT")

    def send(self, name, content):
        path = os.path.join(self.out, name)
        with open(path, "wb") as file:
            file.write(content)
        self.server.outbox.add(path)
        return content

    def wait(self):
        waiting = "WAITING FOR FILES FROM THE PC. BREAK STOPS."
        self.command("drive wait x", "DRIVE GET NAME/EXT")
        self.type("cls\n")
        time.sleep(.7)
        self.type("drive wait :1\n")
        self.until(waiting)
        box = self.server.outbox
        time.sleep(3) # nothing happens
        assert box.waiting()
        self.new = self.send("My Game.cmd", BIN.randbytes(40000)) # more than fits in memory
        self.text = self.send("notes.txt", b"ONE\nTWO\n")
        self.send("old.bin", b"\0NEW ONE")
        self.send("kept.bin", b"\0NOT THIS")
        text = self.until("KEPT/BIN:1 IS ON THE DISK ALREADY.\n" + waiting, 40)
        for line in "SAVED MYGAME/CMD:1", "SAVED NOTES/TXT:1", "OLD/BIN:1 IS ON THE DISK ALREADY.":
            assert line in text, text
        self.machine.picture("wait.png")
        assert not box.items and [item[0] for item in box.there] == ["OLD/BIN", "KEPT/BIN"]
        del box.there[1]
        box.decide(True)
        self.until("SAVED OLD/BIN:1\n" + waiting)
        assert not box.items and not box.there
        self.server.shutdown() # the PC goes away and comes back
        self.server.server_close()
        self.until("I CAN'T REACH THE PC")
        self.serve(self.port)
        self.until(waiting)
        self.send("late.bin", b"\0LATE")
        self.until("SAVED LATE/BIN:1\n" + waiting)
        self.key("Escape")
        self.machine.run("xdotool", "keydown", "Escape")
        time.sleep(3)
        self.machine.run("xdotool", "keyup", "Escape")
        self.until("READY")
        # As version 0.12 answers
        self.server.outbox.serve = lambda line, out: out.write(b"-       I DON'T KNOW THAT.") and None
        time.sleep(2)
        self.type("drive wait\n") # without cls, as LDOS misses keys while the disk starts again
        self.until("THE PC NEEDS A NEWER TRSDRIVE FOR THIS.")
        self.until("THIS.\nREADY")

    def wait_after(self, system, data):
        assert data.read("MYGAME/CMD") == self.new
        assert data.read("NOTES/TXT") == b"ONE\rTWO\r"
        assert data.read("OLD/BIN") == b"\0NEW ONE" and data.read("KEPT/BIN") == b"\0KEPT"
        assert data.read("LATE/BIN") == b"\0LATE"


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
        self.command("cls", "READY")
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
        self.until("READY")

    def gone_after(self, system, data):
        assert data.read("OLD/BIN") == b"\0OLD ONE" * 100, "the old one is still there"


PARTS = {"screen": Screen, "driver": Driver, "small": Small, "large": Large, "typos": Typos, "replace": Replace, "group": Group, "marks": Marks, "programs": Programs, "getgroup": GetGroup, "getmarks": GetMarks, "wait": Wait, "gone": Gone}

if __name__ == "__main__":
    dos = sys.argv[1:2] and sys.argv[1] in ("newdos", "dosplus", "newdos3", "dosplus3")
    count = 6 if dos and not sys.argv[1].endswith("3") else 5
    if dos and count == 5 and sys.argv[5:] and os.path.isfile(sys.argv[5]):
        count = 6
    if len(sys.argv) < count or not dos and sys.argv[1] not in ("1", "3"):
        sys.exit(__doc__)
    model, paths = sys.argv[1] if dos else int(sys.argv[1]), [os.path.abspath(path) for path in sys.argv[2:count]]
    parts = sys.argv[count:] or [part for part in PARTS if not dos or part != "driver"] # that one is about LDOS
    if len(parts) == 1:
        PARTS[parts[0]](parts[0], list(PARTS).index(parts[0]), model, *paths)
        print(f"PASS: {model + (' from FreHD' if model.endswith('3') and count == 6 else '') if dos else 'Model ' + 'I' * model}, {parts[0]}")
    else:
        import subprocess
        running = [subprocess.Popen([sys.executable, __file__, *sys.argv[1:count], part]) for part in parts]
        if any([process.wait() for process in running]):
            sys.exit("FAILED. See tests/out.")
