"""Host-only launch, community links and per-device operating instructions."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid
from types import MappingProxyType

from . import APP_NAME
from .device_definition import definition_directory
from .errors import MissingSaveStateError


REBOOT_PHONE_LABEL = 'Reboot phone'
PHONE_OFF_REBOOT_STATUS = f'Phone is off — choose {REBOOT_PHONE_LABEL}'
MEDIA_PLAYER_LABEL = 'Media Player'
ABOUT_LABEL = f'About {APP_NAME}…'


PHONE_FILE_TYPES = (
    ('Phone files', '*.jpg *.jpeg *.gif *.bmp *.png *.jar *.mid *.midi *.wav *.amr *.mp3'),
    ('Images', '*.jpg *.jpeg *.gif *.bmp *.png'),
    ('Java apps', '*.jar'),
    ('Sounds', '*.mid *.midi *.wav *.amr *.mp3'),
)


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


def choose_firmware(*, initial=None):
    """Use the platform file chooser; no firmware path is inferred or overwritten."""
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    try:
        root.withdraw()
        root.attributes('-topmost', True)
        directory = initial if initial is not None and Path(initial).is_dir() else None
        return filedialog.askopenfilename(parent=root, title='Open phone firmware',
            initialdir=directory, filetypes=(('Phone firmware', '*.bif *.dat *.bin *.rom *.img *.7z'),
                                             ('All files', '*.*'))) or None
    finally:
        root.destroy()


def choose_firmware_directory(initial):
    import tkinter
    from tkinter import filedialog

    root = tkinter.Tk()
    try:
        root.withdraw()
        root.attributes('-topmost', True)
        directory = initial if initial.is_dir() else initial.parent
        return filedialog.askdirectory(parent=root, title='Firmware folder', initialdir=directory,
                                        mustexist=True) or None
    finally:
        root.destroy()


def choose_player_file(extensions, *, wav_name=None, original_name=None):
    import tkinter
    from tkinter import filedialog

    root = tkinter.Tk()
    try:
        root.withdraw()
        root.attributes('-topmost', True)
        if wav_name is not None:
            return filedialog.asksaveasfilename(parent=root, title='Save as WAV',
                initialfile=wav_name, defaultextension='.wav',
                filetypes=(('WAV audio', '*.wav'),)) or None
        if original_name is not None:
            name = Path(original_name).name
            suffix = Path(name).suffix
            filetypes = (('All files', '*.*'),)
            if suffix:
                filetypes = (('Original sound', '*' + suffix), *filetypes)
            return filedialog.asksaveasfilename(parent=root, title='Save original sound',
                initialfile=name, defaultextension=suffix, filetypes=filetypes) or None
        patterns = ' '.join('*' + extension for extension in extensions)
        return filedialog.askopenfilename(parent=root, title='Open sound file',
            filetypes=(('Phone sounds', patterns), ('All files', '*.*'))) or None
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
    root = tkinter.Tk()
    try:
        root.withdraw()
        root.attributes('-topmost', True)
        return filedialog.askopenfilename(parent=root, title='Send file to phone',
            filetypes=(*(filetypes or PHONE_FILE_TYPES), ('All files', '*.*'))) or None
    finally:
        root.destroy()


def _launcher_command(*arguments):
    if getattr(sys, 'frozen', False):
        return [sys.executable, *map(str, arguments)]
    return [sys.executable, str(Path(__file__).resolve().parents[2] / 'run.py'), *map(str, arguments)]


def firmware_command(path, *, arguments=()):
    image = Path(path).resolve()
    if not image.is_file():
        from ot208.variant import is_unlocked
        if not image.is_dir() or not is_unlocked(image):
            raise ValueError('Choose an existing firmware image or verified OT-208 scatter folder')
    return _launcher_command(image, *arguments)


def launch_firmware(path, *, library_directory=None, arguments=()):
    """Called after the old runtime has saved its storage and released resources."""
    env = None
    if library_directory is not None:
        env = dict(os.environ, OGYGIA_FIRMWARE_DIRECTORY=str(library_directory))
    return subprocess.Popen(firmware_command(path, arguments=arguments), env=env)


def launch_dashboard():
    return subprocess.Popen(_launcher_command('--dashboard'))


def _player_handoff(token):
    if len(token) != 32 or any(c not in '0123456789abcdef' for c in token):
        raise ValueError('Invalid Player handoff token')
    return Path(tempfile.gettempdir()) / f'ogygia-player-{token}.nor'


def receive_player_volume(token):
    """Consume one owned snapshot, bounded to the OT-756 NOR volume."""
    from ot756.sound_inspection import SECTOR_SIZE, SECTORS

    path = _player_handoff(token)
    size = SECTORS * SECTOR_SIZE
    try:
        with path.open('rb') as stream:
            data = stream.read(size + 1)
        if len(data) != size:
            raise ValueError('Invalid Player snapshot extent')
        return data
    finally:
        path.unlink(missing_ok=True)


def launch_player(device_id=None, firmware=None, *, volume=None, library_directory=None, palette=None):
    args = ['--player']
    if device_id is not None:
        args.append(device_id)
    elif firmware is not None or volume is not None:
        raise ValueError('Choose the device for the supplied Player source')
    if firmware is not None:
        args.append(str(Path(firmware).resolve(strict=True)))
    if library_directory is not None:
        args.extend(('--firmware-directory', str(library_directory)))
    if palette is not None:
        args.extend(('--screen-palette', palette))
    if volume is None:
        return subprocess.Popen(_launcher_command(*args))
    token = uuid.uuid4().hex
    path = _player_handoff(token)
    with path.open('xb') as stream:
        try:
            stream.write(volume)
        except BaseException:
            stream.close()
            path.unlink(missing_ok=True)
            raise
    try:
        return subprocess.Popen(_launcher_command(*args, '--volume-handoff', token))
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def launch_after_phone(open_firmware_path, dashboard_requested):
    if dashboard_requested:
        launch_dashboard()
    elif open_firmware_path:
        launch_firmware(open_firmware_path)
