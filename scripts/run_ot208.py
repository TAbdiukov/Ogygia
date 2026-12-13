"""OT-208 source and frozen entrypoint; the firmware path is a runtime argument."""
from pathlib import Path
import sys


def main():
    if not getattr(sys, 'frozen', False):
        source = str(Path(__file__).resolve().parents[1] / 'src')
        if source not in sys.path:
            sys.path.insert(0, source)
    from phoneemu.host_startup import start_host_window
    host_result = start_host_window(sys.argv[1:], only_device='alcatel-ot208')
    if host_result is not None:
        return host_result
    from ot208.cli import main as run
    return run()


if __name__ == '__main__':
    raise SystemExit(main())
