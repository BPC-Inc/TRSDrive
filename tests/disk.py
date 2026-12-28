"""Reads and changes LDOS 5 disks for the emulator, of the kinds that MISOSYS's disks have: JV1 and JV3."""
import os


class Disk:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as file:
            self.data = bytearray(file.read())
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
        self.directory = self.get(0, 0)[2]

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
        for sector in range(2, self.sectors):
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

    def clear(self):
        """Leaves only what each disk has."""
        for name in self.names():
            if name not in ("BOOT/SYS", "DIR/SYS"):
                self.kill(name)

    def free(self):
        table, each = self.get(self.directory, 0), self.sectors // self.granule
        tracks = 1 + max(track for track, _ in self.places)
        return [track * each + bit for track in range(tracks) for bit in range(each) if not table[track] >> bit & 1]

    def write(self, name, data):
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
        entry = bytes([0x10, 0, 0, len(data) & 255, 0]) + full + b"\x96\x42\x96\x42" + size.to_bytes(2, "little")
        entry = (entry + extents).ljust(32, b"\xff")
        value = 0
        for character in full:
            value ^= character
            value = (value << 1 | value >> 7) & 255
        for at in range(0, 256, 32):
            for sector in range(2, self.sectors):
                there = self.get(self.directory, sector)
                if not there[at] & 0x10 and (sector, at) not in [(2, 0), (3, 0)]:
                    there[at:at + 32] = entry
                    self.set(self.directory, sector, there)
                    return self.index((sector, at), value or 1)
        raise AssertionError("the directory is full")


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    disk = Disk(sys.argv[1])
    for file in disk.names():
        print(f"{file:<12} {len(disk.read(file)):>7}")
