# By Steve Brown of 80retro.com with a solid assist from Claude.
"""Starts TRSDrive with its window: double-click this on Windows, or type python3 TRSDrive.pyw on a Mac.
It only needs Python from python.org."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "windows"))
import app

app.main()
