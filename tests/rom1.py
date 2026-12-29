# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Makes a ROM to run the Model I version of LDOS in the emulator, for who has no Model I ROM:

  python tests/rom1.py ld4-631.iii model1.rom

ld4-631.iii is a ROM of the Model III, from https://www.tim-mann.org/misosys.html. It gets the parts of
rom1.asm over it. A real Model I ROM is better, as this only stands in for it. Don't commit either.
"""
import os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def model1(path):
    with open(path, "rb") as file:
        data = file.read()
    rom, at = bytearray(0x3800), 0
    while at < len(data) and data[at] != 2: # it's a /CMD file
        kind, length = data[at], data[at + 1]
        if kind == 1:
            length = (length - 2) & 255 or 256
            address = data[at + 2] | data[at + 3] << 8
            rom[address:address + length] = data[at + 4:at + 4 + length]
            at += 4 + length
        else:
            at += 2 + length
    tables = bytes(rom[0x36AA:0x36AA + 0x4C + 0x46])
    with tempfile.TemporaryDirectory() as folder:
        names = [os.path.join(folder, name) for name in ("rom.bin", "labels")]
        subprocess.run(["z80asm", "-o", names[0], "--label=" + names[1], os.path.join(HERE, "rom1.asm")], check=True)
        with open(names[0], "rb") as file:
            code = file.read() + tables
        with open(names[1]) as file:
            labels = {name: int(value, 16) for name, value in re.findall(r"(\w+):\s+equ \$([0-9a-f]+)", file.read())}
    assert len(code) < 0x7E0
    rom[0x3000:] = code.ljust(0x7E0, b"\xff") # the disks and the printer start at 37E0H
    # From 47DH are the places in its screen routine that LDOS jumps to
    for address, label in ((0, "cold"), (0x46, "device"), (0x66, "cold"), (0x3E3, "keyboard"), (0x3FB, "found"), (0x458, "screen"), (0x47D, "put2"),
                           (0x49A, "get"), (0x4A6, "put2"), (0x506, "control"), (0x58D, "nothing")):
        rom[address:address + 3] = b"\xc3" + labels[label].to_bytes(2, "little")
    rom[0x125] = 0x20 # there's an I here on a Model III
    return bytes(rom)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[2], "wb") as file:
        file.write(model1(sys.argv[1]))
