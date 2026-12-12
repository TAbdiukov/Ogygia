"""Host-only launch, community links and per-device operating instructions."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from types import MappingProxyType

from .device_definition import definition_directory
from .errors import MissingSaveStateError


REBOOT_PHONE_LABEL = 'Reboot phone'
PHONE_OFF_REBOOT_STATUS = f'Phone is off — choose {REBOOT_PHONE_LABEL}'


HELP_LINKS = MappingProxyType({
    'wiki': ('Legacy Computing Wiki', 'https://lpcwiki.miraheze.org/wiki/Main_Page'),
    'support': ('ROMphonix Club Discord server', 'https://discord.gg/83qJNqt48c'),
})


def show_action_error(window, message, error):
    """An empty save slot uses the same notice interval as a successful load."""
    if isinstance(error, MissingSaveStateError):
        window.set_notice(message)
    else:
        window.set_notice(message, timeout=None)


def open_help_link(action):
    """Open only the bundled community links, following an explicit menu click."""
    import webbrowser
    if action not in HELP_LINKS:
        raise ValueError('Unknown help link')
    return webbrowser.open(HELP_LINKS[action][1], new=2)


def about_details():
    """Use the bundled version and device registry, also in frozen packages."""
    from . import __version__
    from .device_definition import device_ids, get_device_definition
    names = []
    for device_id in device_ids():
        try:
            names.append(get_device_definition(device_id).display_name)
        except (OSError, ValueError, TypeError):
            # Optional host information cannot stop the running phone.
            continue
    return __version__, tuple(names)


def language_guide(device_id):
    return _operating_guide(device_id, 'language-guide.json')


def no_sim_guide(device_id):
    return _operating_guide(device_id, 'no-sim-guide.json')


def _operating_guide(device_id, filename):
    """Missing or malformed optional help must never prevent a phone from running."""
    # A future device may supply the same optional file without adding host
    # renderer code. Validate identifiers before constructing its path.
    from .device_definition import device_ids
    if device_id not in device_ids():
        return None
    try:
        value = json.loads((definition_directory() / device_id / filename).read_text(encoding='utf8'))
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


def choose_nvram(*, export=False, device_id=None):
    """Choose a portable NVRAM bundle without exposing local backing paths."""
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    try:
        root.withdraw()
        root.attributes('-topmost', True)
        options = dict(parent=root, title='Export NVRAM' if export else 'Import NVRAM',
                       filetypes=(('Phone NVRAM bundle', '*.ppnv'), ('All files', '*.*')))
        if export:
            return filedialog.asksaveasfilename(**options, defaultextension='.ppnv',
                                               initialfile=f'{device_id or "phone"}.ppnv') or None
        return filedialog.askopenfilename(**options) or None
    finally:
        root.destroy()


def choose_phone_file(filetypes=()):
    """Select an external file for a device-owned native transfer service."""
    import tkinter
    from tkinter import filedialog
    if not filetypes:
        filetypes = (
            ('Phone files', '*.jpg *.jpeg *.gif *.bmp *.png *.jar *.mid *.midi *.wav *.amr *.mp3'),
            ('Images', '*.jpg *.jpeg *.gif *.bmp *.png'),
            ('Java apps', '*.jar'),
            ('Sounds', '*.mid *.midi *.wav *.amr *.mp3'),
        )
    root = tkinter.Tk()
    try:
        root.withdraw()
        root.attributes('-topmost', True)
        return filedialog.askopenfilename(parent=root, title='Send file to phone',
            filetypes=(*filetypes, ('All files', '*.*'))) or None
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
