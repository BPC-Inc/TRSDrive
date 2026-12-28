"""A TRS-80 with LDOS in the emulator, for the tests: types on it, reads its screen and gives its disks.
Linux only. Needs Xvfb, xdotool, ImageMagick, and z80asm for a Model I without its own ROM."""
import os, queue, re, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import rom1
from disk import Disk

QUIET = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
KEYS = {"?": "question", "\n": "Return", "/": "slash", ":": "colon", ".": "period", " ": "space", "-": "minus", "*": "asterisk"}


class Machine:
    """out is a folder for this machine, screen a number for its X display that nothing else uses."""
    def __init__(self, model, emulator, rom, disks, out, screen):
        self.out, self.started = out, []
        self.env = dict(os.environ, DISPLAY=f":{screen}", SDL_AUDIODRIVER="dummy", HOME=out)
        if model == 1 and rom.endswith(".iii"):
            with open(os.path.join(out, "model1.rom"), "wb") as file:
                file.write(rom1.model1(rom))
            rom = os.path.join(out, "model1.rom")
        self.start("Xvfb", f":{screen}", "-screen", "0", "700x440x24")
        time.sleep(1)
        command = ["stdbuf", "-oL", emulator, "-debug", "-model", str(model), f"-romfile{model}", rom]
        for n, disk in enumerate(disks):
            command += [f"-disk{n}", disk]
        self.emulator = self.start(*command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.lines = queue.Queue()
        threading.Thread(target=self.listen, daemon=True).start()
        self.tell("run")
        time.sleep(1.5)
        self.run("xdotool", "mousemove", "300", "200", "click", "1")

    def start(self, *command, **more):
        self.started.append(subprocess.Popen(command, cwd=self.out, env=self.env, **{**QUIET, **more}))
        return self.started[-1]

    def run(self, *command):
        return subprocess.run(command, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20).stdout

    def key(self, *names):
        for name in names:
            self.run("xdotool", "keydown", name)
            time.sleep(.07)
            self.run("xdotool", "keyup", name)
            time.sleep(.07)

    def type(self, text):
        self.key(*(KEYS.get(character, character) for character in text))

    def screen(self):
        """The 16 lines of the screen, by way of the emulator's debugger."""
        self.run("xdotool", "key", "F9")
        self.tell("3c00 , 4000 /")
        got = b""
        while not re.search(rb"(?m)^3ff0:?.*\n", got):
            part = self.lines.get(timeout=10)
            got += part
        self.tell("cont")
        memory = b""
        for line in got.decode("latin1").splitlines():
            if match := re.match(r"(?:\(zbx\) )?(3[c-f][0-9a-f]0):?\s+((?:[0-9a-f]{2}\s+){16})", line + " "):
                memory += bytes.fromhex(match[2])
        assert len(memory) == 1024, len(memory)
        text = "".join(chr(c + 64 if c < 32 else c) if c < 127 else "#" for c in memory)
        return "\n".join(text[at:at + 64].rstrip() for at in range(0, 1024, 64))

    def tell(self, command):
        self.emulator.stdin.write(command.encode() + b"\n")
        self.emulator.stdin.flush()

    def listen(self):
        for line in self.emulator.stdout:
            self.lines.put(line)

    def until(self, text, seconds=20):
        end = time.monotonic() + seconds
        while text not in (screen := self.screen()):
            if time.monotonic() > end:
                self.picture("failed.png")
                raise AssertionError(f"no {text!r} on the screen, but:\n{screen}")
            time.sleep(.15)
        return screen

    def picture(self, name):
        self.run("import", "-window", "root", os.path.join(self.out, name))

    def stop(self):
        self.emulator.terminate()
        try:
            self.emulator.wait(5)
        except subprocess.TimeoutExpired:
            pass
        for process in reversed(self.started):
            process.kill()
            process.wait()
