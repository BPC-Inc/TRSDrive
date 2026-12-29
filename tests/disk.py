# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Reads and changes disks for the emulator: LDOS 5 disks of the kinds that MISOSYS's disks have, JV1 and JV3, and
disks of NEWDOS/80 and DOSPLUS: the hard disks for FreHD, and floppy disks for the Model III, JV3 and DMK."""
import os


def jv3(data):
    """A DMK disk with one side and double density, as JV3."""
    size, places, sectors = int.from_bytes(data[2:4], "little"), b"", b""
    for start in range(16, 16 + data[1] * size, size):
        track = data[start:start + size]
        for n in range(0, 128, 2):
            at = int.from_bytes(track[n:n + 2], "little") & 0x3FFF
            if not at:
                break
            number, side, sector, length = track[at + 1:at + 5]
            assert (side, length) == (0, 1), "only one side, and sectors of 256 bytes"
            at = next(at for at in range(at + 7, at + 60) if track[at - 1] == 0xA1 and track[at] in (0xF8, 0xFB))
            places += bytes([number, sector, 0x80 | (track[at] == 0xF8) << 5])
            sectors += track[at + 1:at + 257]
    return bytearray(places.ljust(0x2200, b"\xff") + sectors)


class Disk:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as file:
            self.data = bytearray(file.read())
        if path.endswith(".dmk"):
            self.data = jv3(self.data)
        self.places = {}
        if len(self.data) % 2560 == 0 and self.data[0] == 0 and self.data[1] == 0xFE: # JV1
            for n in range(len(self.data) // 256):
                self.places[n // 10, n % 10] = n * 256
            self.sectors, self.granule = 10, 5
        else: # JV3
            for n in range(2901):
                track, sector, flags = self.data[n * 3:n * 3 + 3]
                if track != 255:
                    assert flags & 3 == 0, "only sectors of 256 bytes"
                    self.places[track, sector] = 0x2200 + n * 256
            self.sectors, self.granule = 18, 6
        self.directory, self.last, self.flags = self.get(0, 0)[2], self.sectors, 0

    def get(self, track, sector):
        at = self.places[track, sector]
        return self.data[at:at + 256]

    def set(self, track, sector, data):
        at = self.places[track, sector]
        self.data[at:at + 256] = data

    def save(self, path=None):
        with open(path or self.path, "wb") as file:
            file.write(self.data)

    def entries(self):
        """The place, the name and the 32 bytes of each file."""
        for sector in range(2, self.last):
            for at in range(0, 256, 32):
                entry = self.get(self.directory, sector)[at:at + 32]
                if entry[0] & 0x90 == 0x10:
                    base, extension = entry[5:13].decode("latin1").strip(), entry[13:16].decode("latin1").strip()
                    yield (sector, at), base + ("/" + extension if extension else ""), entry

    def granules(self, entry):
        while True:
            for at in range(22, 32, 2):
                first, second = entry[at], entry[at + 1]
                if first == 0xFF:
                    return
                if first == 0xFE: # goes on elsewhere in the directory
                    entry = self.get(self.directory, 2 + (second & 31))[second & 0xE0:][:32]
                    break
                start = first * (self.sectors // self.granule) + (second >> 5)
                yield from range(start, start + (second & 31) + 1)
            else:
                return

    def names(self):
        return sorted(name for _, name, _ in self.entries())

    def read(self, wanted):
        """What's in a file, or None if it isn't there."""
        for _, name, entry in self.entries():
            if name == wanted:
                data = b""
                for granule in self.granules(entry):
                    for sector in range(granule * self.granule, (granule + 1) * self.granule):
                        data += self.get(*divmod(sector, self.sectors))
                size = (entry[20] | entry[21] << 8) * 256
                if entry[3]:
                    size += entry[3] - 256
                assert size <= len(data), f"{wanted} has no room for all of its {size} bytes"
                return bytes(data[:size])

    def mark(self, granule, used):
        track, bit = divmod(granule, self.sectors // self.granule)
        table = self.get(self.directory, 0)
        table[track] = table[track] | 1 << bit if used else table[track] & ~(1 << bit)
        self.set(self.directory, 0, table)

    def index(self, place, value):
        sector, at = place
        table = self.get(self.directory, 1)
        table[at + sector - 2] = value
        self.set(self.directory, 1, table)

    def kill(self, wanted):
        for place, name, entry in list(self.entries()):
            if name == wanted:
                assert 0xFE not in entry[22:32:2], "too many pieces for this"
                for granule in self.granules(entry):
                    self.mark(granule, False)
                self.index(place, 0)
                sector = self.get(self.directory, place[0])
                sector[place[1]] = 0
                self.set(self.directory, place[0], sector)

    def fill(self, size):
        """Leaves room for about size bytes."""
        self.write("FILLER", bytes(len(self.free()) * self.granule * 256 - size))

    def clear(self):
        """Leaves only what each disk has."""
        for name in self.names():
            if name not in ("BOOT/SYS", "DIR/SYS"):
                self.kill(name)

    def free(self):
        table, each = self.get(self.directory, 0), self.sectors // self.granule
        tracks = 1 + max(track for track, _ in self.places)
        return [track * each + bit for track in range(tracks) for bit in range(each) if not table[track] >> bit & 1]

    def write(self, name, data, last=False):
        """With last, in the last free place of the directory."""
        self.kill(name)
        base, _, extension = name.partition("/")
        full = (base.ljust(8) + extension.ljust(3)).encode()
        size = (len(data) + 255) // 256
        need, free = (size + self.granule - 1) // self.granule, self.free()
        assert need <= len(free), "the disk is full"
        pieces = []
        for granule in free[:need]:
            if pieces and granule == pieces[-1][0] + pieces[-1][1] and pieces[-1][1] < 32:
                pieces[-1][1] += 1
            else:
                pieces.append([granule, 1])
            self.mark(granule, True)
        assert len(pieces) <= 4, "too many pieces for this"
        extents = b"".join(bytes([start // (self.sectors // self.granule),
                                  start % (self.sectors // self.granule) << 5 | length - 1]) for start, length in pieces)
        padded = data.ljust(size * 256, b"\0")
        for n in range(size):
            granule = free[n // self.granule]
            self.set(*divmod(granule * self.granule + n % self.granule, self.sectors), padded[n * 256:n * 256 + 256])
        # 4296H, twice, is no password
        entry = bytes([0x10, self.flags, 0, len(data) & 255, 0]) + full + b"\x96\x42\x96\x42" + size.to_bytes(2, "little")
        entry = (entry + extents).ljust(32, b"\xff")
        value = 0
        for character in full:
            value ^= character
            value = (value << 1 | value >> 7) & 255
        places = [(at, sector) for at in range(0, 256, 32) for sector in range(2, self.last)]
        if last:
            places.sort(key=lambda place: (-place[1], -place[0]))
        for at, sector in places:
            there = self.get(self.directory, sector)
            if not there[at] & 0x10 and (sector, at) not in [(2, 0), (3, 0)]:
                there[at:at + 32] = entry
                self.set(self.directory, sector, there)
                return self.index((sector, at), value or 1)
        raise AssertionError("the directory is full")


class NewdosFloppy(Disk):
    """NEWDOS/80 for the Model III. It counts in lumps of 10 sectors, which are the tracks here."""
    def __init__(self, path):
        super().__init__(path)
        self.sectors, self.granule = 10, 5
        self.directory = super().get(0, 0)[2]
        self.last, self.flags = self.get(self.directory, 3)[20], 0x20

    def place(self, lump, sector):
        return self.places[divmod(lump * 10 + sector, 18)]

    def get(self, lump, sector):
        at = self.place(lump, sector)
        return self.data[at:at + 256]

    def set(self, lump, sector, data):
        at = self.place(lump, sector)
        self.data[at:at + 256] = data

    def free(self):
        table = self.get(self.directory, 0)
        return [lump * 2 + bit for lump in range(72) for bit in range(2) if not table[lump] >> bit & 1]


class HardDisk(Disk):
    """One drive of the hard disks for FreHD: NEWDOS/80 2.5, with a head for each, or DOSPLUS 3.5, with 170 cylinders.
    What they call a lump or a cylinder is a track here."""
    def __init__(self, path, drive):
        self.path, self.drive = path, drive
        with open(path, "rb") as file:
            header = file.read(256)
            assert header[:2] == b"\x56\xcb", "not a hard disk"
            self.newdos = header[0x40:0x46] == b"NEWDOS"
            file.seek(0)
            self.data = bytearray(file.read())
        self.changed = set()
        if self.newdos:
            self.sectors, self.directory, self.flags = 176 if drive else 40, 4, 0x20
        else:
            self.sectors, self.directory, self.flags = 256, 85, 0
        self.granule, self.last = self.sectors // 8, self.get(self.directory, 3)[20] # the size of DIR/SYS
        assert self.get(self.directory, 0)[0xCB] == (0x82 if self.newdos else 0x35), "no directory here"

    def place(self, track, sector):
        n = track * self.sectors + sector
        n = n // 32 * 256 + self.drive * 32 + n % 32 if self.newdos else n + self.drive * 170 * 256
        return 256 + n * 256

    def get(self, track, sector):
        at = self.place(track, sector)
        return self.data[at:at + 256]

    def set(self, track, sector, data):
        at = self.place(track, sector)
        self.data[at:at + 256] = data
        self.changed.add(at)

    def save(self, path=None):
        """Only what's changed, so that more than one drive can be."""
        with open(path or self.path, "r+b") as file:
            for at in sorted(self.changed):
                file.seek(at)
                file.write(self.data[at:at + 256])

    def fill(self, size):
        """Without a file, as that would need too many pieces."""
        for granule in self.free()[size // (self.granule * 256):]:
            self.mark(granule, True)

    def free(self):
        table = self.get(self.directory, 0)
        return [track * 8 + bit for track in range(0xC0 if self.newdos else 170) for bit in range(8) if not table[track] >> bit & 1]


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    disk = Disk(sys.argv[1])
    for file in disk.names():
        print(f"{file:<12} {len(disk.read(file)):>7}")
