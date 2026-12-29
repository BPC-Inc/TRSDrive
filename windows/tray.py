# By Steve Brown of 80retro.com with a solid assist from Claude.
"""The icon next to the clock. It only uses what comes with Python, as Smart App Control of Windows may not
allow the files of other packages, which nobody signed. Only for Windows."""
import ctypes
import threading
from ctypes import wintypes

LRESULT = ctypes.c_ssize_t
PROCEDURE = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
WM_DESTROY, WM_CLOSE, WM_LBUTTONUP, WM_RBUTTONUP = 0x02, 0x10, 0x202, 0x205
WM_ICON = 0x8001                            # what Windows sends about the icon
ADD, MODIFY, DELETE = 0, 1, 2
MESSAGE, ICON, TIP, INFO = 1, 2, 4, 16


class WindowClass(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("procedure", PROCEDURE), ("class_extra", ctypes.c_int),
                ("window_extra", ctypes.c_int), ("instance", wintypes.HINSTANCE), ("icon", wintypes.HICON),
                ("cursor", wintypes.HANDLE), ("background", wintypes.HBRUSH), ("menu", wintypes.LPCWSTR),
                ("name", wintypes.LPCWSTR)]


class IconData(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("window", wintypes.HWND), ("id", wintypes.UINT), ("flags", wintypes.UINT),
                ("message", wintypes.UINT), ("icon", wintypes.HICON), ("tip", wintypes.WCHAR * 128),
                ("state", wintypes.DWORD), ("state_mask", wintypes.DWORD), ("info", wintypes.WCHAR * 256),
                ("version", wintypes.UINT), ("info_title", wintypes.WCHAR * 64), ("info_flags", wintypes.DWORD),
                ("guid", ctypes.c_byte * 16), ("balloon_icon", wintypes.HICON)]


user = ctypes.WinDLL("user32", use_last_error=True)
shell = ctypes.WinDLL("shell32", use_last_error=True)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
for function, result, *arguments in (
        (kernel.GetModuleHandleW, wintypes.HMODULE, wintypes.LPCWSTR),
        (shell.Shell_NotifyIconW, wintypes.BOOL, wintypes.DWORD, ctypes.POINTER(IconData)),
        (user.RegisterClassW, wintypes.ATOM, ctypes.POINTER(WindowClass)),
        (user.RegisterWindowMessageW, wintypes.UINT, wintypes.LPCWSTR),
        (user.CreateWindowExW, wintypes.HWND, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
         ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE,
         wintypes.LPVOID),
        (user.DefWindowProcW, LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
        (user.DestroyWindow, wintypes.BOOL, wintypes.HWND),
        (user.PostQuitMessage, None, ctypes.c_int),
        (user.PostMessageW, wintypes.BOOL, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
        (user.GetMessageW, ctypes.c_int, ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT),
        (user.DispatchMessageW, LRESULT, ctypes.POINTER(wintypes.MSG)),
        (user.LoadImageW, wintypes.HANDLE, wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int,
         ctypes.c_int, wintypes.UINT),
        (user.GetSystemMetrics, ctypes.c_int, ctypes.c_int),
        (user.CreatePopupMenu, wintypes.HMENU),
        (user.AppendMenuW, wintypes.BOOL, wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR),
        (user.SetMenuDefaultItem, wintypes.BOOL, wintypes.HMENU, wintypes.UINT, wintypes.UINT),
        (user.TrackPopupMenu, wintypes.BOOL, wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
         wintypes.HWND, wintypes.LPVOID),
        (user.DestroyMenu, wintypes.BOOL, wintypes.HMENU),
        (user.GetCursorPos, wintypes.BOOL, ctypes.POINTER(wintypes.POINT)),
        (user.SetForegroundWindow, wintypes.BOOL, wintypes.HWND)):
    function.restype, function.argtypes = result, arguments


class Tray:
    """items are for the menu: a text, what it does, and whether it can be chosen now. A click on the icon does
    the first. All of them are called on a thread of the icon."""
    def __init__(self, icon, title, items):
        self.icon, self._title, self.items = icon, title, items
        self.window = None
        self.shown = False              # whether Windows took the icon
        ready = threading.Event()
        self.thread = threading.Thread(target=self.run, args=(ready,), daemon=True)
        self.thread.start()
        ready.wait(10)

    def run(self, ready):
        try:
            self.procedure = PROCEDURE(self.handle) # kept, as Windows only has its address
            self.restarted = user.RegisterWindowMessageW("TaskbarCreated")
            instance = kernel.GetModuleHandleW(None)
            made = WindowClass(procedure=self.procedure, instance=instance, name="TRSDriveTray")
            user.RegisterClassW(ctypes.byref(made))
            self.window = user.CreateWindowExW(0, "TRSDriveTray", "TRSDrive", 0, 0, 0, 0, 0, None, None, instance, None)
            size = user.GetSystemMetrics(49) # of a small icon
            self.picture = user.LoadImageW(None, self.icon, 1, size, size, 0x10) # an icon, from a file
            self.add()
        finally:
            ready.set()
        message = wintypes.MSG()
        while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user.DispatchMessageW(ctypes.byref(message))

    def tell(self, what, flags=0, **more):
        data = IconData(size=ctypes.sizeof(IconData), window=self.window, id=1, flags=flags, **more)
        return bool(shell.Shell_NotifyIconW(what, ctypes.byref(data)))

    def add(self):
        self.shown = self.tell(ADD, MESSAGE | ICON | TIP, message=WM_ICON, icon=self.picture, tip=self._title[:127])

    def handle(self, window, message, first, second):
        if message == WM_ICON and second == WM_LBUTTONUP:
            self.items[0][1]()
        elif message == WM_ICON and second == WM_RBUTTONUP:
            self.menu()
        elif message == self.restarted: # the taskbar crashed and is back
            self.add()
        elif message == WM_CLOSE:
            self.tell(DELETE)
            user.DestroyWindow(window)
        elif message == WM_DESTROY:
            user.PostQuitMessage(0)
        else:
            return user.DefWindowProcW(window, message, first, second)
        return 0

    def menu(self):
        menu = user.CreatePopupMenu()
        for number, (text, _, enabled) in enumerate(self.items, 1):
            user.AppendMenuW(menu, 0 if enabled() else 1, number, text)
        user.SetMenuDefaultItem(menu, 1, 0)
        at = wintypes.POINT()
        user.GetCursorPos(ctypes.byref(at))
        user.SetForegroundWindow(self.window) # otherwise the menu stays when you click elsewhere
        chosen = user.TrackPopupMenu(menu, 0x182, at.x, at.y, 0, self.window, None) # gives the number
        user.DestroyMenu(menu)
        if chosen:
            self.items[chosen - 1][1]()

    @property
    def title(self):
        return self._title

    @title.setter
    def title(self, title):
        self._title = title
        self.tell(MODIFY, TIP, tip=title[:127])

    def notify(self, text, title):
        self.tell(MODIFY, INFO, info=text[:255], info_title=title[:63], info_flags=1)

    def stop(self):
        user.PostMessageW(self.window, WM_CLOSE, 0, 0)
        if threading.current_thread() is not self.thread:
            self.thread.join(5)
