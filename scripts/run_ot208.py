"""OT-208 source and frozen entrypoint; the firmware path is a runtime argument."""
from pathlib import Path
import sys


def main():
    if not getattr(sys, 'frozen', False):
        source = str(Path(__file__).resolve().parents[1] / 'src')
        if source not in sys.path:
            sys.path.insert(0, source)
    from ot208.cli import main as run
    return run()


if __name__ == '__main__':
    raise SystemExit(main())
