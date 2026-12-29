# By Steve Brown of 80retro.com with a solid assist from Claude.
"""TRSDrive with a window, for Windows and macOS. The work itself is in trsdrive.py, which also runs without this.

  python windows/app.py            with a window
  python windows/app.py --hidden   starts next to the clock, or in the Dock of a Mac
  python windows/app.py --quit     stops the copy that's running

TRSDrive.pyw starts it too, with a double click. It only needs Python. build.ps1 makes a program of it that
doesn't even need that, but which Smart App Control of Windows may block, as nobody signed it. mac/build.sh makes
one for a Mac.
"""
import os
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import filedialog, font as tkfont, messagebox, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import system
import trsdrive

# In the finished program, everything is in one place
SOURCE = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(HERE)), "trs80")
ICON = os.path.join(getattr(sys, "_MEIPASS", HERE), "TRSDrive.ico")
GOOD, BAD, WAIT = "#1a7f37", "#b42318", "#6b7280"
PC = "Mac" if system.MAC else "PC"
if system.MAC: # these can be read on its dark windows too
    GOOD, BAD = "#238b45", "#d93a2b"
DRIVE_PAGE = "https://www.google.com/drive/download/"


class App:
    def __init__(self, hidden=False):
        self.todo = queue.Queue()       # things other threads want done on this one
        self.server = self.tray = None
        self.address, self.public, self.drive = "?", False, None
        self.asking = False             # whether to replace files on the TRS-80
        self.problem = None             # what's wrong with the folder or the port
        self.config = trsdrive.read_config()
        self.closing = threading.Event()
        self.look = threading.Event()   # look at everything again now
        self.build()
        trsdrive.log = lambda message: self.later(self.happened, message)
        if system.WINDOWS:
            self.start_tray()
        # --hidden is for starting with Windows. Without a folder there's something to do first
        self.stays = bool(self.tray) or system.MAC # without its window. On a Mac it's in the Dock then
        if hidden and self.stays and self.config.get("folder"):
            self.root.withdraw()
        system.listen("show", lambda: self.later(self.show))
        system.listen("quit", lambda: self.later(self.quit))
        threading.Thread(target=self.watch, daemon=True).start()
        self.refresh()
        self.follow()
        self.work()

    # ---- The window ----

    def build(self):
        self.root = root = tk.Tk()
        root.title(f"TRSDrive {trsdrive.VERSION}")
        root.protocol("WM_DELETE_WINDOW", self.close)
        if system.WINDOWS:
            root.iconbitmap(default=ICON)
        unit = root.winfo_fpixels("1i") / 96 # bigger on a screen with small pixels
        if system.MAC: # which does that by itself
            unit = 1
            self.mac_menu()
        size = lambda n: round(n * unit)
        font, points = (tkfont.nametofont("TkDefaultFont").actual("family"), (20, 13)) if system.MAC else ("Segoe UI", (15, 10))
        style = ttk.Style()
        style.configure("Title.TLabel", font=(font, points[0], "bold"))
        style.configure("Head.TLabel", font=(font, points[1], "bold"))
        style.configure("Quiet.TLabel", foreground=WAIT)

        main = ttk.Frame(root, padding=size(18))
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)
        self.wide = size(500)
        text = lambda parent, **more: ttk.Label(parent, wraplength=self.wide, justify="left", **more)

        self.title = ttk.Label(main, style="Title.TLabel")
        self.title.grid(sticky="w")
        self.detail = text(main)
        self.detail.grid(sticky="w", pady=(size(2), size(16)))

        ttk.Label(main, text="Shared folder", style="Head.TLabel").grid(sticky="w")
        self.folder = text(main)
        self.folder.grid(sticky="w", pady=(size(2), size(6)))
        row = ttk.Frame(main)
        row.grid(sticky="w", pady=(0, size(16)))
        self.suggest = ttk.Button(row, command=self.use_suggestion)
        self.choose_button = ttk.Button(row, text="Choose folder\u2026", command=self.choose)
        self.choose_button.pack(side="left")
        self.open_button = ttk.Button(row, text="Open folder", command=self.open)
        self.open_button.pack(side="left", padx=size(8))
        self.get_drive = ttk.Button(row, text="Get Google Drive", command=lambda: webbrowser.open(DRIVE_PAGE))

        ttk.Label(main, text="DRIVE, the program for the TRS-80", style="Head.TLabel").grid(sticky="w")
        self.programs = text(main)
        self.programs.grid(sticky="w", pady=(size(2), size(6)))
        self.programs_button = ttk.Button(main, text="Put DRIVE in the folder", command=self.put_programs)
        self.programs_button.grid(sticky="w", pady=(0, size(16)))

        ttk.Label(main, text="Send to the TRS-80", style="Head.TLabel").grid(sticky="w")
        self.sending = text(main)
        self.sending.grid(sticky="w", pady=(size(2), size(6)))
        row = ttk.Frame(main)
        row.grid(sticky="w", pady=(0, size(16)))
        self.send_button = ttk.Button(row, text="Send files\u2026", command=self.send)
        self.send_button.pack(side="left")
        self.cancel_button = ttk.Button(row, text="Don't send", command=self.cancel)
        self.cancel_button.pack(side="left", padx=size(8))

        ttk.Label(main, text="Activity", style="Head.TLabel").grid(sticky="w")
        frame = ttk.Frame(main)
        frame.grid(sticky="nsew", pady=(size(4), size(12)))
        main.rowconfigure(frame.grid_info()["row"], weight=1)
        self.activity = tk.Listbox(frame, height=8, activestyle="none", relief="solid", borderwidth=1,
                                   highlightthickness=0)
        bar = ttk.Scrollbar(frame, command=self.activity.yview)
        self.activity.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.activity.pack(fill="both", expand=True)

        self.along = tk.BooleanVar(root, system.starts_along() if system.can_start_along() else False)
        self.along_box = ttk.Checkbutton(main, variable=self.along, command=self.set_along,
                                         text=f"Start TRSDrive when I {'log' if system.MAC else 'sign'} in to {'my Mac' if system.MAC else 'Windows'}")
        if system.can_start_along():
            self.along_box.grid(sticky="w")
        root.minsize(self.wide + size(40), size(620))

    def mac_menu(self):
        """The bar at the top of the screen, and what a Mac asks of a program."""
        root = self.root
        bar = tk.Menu(root)
        about = tk.Menu(bar, name="apple", tearoff=False) # Tk adds the rest, such as Quit
        about.add_command(label="About TRSDrive", command=lambda: root.tk.call("tk::mac::standardAboutPanel"))
        bar.add_cascade(menu=about)
        file = tk.Menu(bar, tearoff=False)
        file.add_command(label="Send Files\u2026", command=lambda: self.send_button.invoke())
        file.add_command(label="Open Folder", command=lambda: self.open_button.invoke())
        file.add_separator()
        file.add_command(label="Close Window", accelerator="Command-W", command=self.close)
        bar.add_cascade(label="File", menu=file)
        bar.add_cascade(label="Window", menu=tk.Menu(bar, name="window", tearoff=False))
        root.configure(menu=bar)
        root.bind("<Command-w>", lambda event: self.close())
        root.createcommand("tk::mac::Quit", self.quit)
        root.createcommand("tk::mac::ReopenApplication", self.show) # a click in the Dock

    def refresh(self):
        """Shows how things are."""
        folder = self.config.get("folder")
        title, detail, color = "Starting\u2026", "", WAIT
        if not folder:
            title = "Choose a folder to start"
            detail = "The TRS-80 can fetch and replace every file in it, so use a folder in Google Drive just for this."
        elif self.problem:
            title, detail, color = "Not ready", self.problem, BAD
        elif self.server and self.address == "?":
            title, detail, color = "Not ready", f"This {PC} isn't connected to a network.", BAD
        elif self.server and self.public:
            title, color = "The TRS-80 may not get through", BAD
            detail = ("Windows treats this network as public. If it's your home network, open Settings > Network & "
                      "internet, choose the network's properties, and set it to Private.")
        elif self.server:
            title, color = "Ready", GOOD
            detail = f"The TRS-80 can reach this {PC} at {self.address}."
        self.title.configure(text=title, foreground=color)
        self.detail.configure(text=detail)
        self.folder.configure(text=folder or "None yet.")
        self.open_button.state(["!disabled" if folder else "disabled"])
        for button, wanted in ((self.suggest, not folder and self.drive), (self.get_drive, not folder and not self.drive)):
            if not wanted:
                button.pack_forget()
            elif not button.winfo_manager():
                button.pack(side="left", padx=(0, 8), **({"before": self.choose_button} if button is self.suggest else {}))
        if self.drive:
            # The whole path is long on a Mac
            self.suggest.configure(text="Use TRS80 in Google Drive" if system.MAC else
                                   f"Use {os.path.join(self.drive, 'TRS80')}")
        self.programs_button.state(["!disabled" if folder and not self.problem and self.address != "?" else "disabled"])
        last = self.config.get("programs_address")
        if last and self.address not in ("?", last):
            say = (f"This {PC}'s address was {last} and is now {self.address}, so DRIVE on the TRS-80 can't find it. "
                   "Press A in DRIVE and type the new one. A fixed address in your router prevents this.")
        else:
            say = ("Type DRIVE on the TRS-80 to fetch and send files. This puts the newest DRIVE.CMD in the folder, "
                   f"with this {PC}'s address filled in. Fetch it with the DRIVE that you have, and save it as DRIVE/CMD.")
        self.programs.configure(text=say)
        if self.tray:
            self.tray.title = f"TRSDrive: {title}"
        self.show_sending()

    def happened(self, message):
        self.activity.insert("end", time.strftime("%H:%M  ") + message)
        if self.activity.size() > 500:
            self.activity.delete(0)
        self.activity.see("end")

    # ---- What the buttons do ----

    def choose(self):
        start = self.config.get("folder") or self.drive or os.path.expanduser("~")
        folder = filedialog.askdirectory(parent=self.root, title="Folder to share with the TRS-80", initialdir=start,
                                         mustexist=True)
        if folder:
            self.use(folder)

    def use_suggestion(self):
        folder = os.path.join(self.drive, "TRS80")
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as error:
            return messagebox.showerror("TRSDrive", f"I can't make that folder: {error.strerror}", parent=self.root)
        self.use(folder)

    def use(self, folder):
        try:
            folder = trsdrive.usable_folder(folder)
            self.save(folder=folder)
        except trsdrive.BadFolder as problem:
            return messagebox.showerror("TRSDrive", str(problem), parent=self.root)
        if self.server:
            self.server.files = trsdrive.Files(folder)
        self.problem = None
        self.happened(f"Sharing {folder}")
        self.look.set()
        self.refresh()

    def open(self):
        try:
            system.open_folder(self.config["folder"])
        except OSError:
            messagebox.showerror("TRSDrive", "I can't open the folder. Is Google Drive running?", parent=self.root)

    def put_programs(self):
        files = self.server.files if self.server else trsdrive.Files(self.config["folder"])
        try:
            with files.lock:
                for name, data in trsdrive.programs(SOURCE, self.address).items():
                    files.put(name, data) # keeps the old one, if there was one
        except trsdrive.Problem as problem:
            return messagebox.showerror("TRSDrive", str(problem), parent=self.root)
        self.save(programs_address=self.address)
        self.happened(f"Put DRIVE.CMD in the folder, for {self.address}")
        self.refresh()

    def send(self):
        paths = filedialog.askopenfilenames(parent=self.root, title="Files to send to the TRS-80")
        wrong = []
        for path in paths:
            try:
                self.happened(f"Sending {self.server.outbox.add(path)}")
            except OSError as error:
                wrong.append(f"I can't read {os.path.basename(path)}: {error.strerror}")
            except trsdrive.Problem as problem:
                wrong.append(str(problem))
        self.show_sending()
        if wrong:
            messagebox.showerror("TRSDrive", "\n".join(wrong), parent=self.root)

    def cancel(self):
        self.server.outbox.clear()
        self.happened("Not sending the rest")
        self.show_sending()

    def show_sending(self):
        box = self.server and self.server.outbox
        count = len(box.items) if box else 0
        waiting = box and box.waiting()
        if count:
            say = f"{count} file{'s' if count > 1 else ''} to go. "
            say += "The TRS-80 is getting them." if waiting else "Type DRIVE WAIT on the TRS-80 to get them."
        elif waiting:
            say = "The TRS-80 is waiting for files."
        else:
            say = ("Type DRIVE WAIT on the TRS-80, or DRIVE WAIT :1 for drive 1. Until you press BREAK there, it saves "
                   "what you send from here.")
        if self.sending["text"] != say:
            self.sending.configure(text=say)
        self.send_button.state(["!disabled" if box else "disabled"])
        self.cancel_button.state(["!disabled" if count else "disabled"])

    def follow(self):
        """Every second, looks at what the TRS-80 did with the files that were sent."""
        self.root.after(1000, self.follow)
        self.show_sending()
        box = self.server and self.server.outbox
        if box and box.there and not box.items and not self.asking:
            self.asking = True # the message box lets this go on
            self.show()
            names = [item[0] for item in box.there]
            some = ", ".join(names[:10]) + (f" and {len(names) - 10} more" if len(names) > 10 else "")
            replace = messagebox.askyesno("TRSDrive", f"On the TRS-80's disk already: {some}.\n\nReplace? What's on "
                                          "that disk is lost then.", default="no", parent=self.root)
            for name in box.decide(replace):
                self.happened(f"{'Replacing' if replace else 'Not replacing'} {name}")
            self.asking = False
            self.show_sending()

    def set_along(self):
        try:
            system.start_along(self.along.get())
        except OSError as error:
            self.along.set(not self.along.get())
            messagebox.showerror("TRSDrive", f"{'macOS' if system.MAC else 'Windows'} didn't allow that: {error.strerror}", parent=self.root)

    def save(self, **changes):
        self.config.update(changes)
        try:
            trsdrive.save_config(**changes)
        except OSError as error:
            messagebox.showwarning("TRSDrive", f"I can't remember this for next time: {error.strerror}", parent=self.root)

    # ---- Next to the clock ----

    def start_tray(self):
        import tray
        item = lambda text, do, enabled=lambda: True: (text, lambda: self.later(do), enabled)
        self.tray = tray.Tray(ICON, "TRSDrive", [
            item("Open TRSDrive", self.show),
            item("Open folder", self.open, lambda: bool(self.config.get("folder"))),
            item("Quit", self.quit)])

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def close(self):
        """The window closes, but the TRS-80 can still get at its files."""
        if not self.stays:
            return self.quit()
        self.root.withdraw()
        if not self.config.get("told_about_tray"):
            self.save(told_about_tray=True)
            if not self.tray:
                return messagebox.showinfo("TRSDrive", "TRSDrive keeps running, so that the TRS-80 can get at its files. "
                                           "Click it in the Dock to see it again. To stop it, choose Quit there.")
            self.tray.notify("TRSDrive keeps running here, next to the clock. Right-click it to quit.", "TRSDrive")

    def quit(self):
        self.closing.set()
        self.look.set()
        if self.tray:
            self.tray.stop()
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        self.root.destroy()

    # ---- In the background ----

    def later(self, do, *with_these):
        """Does something on the window's own thread, the only one that may touch it."""
        self.todo.put((do, with_these))

    def work(self):
        self.root.after(100, self.work) # first, as a message box may keep what's below waiting
        while not self.closing.is_set():
            try:
                do, with_these = self.todo.get_nowait()
            except queue.Empty:
                return
            do(*with_these)

    def watch(self):
        """Looks every few seconds at what can change by itself. Google Drive may be slow, so not on the window's thread."""
        checked, checked_at, public, server = None, 0, False, None
        while not self.closing.is_set():
            self.look.clear()
            folder, problem = self.config.get("folder"), None
            drive = system.google_drive() if not folder else self.drive
            if folder:
                try:
                    trsdrive.Files(folder).all()
                except trsdrive.Problem:
                    problem = "I can't open the folder. Is Google Drive running?"
                    if system.MAC:
                        problem += (" Or it needs your permission: see System Settings > Privacy & Security > Files & "
                                    "Folders > TRSDrive.")
                if not server:
                    try:
                        server = trsdrive.Server(("", int(os.environ.get("TRSDRIVE_PORT", trsdrive.PORT))), trsdrive.Handler)
                        server.files = trsdrive.Files(folder)
                        threading.Thread(target=server.serve_forever, daemon=True).start()
                    except OSError:
                        problem = f"Another program uses port {trsdrive.PORT}. Is trsdrive.py still running somewhere?"
            address = trsdrive.own_address()
            if server and address != "?" and (address != checked or time.monotonic() - checked_at > 30):
                checked, checked_at, public = address, time.monotonic(), system.network_is_public(address)
            self.later(self.found, folder, server, problem, address, public, drive)
            self.look.wait(5)

    def found(self, folder, server, problem, address, public, drive):
        if server and not self.server:
            self.server = server
        if folder != self.config.get("folder"): # changed meanwhile, so this is about the old one
            if self.server:
                self.server.files = trsdrive.Files(self.config["folder"])
            problem = None
        new = problem, address, public, drive
        if new != (self.problem, self.address, self.public, self.drive) or self.title["text"].startswith("Starting"):
            self.problem, self.address, self.public, self.drive = new
            self.refresh()


def main():
    def stop_other():
        end = time.monotonic() + 15
        while system.tell_other("quit") and time.monotonic() < end:
            time.sleep(0.3)

    if "--quit" in sys.argv: # the installer waits for this, as it can't replace a program that runs
        return stop_other()
    # A copy that runs already only has to show itself, but another version makes place for this one
    this = [trsdrive.VERSION, HERE]
    if trsdrive.read_config().get("running") != this:
        stop_other()
    if system.tell_other("show"):
        return
    system.sharp()
    app = App(hidden="--hidden" in sys.argv)
    app.save(running=this)
    app.root.mainloop()


if __name__ == "__main__":
    main()
