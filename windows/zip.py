# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Makes dist/TRSDrive-Python.zip, for a PC with Python: unzip it and double-click TRSDrive.pyw. On a Mac, type
python3 TRSDrive.pyw"""
import os
import zipfile

FILES = ("TRSDrive.pyw", "trsdrive.py", "README.md", "windows/app.py", "windows/system.py", "windows/tray.py",
         "windows/TRSDrive.ico", "trs80/DRIVE.CMD", "trs80/GET.BAS", "trs80/PUT.BAS")

top = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.path.join(top, "dist"), exist_ok=True)
with zipfile.ZipFile(os.path.join(top, "dist", "TRSDrive-Python.zip"), "w", zipfile.ZIP_DEFLATED) as file:
    for name in FILES:
        file.write(os.path.join(top, name), "TRSDrive/" + name)
