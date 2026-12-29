# By Steve Brown of 80retro.com with a solid assist from Claude.
"""What TRSDrive needs from Windows or macOS: one copy at a time, starting along, and the kind of network.
On Linux some of these do nothing. There it's only for trying the window."""
import glob
import os
import plistlib
import socket
import subprocess
import sys
import threading

import trsdrive

WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"
STARTUP = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "TRSDrive"
AGENT = "~/Library/LaunchAgents/local.trsdrive.plist" # what a Mac starts along

if WINDOWS:
    import ctypes
    import winreg
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateEventW.argtypes = wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR
    kernel.CreateEventW.restype = wintypes.HANDLE
    kernel.SetEvent.argtypes = wintypes.HANDLE,
    kernel.CloseHandle.argtypes = wintypes.HANDLE,
    kernel.WaitForSingleObject.argtypes = wintypes.HANDLE, wintypes.DWORD


def _event(what):
    """An event that all copies of the program share, and whether another copy has it."""
    handle = kernel.CreateEventW(None, False, False, f"Local\\{NAME}-{what}")
    return handle, ctypes.get_last_error() == 183 # ERROR_ALREADY_EXISTS


def tell_other(what):
    """Tells the copy that's running already to "show" itself or to "quit". False if there is none."""
    if not WINDOWS:
        return _tell_socket(what)
    handle, there = _event(what)
    if handle and there:
        # Without this, Windows doesn't let the other copy come to the front
        ctypes.windll.user32.AllowSetForegroundWindow(wintypes.DWORD(-1))
        kernel.SetEvent(handle)
    if handle:
        kernel.CloseHandle(handle)
    return bool(there)


def listen(what, do):
    """Calls do, on a thread of its own, each time another copy tells this one what."""
    if not WINDOWS:
        return _listen_socket(what, do)
    handle, _ = _event(what)

    def wait():
        while kernel.WaitForSingleObject(handle, 0xFFFFFFFF) == 0:
            do()
    threading.Thread(target=wait, daemon=True).start()


# Without Windows, the copies talk through a socket next to the settings. It's a file that only this user can open
_doing = {}


def _socket_path():
    return os.path.splitext(trsdrive.CONFIG)[0] + ".sock"


def _tell_socket(what):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.settimeout(5)
        try:
            peer.connect(_socket_path())
        except OSError: # it isn't there, or nobody listens any more
            return False
        try:
            peer.sendall(what.encode())
            peer.shutdown(socket.SHUT_WR)
            peer.recv(1) # until it has read that
        except OSError:
            pass
        return True


def _listen_socket(what, do):
    first = not _doing
    _doing[what] = do
    if not first:
        return
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        if os.path.exists(_socket_path()): # main() knows already that nobody listens
            os.unlink(_socket_path())
        server.bind(_socket_path())
        os.chmod(_socket_path(), 0o600)
        server.listen()
    except OSError: # then it only can't be told anything
        return server.close()

    def wait():
        while True:
            peer, _ = server.accept()
            with peer:
                peer.settimeout(5)
                try:
                    _doing.get(peer.recv(20).decode("ascii", "replace"), lambda: None)()
                except OSError:
                    pass
    threading.Thread(target=wait, daemon=True).start()


def sharp():
    """Real pixels, instead of a stretched and blurry window."""
    if WINDOWS:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def can_start_along():
    return WINDOWS or MAC


def _mac_command():
    """The same for a Mac, which wants a list."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--hidden"]
    top = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [sys.executable, os.path.join(top, "TRSDrive.pyw"), "--hidden"]


def _command():
    """What starts this program without its window."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --hidden'
    python = os.path.join(os.path.dirname(sys.executable), "pythonw.exe") # the one without a black window
    top = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return f'"{python if os.path.exists(python) else sys.executable}" "{os.path.join(top, "TRSDrive.pyw")}" --hidden'


def starts_along():
    if MAC:
        try:
            with open(os.path.expanduser(AGENT), "rb") as file:
                return plistlib.load(file).get("ProgramArguments") == _mac_command() # and not a copy somewhere else
        except (OSError, ValueError, plistlib.InvalidFileException):
            return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP) as key:
            return winreg.QueryValueEx(key, NAME)[0] == _command() # and not a copy somewhere else
    except OSError:
        return False


def start_along(yes):
    if MAC:
        path = os.path.expanduser(AGENT)
        if not yes:
            if os.path.exists(path):
                os.unlink(path)
            return
        # A downloaded program that wasn't moved runs from a place that is gone next time, and so does one on a disk image
        if "/AppTranslocation/" in sys.executable or sys.executable.startswith("/Volumes/TRSDrive"):
            raise OSError(0, "move TRSDrive to the Applications folder first, and open it there")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as file:
            plistlib.dump({"Label": os.path.basename(path)[:-6], "ProgramArguments": _mac_command(), "RunAtLoad": True,
                           "ProcessType": "Interactive", "LimitLoadToSessionType": "Aqua"}, file)
        return
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, STARTUP, access=winreg.KEY_SET_VALUE) as key:
        if yes:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, _command())
        else:
            try:
                winreg.DeleteValue(key, NAME)
            except FileNotFoundError:
                pass


def network_is_public(address):
    """Whether Windows treats the network with this address as public, and so keeps the TRS-80 out."""
    if not WINDOWS:
        return False
    command = ("(Get-NetConnectionProfile -InterfaceIndex "
               f"(Get-NetIPAddress -IPAddress {address}).InterfaceIndex).NetworkCategory")
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command], timeout=30,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.stdout.strip() == "Public"


def google_drive():
    """The My Drive folder of Google Drive for desktop, if it's there."""
    places = [f"{letter}:\\My Drive" for letter in "GHIJKLMNOPQRSTUVWXYZDEF"] if WINDOWS else []
    if MAC: # one for each account
        places += sorted(glob.glob(os.path.expanduser("~/Library/CloudStorage/GoogleDrive-*/My Drive")))
    places += [os.path.expanduser(os.path.join("~", *names)) for names in (("My Drive",), ("Google Drive", "My Drive"))]
    return next((place for place in places if os.path.isdir(place)), None)


def open_folder(folder):
    if WINDOWS:
        os.startfile(folder)
    elif MAC:
        if subprocess.run(["/usr/bin/open", folder], capture_output=True).returncode:
            raise OSError(0, "open failed")
    else:
        subprocess.Popen(["xdg-open", folder])
