#!/usr/bin/env python3
# By Steve Brown of 80retro.com with a solid assist from Claude.
"""TRSDrive: a folder of this computer, such as one in Google Drive, for a TRS-80 with TRS-IO.

  python trsdrive.py setup FOLDER    choose the folder (once)
  python trsdrive.py drive           put DRIVE.CMD in the folder, with the address of this computer filled in
  python trsdrive.py                 run

On the TRS-80, DRIVE.CMD fetches files from the folder and sends files to it. GET.BAS and PUT.BAS do
the same in BASIC.
Needs Python 3.8 or later and nothing else.
"""
import ipaddress
import json
import os
import re
import socket
import socketserver
import stat
import subprocess
import sys
import threading
import time
import unicodedata

# How the TRS-80 and this program talk: one TCP connection for each request, which is a
# line that ends with a carriage return.
#
# DRIVE.CMD does what GET.BAS and PUT.BAS do.
#
# GET.BAS sends "@L1" for the first page of the list, or "@GPANEL/BAS" for a file. The answer
# starts with 8 characters. "+", 2 digits for how many files are on the page and 2 for how many
# pages there are, then ROW characters for each file: its name for the TRS-80 in the first 12.
# Or "+" and 7 digits for the length of the file that follows. Or "-", and what went wrong.
#
# PUT.BAS asks "@EPANEL/BAS" whether that file is there: "+" and 7 digits, 0 or 1. Then it sends
# "@PPANEL/BAS 5256", gets "+0000000", sends that many characters, and gets "+0000000" again.
#
# DRIVE WAIT asks "@W" whether someone at the computer sends a file: "+" and 7 digits, 0 for none, 1 for one, or
# 2 if it may replace what's on the TRS-80's disk. After 1 and 2 comes its name, in 12 characters. "@SPANEL/BAS"
# gets it, like "@G". "@DSPANEL/BAS" tells that it's saved. With T instead of the S one was there already, and
# with N it couldn't be saved.
#
# It only touches what is right in that folder, and never destroys anything: a file that is replaced
# goes to the folder OLD in it.

VERSION = "0.18.0" # DRIVE.CMD shows it too, so run trs80/build.py after a change
PORT = 8089
CONFIG = os.environ.get("TRSDRIVE_CONFIG", os.path.expanduser("~/.trsdrive.json"))
PAGE, ROW = 11, 58
BIGGEST = 2_000_000
# These are never text, whatever they look like
BINARY = {"CMD", "CIM", "BIN", "ROM", "DSK", "DMK", "JV1", "JV3", "HDV", "CAS", "SYS", "OV1"}
OLD = "Replaced"          # the subfolder for files that were replaced
# What Windows keeps for itself
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {port + str(n) for port in ("COM", "LPT") for n in range(10)}
# Google's own documents, which are only links on a computer, and what else isn't for a TRS-80
SKIPPED = (".gdoc", ".gsheet", ".gslides", ".gform", ".gdraw", ".gmap", ".gsite", ".tmp", ".ini", ".lnk",
           ".partial", "icon\r") # what rclone hasn't got all of yet, and what a Mac calls the picture of a folder


class Problem(Exception):
    """Something to tell the person at the TRS-80."""


class BadFolder(Exception):
    """Something to tell the person who chooses the folder."""


def plain(text):
    """Text as a Model I can show it: capitals and no accents."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(c for c in text.upper() if " " <= c <= "Z").strip()


def dos_name(name, taken):
    """What a file can be called on a TRS-80: PANEL/BAS. Gives each its own."""
    base, dot, extension = name.rpartition(".")
    if not dot:
        base, extension = name, ""
    base = re.sub("[^A-Z0-9]", "", plain(base)).lstrip("0123456789") or "FILE"
    extension = re.sub("[^A-Z0-9]", "", plain(extension)).lstrip("0123456789")[:3]
    extension = "/" + extension if extension else ""
    result, n = base[:8] + extension, 1
    while result in taken:
        n += 1
        result = base[:8 - len(str(n))] + str(n) + extension
    return result


def for_trs80(name, data):
    """Text gets line ends and characters that a TRS-80 knows. Anything else stays as it is."""
    if name.rpartition("/")[2] in BINARY and "/" in name:
        return data
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data
    if re.search("[\x00-\x08\x0b\x0e-\x19\x1b-\x1f\x7f]", text):
        return data
    text = text.replace("\r\n", "\r").replace("\n", "\r")
    for curly, straight in (("\u2018\u2019", "'"), ("\u201c\u201d", '"'), ("\u2013\u2014", "-"), ("\xa0", " ")):
        for character in curly:
            text = text.replace(character, straight)
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).encode("ascii", "replace")


def for_pc(name, data):
    """The other way around. for_trs80 makes exactly the same of it again."""
    if name.rpartition("/")[2] in BINARY and "/" in name:
        return data
    if b"\r" not in data or re.search(rb"[^\t\x0c\r\x1a -~]", data):
        return data
    return data.replace(b"\r", b"\r\n")


class Files:
    def __init__(self, folder):
        self.folder = folder
        self.lock = threading.Lock()

    def all(self):
        """Every file by its TRS-80 name: the path, the size and when it was changed."""
        if not self.folder:
            raise Problem("NO FOLDER IS SET UP. RUN SETUP.")
        found = {}
        try:
            for name in sorted(os.listdir(self.folder), key=lambda name: (name.lower(), name)):
                path = os.path.join(self.folder, name)
                if name.startswith((".", "~")) or name.lower().endswith(SKIPPED):
                    continue
                try:
                    about = os.lstat(path)
                except OSError: # it's gone already
                    continue
                if stat.S_ISREG(about.st_mode): # no folders, and no links to somewhere else
                    found[dos_name(name, found)] = (path, about.st_size, about.st_mtime)
        except OSError:
            raise Problem("I CAN'T OPEN THE FOLDER. IS GOOGLE DRIVE RUNNING?")
        return found

    def serve(self, line, stream, out):
        """Answers a line. For a file that is sent, reads that from the stream. Tells what happened."""
        try:
            if line[1:2] != "P":
                answer, happened = self.answer(line)
                # In pieces, as the timeout is for each, and a TRS-80 stops reading while it writes to a disk
                for at in range(0, len(answer), 8192):
                    out.write(answer[at:at + 8192])
                return happened
            name, size = self.check(line[2:])
            out.write(b"+0000000")
            data = stream.read(size)
            if len(data) != size:
                raise Problem("IT DIDN'T ALL GET HERE, SO IT ISN'T SAVED.")
            with self.lock:
                self.put(name, data)
            out.write(b"+0000000")
            return f"saved {name}"
        except Problem as problem:
            out.write(b"-       " + str(problem).encode("ascii", "replace"))
            return f"told {problem}"

    def check(self, text):
        """The name and the size of a file to come, if it's allowed."""
        name, _, size = text.strip().upper().partition(" ")
        if not re.fullmatch("[A-Z][A-Z0-9]{0,7}(/[A-Z][A-Z0-9]{0,2})?", name) or name.partition("/")[0] in RESERVED:
            raise Problem("I CAN'T USE THAT NAME.")
        if not re.fullmatch("[0-9]{1,7}", size.strip()) or not 0 < int(size) <= BIGGEST:
            raise Problem(f"{name} IS TOO BIG.")
        self.all() # is the folder there?
        return name, int(size)

    def put(self, name, data):
        data = for_pc(name, data)
        there = self.all().get(name)
        path = there[0] if there else os.path.join(self.folder, name.replace("/", "."))
        try:
            if there:
                with open(path, "rb") as file:
                    if file.read() == data: # nothing to do
                        return
                old = os.path.join(self.folder, OLD)
                os.makedirs(old, exist_ok=True)
                base, extension = os.path.splitext(os.path.basename(path))
                stamp, n = time.strftime("%Y-%m-%d %H%M%S"), 1
                while os.path.exists(kept := os.path.join(old, f"{base} {stamp}{'-' + str(n) if n > 1 else ''}{extension}")):
                    n += 1
                os.rename(path, kept)
            with open(path, "xb") as file:
                file.write(data)
        except OSError as error:
            raise Problem("I CAN'T SAVE IT: " + plain(error.strerror or "")[:60])

    def answer(self, line):
        """The answer, and what happened."""
        name = line[2:].strip().upper()
        if line[1:2] == "E":
            return b"+%07d" % (name in self.all()), f"asked if {name} is there"
        if line[1:2] == "L":
            return self.list(line[2:]), "looked at the list"
        if line[1:2] == "G":
            return self.get(name), f"fetched {name}"
        raise Problem("I DON'T KNOW THAT.")

    def list(self, page):
        # The newest first: that's most likely the one that was just put there
        found = sorted(self.all().items(), key=lambda item: -item[1][2])
        if not found:
            raise Problem("THE FOLDER IS EMPTY.")
        pages = min(99, (len(found) + PAGE - 1) // PAGE)
        page = max(1, min(int(page) if page.isdecimal() else 1, pages))
        rows = []
        for name, (path, size, changed) in found[(page - 1) * PAGE:page * PAGE]:
            when = time.strftime("%m/%d/%y", time.localtime(changed))
            row = f"{name:<12} {size:>8} {when}  {plain(os.path.basename(path))}"
            rows.append(row[:ROW].ljust(ROW))
        return (f"+{len(rows):02}{pages:02}   " + "".join(rows)).encode("ascii")

    def get(self, name):
        found = self.all()
        if name not in found:
            raise Problem(f"{name[:12]} ISN'T THERE ANY MORE.")
        path, size, _ = found[name]
        if size > BIGGEST:
            raise Problem(f"{name} IS TOO BIG.")
        try:
            with open(path, "rb") as file:
                data = for_trs80(name, file.read(BIGGEST + 1))
        except OSError:
            raise Problem(f"I CAN'T READ {name}. TRY AGAIN.")
        if not data:
            raise Problem(f"{name} IS EMPTY.")
        return b"+%07d" % len(data) + data


class Outbox:
    """Files that someone at the computer sends to the TRS-80, until DRIVE WAIT has saved them."""
    def __init__(self):
        self.lock = threading.Lock()
        self.items = []         # a name, what's in it, and whether it may replace another
        self.there = []         # those that were on the disk already
        self.seen = None        # when the TRS-80 last asked

    def add(self, path):
        """Puts a file in it, as it is now. Gives its name on the TRS-80."""
        with open(path, "rb") as file:
            data = file.read(BIGGEST + 1)
        with self.lock:
            name = dos_name(os.path.basename(path), {item[0] for item in self.items + self.there})
            data = for_trs80(name, data)
            if not data:
                raise Problem(f"{os.path.basename(path)} is empty.")
            if len(data) > BIGGEST:
                raise Problem(f"{os.path.basename(path)} is too big.")
            self.items.append((name, data, False))
        return name

    def decide(self, replace):
        """What to do with those that were there already. Gives their names."""
        with self.lock:
            there, self.there = self.there, []
            if replace:
                self.items += [(name, data, True) for name, data, _ in there]
        return [item[0] for item in there]

    def clear(self):
        with self.lock:
            self.items, self.there = [], []

    def waiting(self):
        """Whether the TRS-80 asked just now."""
        return self.seen is not None and time.monotonic() - self.seen < 15

    def serve(self, line, out):
        """Answers DRIVE WAIT. Tells what happened, if that's worth telling."""
        what, name = line[1:2], line[2:].strip().upper()
        self.seen = time.monotonic()
        with self.lock:
            if what == "W":
                first = self.items[0] if self.items else None
            else:
                result, name = (name[:1], name[1:]) if what == "D" else ("", name)
                first = next((item for item in self.items if item[0] == name), None)
                if what == "D" and first:
                    self.items.remove(first)
                    if result == "T":
                        self.there.append(first)
        if what == "W":
            out.write(b"+0000000" if not first else f"+000000{2 if first[2] else 1}{first[0]:<12}".encode("ascii"))
            return None
        if what == "D":
            out.write(b"+0000000")
            return {"S": f"saved {name} on its disk", "T": f"has {name} on its disk already"}.get(
                result, f"couldn't save {name}. Its screen tells why") if first else None
        if not first: # not sent any more
            out.write(b"-       " + f"{name[:12]} ISN'T SENT ANY MORE.".encode("ascii", "replace"))
            return None
        answer = b"+%07d" % len(first[1]) + first[1]
        for at in range(0, len(answer), 8192):
            out.write(answer[at:at + 8192])
            self.seen = time.monotonic()
        return f"gets {name}"


class Handler(socketserver.StreamRequestHandler):
    timeout = 120 # a TRS-80 with a slow disk can take a while

    def handle(self):
        caller = self.client_address[0]
        # Only this home's own network
        if not ipaddress.ip_address(caller).is_private:
            log(f"{caller} isn't on the home network: refused")
            return
        line = b""
        try:
            while len(line) < 200:
                byte = self.rfile.read(1)
                if byte in (b"", b"\r", b"\n"):
                    break
                line += byte
            text = line.decode("ascii", "replace")
            if text[:2] in ("@W", "@S", "@D"):
                happened = self.server.outbox.serve(text, self.wfile)
            elif text.startswith("@"):
                happened = self.server.files.serve(text, self.rfile, self.wfile)
            else:
                return
            if happened:
                log(f"{caller} {happened}")
        except OSError as error:
            log(f"{caller}: {error}")


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = os.name != "nt" # on Windows this would let two run at once
    daemon_threads = True

    def __init__(self, *arguments):
        self.outbox = Outbox()
        super().__init__(*arguments)


def log(message):
    print(time.strftime("%H:%M:%S"), message, flush=True)


def mac_address(interfaces, main):
    """The address on the home network, from what ifconfig tells and the address that goes to the internet. With a
    VPN that isn't the same. Those have no broadcast address, and what runs in a virtual machine is on a bridge."""
    found = []
    for part in re.split(r"\n(?=\S)", interfaces):
        for address in re.findall(r"^\s+inet (\S+) .*\bbroadcast ", part, re.MULTILINE):
            if ipaddress.ip_address(address).is_private and not address.startswith("169.254."):
                found.append((address != main, part.startswith(("bridge", "vmnet", "vnic")), len(found), address))
    return min(found)[3] if found else "?"


def own_address():
    """This computer's address on the home network. Nothing is sent."""
    if sys.platform == "darwin":
        # What's below makes a Mac ask whether the program may look for devices on the network, and fails if not.
        # Answering the TRS-80 doesn't need that. So this uses an address that is nobody's, outside
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            try:
                probe.connect(("192.0.2.1", 9))
                main = probe.getsockname()[0]
            except OSError:
                main = None
        try:
            done = subprocess.run(["/sbin/ifconfig", "-a"], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return "?"
        return mac_address(done.stdout, main)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.168.0.1", 9))
            return probe.getsockname()[0]
        except OSError:
            return "?"


def read_config():
    try:
        with open(CONFIG, encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, ValueError): # not there, or damaged
        return {}


def save_config(**changes):
    config = {**read_config(), **changes}
    with open(CONFIG + ".new", "w", encoding="utf-8") as file:
        json.dump(config, file, indent=2)
    os.replace(CONFIG + ".new", CONFIG) # so there's never half a file


def usable_folder(folder):
    """The full path of a folder that can be shared."""
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isdir(folder):
        raise BadFolder(f"There is no folder {folder}. Make it first.")
    if os.path.dirname(folder) == folder or folder == os.path.expanduser("~") or os.path.basename(folder) == "My Drive":
        raise BadFolder("Everyone on the home network can use the files in it, so use a folder just for this.")
    return folder


def drive(program, address):
    """DRIVE.CMD with the address of this computer filled in, the way it keeps it itself."""
    at = program.index(b"TRSDRIVE PC=") + 12
    return program[:at] + address.encode("ascii")[:39].ljust(40, b"\0") + program[at + 40:]


def programs(source, address):
    """DRIVE.CMD from the folder source, with the address of this computer filled in."""
    with open(os.path.join(source, "DRIVE.CMD"), "rb") as file:
        return {"DRIVE/CMD": drive(file.read(), address)}


def setup(folder):
    try:
        folder = usable_folder(folder)
    except BadFolder as problem:
        sys.exit(str(problem))
    save_config(folder=folder)
    names = Files(folder).all()
    print(f"The TRS-80 can use the files in {folder}" + (": " + ", ".join(names) if names else ". It's empty now.")
          + "\nNow run: python trsdrive.py")


def put_drive():
    """For a computer without the window, which has a button for this."""
    folder, address = read_config().get("folder"), own_address()
    if address == "?":
        sys.exit("This computer isn't connected to a network.")
    try:
        for name, data in programs(os.path.join(os.path.dirname(os.path.abspath(__file__)), "trs80"), address).items():
            Files(folder).put(name, data) # keeps the old one, if there was one
    except Problem as problem:
        sys.exit(str(problem))
    save_config(programs_address=address)
    print(f"DRIVE.CMD is in {folder}, for {address}")


def main():
    if sys.argv[1:2] == ["setup"] and len(sys.argv) == 3:
        return setup(sys.argv[2])
    if sys.argv[1:] == ["drive"]:
        return put_drive()
    folder = read_config().get("folder")
    if sys.argv[1:] or not folder:
        sys.exit(__doc__)
    with Server(("", int(os.environ.get("TRSDRIVE_PORT", PORT))), Handler) as server:
        server.files = Files(folder)
        log(f"Ready, with {folder}")
        log(f"DRIVE on the TRS-80 asks for the address of this computer: {own_address()}.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
