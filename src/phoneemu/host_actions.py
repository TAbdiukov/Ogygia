"""Host-only file selection, ROM launch and per-device operating instructions."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from .device_definition import definition_directory


def language_guide(device_id):
    """Missing or malformed optional help must never prevent a phone from running."""
    # A future device may supply the same optional file without adding host
    # renderer code. Validate identifiers before constructing its path.
    from .device_definition import device_ids
    if device_id not in device_ids():
        return None
    try:
        value = json.loads((definition_directory() / device_id / 'language-guide.json').read_text(encoding='utf8'))
    except (OSError, ValueError, TypeError):
        return None
    if (not isinstance(value, dict) or value.get('device_id') != device_id
            or not isinstance(value.get('steps'), list) or not value['steps']
            or any(not isinstance(step, str) or not step.strip() for step in value['steps'])):
        return None
    return tuple(value['steps'])


def choose_firmware():
    """Use the platform file chooser; no firmware path is inferred or overwritten."""
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    try:
        root.withdraw()
        root.attributes('-topmost', True)
        return filedialog.askopenfilename(parent=root, title='Open phone firmware',
            filetypes=(('Phone firmware', '*.bif *.dat *.bin'), ('All files', '*.*'))) or None
    finally:
        root.destroy()


def firmware_command(path):
    image = Path(path).resolve()
    if not image.is_file():
        raise ValueError('Choose an existing firmware image')
    if getattr(sys, 'frozen', False):
        return [sys.executable, str(image)]
    return [sys.executable, str(Path(__file__).resolve().parents[2] / 'run.py'), str(image)]


def launch_firmware(path):
    """Called after the old runtime has saved its storage and released resources."""
    return subprocess.Popen(firmware_command(path))
