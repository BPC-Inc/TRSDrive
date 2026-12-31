# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Makes dist/TRSDrive-Python.zip, for a PC with Python: unzip it and double-click TRSDrive.pyw. On a Mac, type
python3 TRSDrive.pyw
And dist/TRSDrive-Pi.zip, for a Raspberry Pi: bash TRSDrive/pi/setup.sh"""
import os
import zipfile

SHARED = ("trsdrive.py", "README.md", "trs80/DRIVE.CMD", "trs80/GET.BAS", "trs80/PUT.BAS")
ZIPS = {
    "TRSDrive-Python.zip": ("TRSDrive.pyw", "windows/app.py", "windows/system.py", "windows/tray.py", "windows/TRSDrive.ico"),
    "TRSDrive-Pi.zip": ("pi/setup.sh", "pi/google.sh", "pi/sync.sh"),
}

top = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.path.join(top, "dist"), exist_ok=True)
for zipped, names in ZIPS.items():
    with zipfile.ZipFile(os.path.join(top, "dist", zipped), "w", zipfile.ZIP_DEFLATED) as file:
        for name in names + SHARED:
            file.write(os.path.join(top, name), "TRSDrive/" + name)
