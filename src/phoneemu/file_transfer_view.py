"""Host presentation of explicit transfer facts; no device or transfer control."""
from dataclasses import dataclass

from .menu_bar import DESTRUCTIVE_BUTTON_FILL


STAGES = ('queue', 'waiting', 'sending', 'cleanup', 'verifying', 'finalizing',
          'installing', 'done', 'cancelled', 'error')
TERMINAL = ('done', 'cancelled', 'error')
ALIASES = {'processing': 'cleanup', 'verification': 'verifying', 'install': 'installing',
           'complete': 'done', 'failed': 'error', 'rejected': 'error',
           'send': 'sending', 'verify': 'verifying', 'storage': 'cleanup'}


def _text(value, default=''):
    return ' '.join(value.split())[:1600] if isinstance(value, str) else default


def _count(value):
    return max(0, value) if type(value) is int else 0


@dataclass(frozen=True)
class TransferView:
    filename: str
    size: int
    stage: str
    accepted: int
    verified: int
    storage_commits: int | None
    storage_percent: int | None
    storage_phase: str
    queue_check: bool
    queue_length: int | None
    finalize_step: bool
    durable: bool
    java: bool
    java_install_requested: bool
    installation_accepted: bool
    installed: bool
    active: bool
    can_cancel: bool
    cancelling: bool
    detail: str
    error: str
    rejected: bool
    verification_complete: bool
    completed: tuple
    identity: object

    @classmethod
    def from_progress(cls, progress):
        filename = _text(progress.get('filename'), 'Selected file').replace('\\', '/').rsplit('/', 1)[-1] or 'Selected file'
        raw_stage = progress.get('stage', 'waiting')
        stage = ALIASES.get(raw_stage, raw_stage)
        if stage not in STAGES:
            stage = 'waiting'
        size = _count(progress.get('size', progress.get('total_bytes', 0)))
        commits = progress.get('storage_commits')
        percent = progress.get('storage_percent')
        queue = progress.get('queue_length')
        done = progress.get('completed', ())
        completed = tuple(ALIASES.get(item, item) for item in done if isinstance(item, str)) if isinstance(done, (list, tuple)) else ()
        active = progress.get('active', stage not in TERMINAL) is True
        cancelling = active and progress.get('cancelling') is True
        return cls(filename, size, stage,
            _count(progress.get('accepted', progress.get('accepted_bytes', 0))),
            _count(progress.get('verified', progress.get('verified_bytes', 0))),
            _count(commits) if type(commits) is int else None,
            min(99, _count(percent)) if type(percent) is int else None,
            _text(progress.get('storage_phase')),
            progress.get('queue_check') is True,
            _count(queue) if type(queue) is int else None,
            progress.get('finalize_step') is True,
            progress.get('durable') is True,
            progress.get('java') is True or filename.lower().endswith('.jar'),
            progress.get('java_install_requested') is True, progress.get('installation_accepted') is True,
            progress.get('installed') is True,
            active, active and not cancelling and progress.get('can_cancel') is True, cancelling,
            _text(progress.get('detail')), _text(progress.get('error')),
            progress.get('rejected') is True or raw_stage == 'rejected',
            progress.get('verification_complete') is True, completed,
            progress.get('transfer_id', (filename, size)))

    @property
    def title(self):
        if self.cancelling:
            return 'Cancelling transfer'
        if self.stage == 'cancelled':
            return 'Transfer cancelled'
        if self.stage == 'error':
            return 'Phone rejected this file' if self.rejected else 'Transfer could not finish'
        if self.installed:
            return 'Installed on the phone'
        if self.installation_accepted:
            return 'Finishing installation'
        if self.java_install_requested:
            return 'Waiting for installation on the phone'
        if self.stage == 'done':
            return 'Saved and verified' if self.durable else 'File sent to the phone'
        if self.stage == 'waiting' and self.storage_commits is not None:
            return 'Waiting for phone storage'
        return {'queue': 'Waiting for an empty storage queue',
                'waiting': 'Preparing the transfer', 'sending': 'Sending to the phone',
                'cleanup': 'Processing phone storage', 'verifying': 'Verifying the file',
                'finalizing': 'Finalizing storage',
                'installing': 'Requesting installation'}[self.stage]

    @property
    def description(self):
        if self.error:
            return self.error
        if self.detail:
            return self.detail
        if self.installation_accepted and not self.installed:
            return 'The phone accepted the app. Finishing verification and storage cleanup before reporting completion.'
        if self.java_install_requested and not self.installed:
            return 'The phone received the installation request. Finish installation on the phone, then open JBlend.'
        return {'queue': 'Sending starts when the storage queue reaches zero.',
                'waiting': 'Waiting for the phone to be ready.',
                'sending': 'Accepted bytes are still being processed by the phone. They are not yet confirmed as saved.',
                'cleanup': 'The phone is committing files and cleaning up its storage. This can take some time.',
                'verifying': 'Reading the file back through the phone and checking its contents.',
                'finalizing': 'Waiting for the phone to commit the verified file.',
                'installing': 'The phone must accept the original installation request.',
                'done': 'The phone saved the file and its contents were verified.' if self.durable else 'Waiting for storage confirmation.',
                'cancelled': 'Sending stopped.',
                'error': 'The phone could not accept this transfer.'}[self.stage]

    @property
    def steps(self):
        completed = set(self.completed)
        if self.size and self.accepted >= self.size:
            completed.add('sending')
        if self.java_install_requested:
            completed.update(('sending', 'cleanup', 'verifying'))
        if self.durable:
            completed.update(('sending', 'cleanup', 'verifying'))
        if self.durable or self.java_install_requested:
            completed.add('finalizing')
        if self.verification_complete:
            completed.add('verifying')
        if self.installed:
            completed.add('installing')
        if self.active and self.stage in ('cleanup', 'verifying'):
            completed.discard(self.stage)
        rows = [('sending', 'Send'), ('cleanup', 'Storage'), ('verifying', 'Verify')]
        if self.queue_check:
            rows.insert(0, ('queue', 'Queue'))
        if self.finalize_step:
            rows.append(('finalizing', 'Commit'))
        if self.java:
            rows.append(('installing', 'Install'))
        active_step = ('sending' if self.queue_check and 'queue' in completed and self.stage == 'waiting'
                       else self.stage)
        failed = False
        result = []
        for name, label in rows:
            state = 'done' if name in completed else 'active' if name == active_step else 'pending'
            if name == 'installing' and self.java_install_requested and not self.installed and self.stage != 'error':
                state = 'active'
            if self.stage == 'error' and state != 'done' and not failed:
                state, failed = 'error', True
            result.append((name, label, state))
        return tuple(result)

    @property
    def fraction(self):
        if self.stage == 'cleanup' and self.storage_percent is not None:
            return self.storage_percent / 100
        if not self.size or self.stage not in ('sending', 'verifying'):
            return None
        return min(1.0, (self.accepted if self.stage == 'sending' else self.verified) / self.size)

    @property
    def compact_status(self):
        if self.cancelling:
            return 'Cancelling'
        if self.stage == 'cancelled':
            return 'Cancelled'
        if self.stage == 'error':
            return 'Transfer issue'
        if self.stage == 'queue':
            return self.queue_status
        if self.storage_status is not None:
            return self.storage_status
        if self.installed:
            return 'Installed'
        if self.installation_accepted:
            return 'Finishing install'
        if self.java_install_requested:
            return 'Install pending'
        if self.stage == 'done':
            return 'Saved' if self.durable else 'Sent to phone'
        if self.fraction is not None:
            return ('Sending' if self.stage == 'sending' else 'Verifying') + f' {self.fraction:.0%}'
        return {'waiting': 'Waiting for phone', 'cleanup': 'Storage cleanup',
                'finalizing': 'Finalizing storage',
                'installing': 'Requesting install'}.get(self.stage, 'Transfer progress')

    @property
    def storage_status(self):
        if self.stage not in ('waiting', 'cleanup'):
            return None
        parts = []
        if self.stage == 'cleanup' and self.storage_percent is not None:
            parts.append(f'{self.storage_phase} · ~{self.storage_percent}%')
        if self.storage_commits is not None:
            count = f'{self.storage_commits:,}+' if self.storage_commits else '0'
            parts.append(f'{count} storage commits')
        return ' · '.join(parts) or None

    @property
    def queue_status(self):
        if self.queue_length is not None:
            return f'Queue {self.queue_length:,}'
        return 'Queue unavailable' if self.queue_check else ''


class FileTransferPanel:
    def __init__(self):
        self.progress = None
        self.visible = False
        self.focused = False
        self.cancel_focused = False
        self.rect = self.dismiss_rect = self.cancel_rect = self.reopen_rect = None

    def update(self, progress):
        if progress is None:
            changed = self.progress is not None
            self.progress = None
            self.dismiss()
            return changed
        current = TransferView.from_progress(progress)
        previous = self.progress
        changed = current != previous
        if previous is None or current.identity != previous.identity or (
                current.stage in TERMINAL and current != previous) or (
                previous.stage in TERMINAL and current.stage in ('waiting', 'sending')) or (
                current.installed and not previous.installed):
            self.visible, self.focused = True, True
            self.cancel_focused = False
        if not current.can_cancel:
            self.cancel_focused = False
        self.progress = current
        return changed

    def dismiss(self):
        self.visible = self.focused = self.cancel_focused = False

    def layout(self, window):
        pg, screen = window.pg, window.screen
        width = min(476, screen.get_width()-32)
        height = min(420, screen.get_height()-66)
        self.rect = pg.Rect((screen.get_width()-width)//2, 48, width, height)
        self.dismiss_rect = pg.Rect(self.rect.right-112, self.rect.bottom-47, 94, 30)
        self.cancel_rect = self.dismiss_rect.move(-104, 0)
        self.reopen_rect = pg.Rect(screen.get_width()-232, window.status_rect.top-2, 212, 36)
        if window.status_detail_rect is not None:
            self.reopen_rect.y = window.help_rect.top - 2
            self.reopen_rect.height = 24

    @staticmethod
    def _fit(font, text, width, color):
        if font.size(text)[0] > width:
            while text and font.size(text+'…')[0] > width:
                text = text[:-1]
            text += '…'
        return font.render(text, True, color)

    @staticmethod
    def _wrap(font, text, width, limit):
        lines, line = [], ''
        for word in text.split():
            if line and font.size(line+' '+word)[0] > width:
                lines.append(line)
                line = ''
            while font.size(word)[0] > width and len(word) > 1:
                cut = len(word)-1
                while cut > 1 and font.size(word[:cut])[0] > width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            line = (line+' '+word).strip()
        if line:
            lines.append(line)
        if len(lines) > limit:
            lines = lines[:limit]
            while lines[-1] and font.size(lines[-1]+'…')[0] > width:
                lines[-1] = lines[-1][:-1]
            lines[-1] += '…'
        return lines

    def draw(self, window):
        if self.progress is None:
            return
        self.layout(window)
        pg, screen, view = window.pg, window.screen, self.progress
        success = (102, 211, 190)
        accent = (235, 128, 126) if view.stage == 'error' else success
        if not self.visible:
            pg.draw.rect(screen, (37, 65, 73), self.reopen_rect, border_radius=7)
            pg.draw.rect(screen, accent, self.reopen_rect, 1, border_radius=7)
            text = window._fit_text(view.compact_status+' · View', self.reopen_rect.width-20, (225, 245, 241))
            screen.blit(text, text.get_rect(center=self.reopen_rect.center))
            return
        rect = self.rect
        pg.draw.rect(screen, (10, 15, 22), rect.move(4, 6), border_radius=14)
        pg.draw.rect(screen, (33, 44, 58), rect, border_radius=14)
        pg.draw.rect(screen, (65, 84, 101), rect, 1, border_radius=14)
        pg.draw.rect(screen, accent, (rect.left+20, rect.top+20, 4, 49), border_radius=2)
        x, width = rect.left+36, rect.width-56
        screen.blit(window.small.render('FILE TRANSFER', True, (161, 182, 199)), (x, rect.top+17))
        name = self._fit(window.font, view.filename, width, (243, 247, 251))
        screen.blit(name, (x, rect.top+42))
        kind = 'JAVA APP' if view.java else 'FILE'
        size = f'{view.size:,} bytes' if view.size else 'Size pending'
        screen.blit(window.small.render(kind+'  ·  '+size, True, (165, 186, 201)), (x, rect.top+69))
        y = rect.top+108
        screen.blit(window._fit_text(view.title, rect.width-40, accent), (rect.left+20, y))
        bar = pg.Rect(rect.left+20, y+30, rect.width-40, 8)
        pg.draw.rect(screen, (18, 28, 39), bar, border_radius=4)
        fraction = view.fraction
        if fraction is not None:
            if fraction > 0:
                pg.draw.rect(screen, accent, (bar.left, bar.top, max(4, int(bar.width*fraction)), bar.height), border_radius=4)
            if view.stage == 'cleanup':
                label = view.storage_status
            else:
                label = ('Accepted by phone' if view.stage == 'sending' else 'Read back for verification') + f'  {fraction:.0%}'
        else:
            steps = view.steps
            gap = 5
            segment = (bar.width-gap*(len(steps)-1))/len(steps)
            for index, (_, _, status) in enumerate(steps):
                color = success if status == 'done' else accent if status in ('active', 'error') else (64, 80, 98)
                slot = pg.Rect(int(bar.left+index*(segment+gap)), bar.top, int(segment), bar.height)
                pg.draw.rect(screen, color, slot, 1 if status in ('active', 'error') else 0, border_radius=4)
            if view.stage == 'error':
                label = 'Rejected by the phone' if view.rejected else 'Transfer stopped'
            elif view.stage == 'cancelled':
                label = 'Sending stopped'
            elif view.stage == 'queue':
                label = 'Waiting for queue 0'
            elif view.stage == 'finalizing':
                label = 'Waiting for final storage commits'
            elif view.storage_status is not None:
                label = view.storage_status
            elif view.installed:
                label = 'Installed on the phone'
            elif view.installation_accepted:
                label = 'Finishing installation storage'
            elif view.java_install_requested:
                label = 'File saved · Installation requested'
            elif view.stage == 'done':
                label = 'Saved and verified' if view.durable else 'Transfer ended'
            else:
                label = 'Storage confirmed' if view.durable else 'Waiting for the phone' if view.stage == 'waiting' else 'Phone is processing the file'
        if view.queue_status and view.stage not in ('done', 'installing'):
            label += ' · ' + view.queue_status
        screen.blit(window._fit_text(label, bar.width, (168, 188, 204)), (bar.left, bar.bottom+7))
        y = bar.bottom+42
        step_width = (rect.width-40)/len(view.steps)
        for index, (_, label, status) in enumerate(view.steps):
            cx = int(rect.left+32+index*step_width)
            color = success if status == 'done' else accent if status in ('active', 'error') else (99, 118, 135)
            pg.draw.circle(screen, color, (cx, y+8), 8, 0 if status == 'done' else 2)
            if status == 'done':
                pg.draw.lines(screen, (20, 42, 45), False, ((cx-4, y+8), (cx-1, y+11), (cx+4, y+5)), 2)
            screen.blit(window.small.render(label, True, color), (cx+13, y-1))
        y += 36
        for left, label, value in ((rect.left+20, 'Accepted', view.accepted),
                                   (rect.centerx+8, 'Verified', view.verified)):
            screen.blit(window.small.render(label, True, (153, 175, 192)), (left, y))
            count = f'{value:,} / {view.size:,}' if view.size else f'{value:,} bytes'
            screen.blit(window.small.render(count, True, (233, 241, 248)), (left, y+22))
        y += 56
        for line in self._wrap(window.small, view.description, rect.width-40, 3):
            screen.blit(window.small.render(line, True, (237, 179, 174) if view.stage == 'error' else (194, 210, 223)),
                        (rect.left+20, y))
            y += 20
        label = 'Hide' if view.active or view.stage == 'installing' else 'Dismiss'
        self._draw_button(window, self.dismiss_rect, label, self.focused and not self.cancel_focused)
        if view.active:
            cancel_fill = DESTRUCTIVE_BUTTON_FILL if view.can_cancel else (86, 53, 59)
            self._draw_button(window, self.cancel_rect, 'Cancel', self.focused and self.cancel_focused,
                              enabled=view.can_cancel, fill=cancel_fill)

    @staticmethod
    def _draw_button(window, rect, label, focused, *, enabled=True, fill=(57, 79, 94)):
        pg, screen = window.pg, window.screen
        pg.draw.rect(screen, fill, rect, border_radius=6)
        if focused:
            pg.draw.rect(screen, (150, 199, 204), rect, 1, border_radius=6)
        text = window.small.render(label, True, (241, 248, 250) if enabled else (151, 168, 181))
        screen.blit(text, text.get_rect(center=rect.center))
