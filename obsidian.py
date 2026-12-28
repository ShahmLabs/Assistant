from pathlib import Path
from runpy import run_path
import sys

if __name__ == '__main__':
    integrations = Path(__file__).resolve().parent / 'integrations'
    sys.path.insert(0, str(integrations))
    run_path(str(integrations / 'obsidian.py'), run_name='__main__')
