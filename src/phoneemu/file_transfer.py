"""Shared host lifecycle for a device-owned native file transfer."""
from pathlib import Path

from .errors import Trap
from .host_actions import show_action_error


CANCELLED_BEFORE_OPEN = 'Transfer cancelled before opening a file on the phone.'
CANCELLED_AFTER_OPEN = 'Transfer cancelled. An incomplete file may remain on the phone.'


def read_phone_file(source, maximum, *, name_validated=False):
    """Read bounded input once and preserve its bytes for native verification."""
    if not name_validated:
        stem = source.stem
        if (not 1 <= len(stem) <= 36 or not stem.isascii()
                or any(not (c.isalnum() or c in ' _-') for c in stem)):
            raise ValueError('Use a filename of 1–36 English letters, digits, spaces, _ or -')
    with source.open('rb') as stream:
        payload = stream.read(maximum + 1)
    if not 0 < len(payload) <= maximum:
        if name_validated:
            raise ValueError(f'Choose a nonempty file of at most {maximum:,} bytes')
        raise ValueError('Choose a nonempty file smaller than 1 MiB')
    return payload


def check_source(source, *protected_paths):
    for path in protected_paths:
        if path is not None:
            path = Path(path)
            if source.resolve() == path.resolve() or (
                    source.exists() and path.exists() and source.samefile(path)):
                raise ValueError('Choose a file separate from firmware and phone storage')


class FileTransferSession:
    """Route the shared window action, progress and receipts to one backend."""

    def __init__(self, ui, factory, success_notice):
        self.ui, self.factory, self.success_notice = ui, factory, success_notice
        self.receipts = []
        self.backend = self.last_receipt = self.display_error = None
        self.error_sequence = 0

    @property
    def busy(self):
        return self.backend is not None and self.backend.busy

    def present(self):
        progress = self.display_error
        if progress is None and self.backend is not None:
            progress = self.backend.progress
        self.ui.set_file_transfer(progress)

    def request(self, machine, *, stopped=False):
        path = self.ui.take_file_path()
        try:
            if stopped:
                raise ValueError('Reboot the phone or load a state before sending a file while emulation is stopped.')
            if path is None:
                raise ValueError('Choose a file to send to the phone')
            if self.backend is None:
                self.backend = self.factory(machine)
            self.backend.request(path)
        except (Trap, ValueError, OSError) as error:
            show_action_error(self.ui, str(error), error)
            self._reject(path, str(error))
            return str(error)
        self.display_error = self.last_receipt = None
        self.present()
        self.ui.set_notice('File transfer requested…', timeout=None)

    def _reject(self, path, reason):
        if self.busy:
            return
        self.error_sequence += 1
        try:
            source = Path(path)
            name = source.name
            try:
                size = source.stat().st_size
            except OSError:
                size = 0
        except (TypeError, ValueError):
            name, size = 'Selected file', 0
        self.display_error = dict(transfer_id=('request-error', self.error_sequence),
            filename=name, size=size, stage='error', accepted=0, verified=0, durable=False,
            java=name.lower().endswith('.jar'), java_install_requested=False, installed=False,
            active=False, error=reason, rejected=False, completed=[])
        self.present()

    def stop(self, reason):
        if self.busy:
            self.display_error = dict(self.backend.progress or {})
            self.display_error.update(stage='error', active=False, rejected=False,
                can_cancel=False, cancelling=False,
                error='Transfer stopped. Reboot the phone or load a state before trying again. ' + reason)
            self.present()

    def cancel(self):
        if self.backend is not None and self.display_error is None:
            self.backend.cancel()
            self._publish_progress()

    def after_run(self, result):
        if self.backend is None:
            return result
        result = self.backend.after_run(result)
        self._publish_progress()
        return result

    def _publish_progress(self):
        self.present()
        receipt = self.backend.last_result
        if receipt is not None and receipt is not self.last_receipt:
            self.last_receipt = receipt
            self.receipts.append(receipt)
            if receipt['status'] == 'PASS':
                notice = self.success_notice(receipt)
            elif receipt['status'] == 'CANCELLED':
                notice = receipt['detail']
            else:
                notice = receipt['error']
                if receipt.get('rejected'):
                    notice = 'Phone rejection: ' + notice
            self.ui.set_notice(notice, timeout=None)

    def close(self):
        if self.backend is not None:
            self.backend.close()
            self.backend = None
        self.last_receipt = self.display_error = None

    def reset(self):
        if self.backend is not None or self.display_error is not None:
            self.close()
            self.present()
