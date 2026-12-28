"""Starts TRSDrive with its window: double-click this on Windows. It only needs Python from python.org."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "windows"))
import app

app.main()
