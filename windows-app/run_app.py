"""Entry script for PyInstaller (and `python run_app.py`)."""
import sys

from teluguconnect_desktop.app import main

if __name__ == "__main__":
    sys.exit(main())
