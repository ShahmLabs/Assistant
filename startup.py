from pathlib import Path
from runpy import run_path
import sys

if __name__ == '__main__':
    desktop = Path(__file__).resolve().parent / 'desktop'
    sys.path.insert(0, str(desktop))
    run_path(str(desktop / 'startup.py'), run_name='__main__')
