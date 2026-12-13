"""Hand host-only launcher modes to their independent windows."""

from . import APP_NAME


def start_host_window(argv, *, only_device=None):
    try:
        if not argv or argv == ['--dashboard']:
            from .dashboard import main

            return main(only_device=only_device)
        if argv[0] == '--player':
            from .player import main

            return main(argv[1:], only_device=only_device)
    except (ValueError, OSError, RuntimeError) as error:
        print(f'[{APP_NAME}] {error}', flush=True)
        return 1
    return None
