# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Makes DRIVE.CMD of DRIVE.ASM: python trs80/build.py
Needs z80asm (on Debian and Ubuntu: apt install z80asm). With --check it only tells whether DRIVE.CMD is up to date.
"""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import trsdrive

START = 0x5200


def build():
    with tempfile.TemporaryDirectory() as folder:
        binary = os.path.join(folder, "drive.bin")
        with open(os.path.join(folder, "version.inc"), "w") as file: # for the title of the screen
            file.write(f'        defb "{trsdrive.VERSION}"\n')
        subprocess.run(["z80asm", "-I", folder, "-o", binary, os.path.join(HERE, "DRIVE.ASM")], check=True)
        with open(binary, "rb") as file:
            code = file.read()
    # Parts of up to 256 bytes: 1, the length with the address in it, the address. Then 2 and where to start
    result = b""
    for at in range(0, len(code), 256):
        part = code[at:at + 256]
        result += bytes([1, (len(part) + 2) & 255]) + (START + at).to_bytes(2, "little") + part
    return result + b"\x02\x02" + START.to_bytes(2, "little")


if __name__ == "__main__":
    path = os.path.join(HERE, "DRIVE.CMD")
    if sys.argv[1:] == ["--check"]:
        with open(path, "rb") as file:
            sys.exit(0 if file.read() == build() else "DRIVE.CMD isn't what DRIVE.ASM makes. Run build.py.")
    with open(path, "wb") as file:
        file.write(build())
    print(f"DRIVE.CMD: {os.path.getsize(path)} bytes")
