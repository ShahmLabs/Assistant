from pathlib import Path
from runpy import run_path
import sys

if __name__ == '__main__':
    gateway = Path(__file__).resolve().parent / 'gateway'
    sys.path.insert(0, str(gateway))
    run_path(str(gateway / 'gateway.pyw'), run_name='__main__')
