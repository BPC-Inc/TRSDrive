"""What TRSDrive needs from Windows: one copy at a time, starting along, and the kind of network.
Elsewhere these do nothing, so that the window can be tried on other computers."""
import os
import subprocess
import sys
import threading

WINDOWS = sys.platform == "win32"
STARTUP = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "TRSDrive"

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
        return False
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
        return
    handle, _ = _event(what)

    def wait():
        while kernel.WaitForSingleObject(handle, 0xFFFFFFFF) == 0:
            do()
    threading.Thread(target=wait, daemon=True).start()


def sharp():
    """Real pixels, instead of a stretched and blurry window."""
    if WINDOWS:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def can_start_along():
    return WINDOWS


def _command():
    """What starts this program without its window."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --hidden'
    python = os.path.join(os.path.dirname(sys.executable), "pythonw.exe") # the one without a black window
    top = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return f'"{python if os.path.exists(python) else sys.executable}" "{os.path.join(top, "TRSDrive.pyw")}" --hidden'


def starts_along():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP) as key:
            return winreg.QueryValueEx(key, NAME)[0] == _command() # and not a copy somewhere else
    except OSError:
        return False


def start_along(yes):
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
    places += [os.path.expanduser(os.path.join("~", *names)) for names in (("My Drive",), ("Google Drive", "My Drive"))]
    return next((place for place in places if os.path.isdir(place)), None)


def open_folder(folder):
    if WINDOWS:
        os.startfile(folder)
    else:
        subprocess.Popen(["xdg-open", folder])
