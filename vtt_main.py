"""
Lanzador principal de Virtual Turntables Pro.
"""
import sys
import os

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from virtual_turntables.app import main

if __name__ == "__main__":
    main()
