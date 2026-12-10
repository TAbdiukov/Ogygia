"""Default runtime output folders, independent of a device's implementation."""
import os
from pathlib import Path
import re

from . import APP_SLUG


def user_data_root():
    """Find the Ogygia data directory for user-local captures."""
    return Path(os.environ.get('LOCALAPPDATA') or Path.home()) / APP_SLUG


def device_artifact_root(machine_id):
    """Keep each supported or future device's captures in its own folder."""
    if not isinstance(machine_id, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', machine_id):
        raise ValueError('Artifact machine ID must contain lowercase letters, digits and hyphens')
    return Path('artifacts') / 'devices' / machine_id
