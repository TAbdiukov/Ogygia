"""Exact DMA_GLBSTA reset-idle state while every DMA start stays unsupported.

This is not a DMA engine. Existing passive bandwidth limiters have their own
owner. The observed quiet channel5 stop/ack pair is configuration only; no
transfer, channel status or completion is supplied.
"""
from collections import deque

from phoneemu.errors import Trap
from .startup_config import DMA_LIMITERS


BASE, END, GLOBAL_STATUS = 0x80030000, 0x80031000, 0x80030000
QUIET_CHANNEL = 5
QUIET_STOP, QUIET_ACK = BASE + 0x518, BASE + 0x520


class DMAIdleStatus:
    def __init__(self):
        self.reads = self.rejected = 0
        self.recent = deque(maxlen=32)
        self.initialize_quiet_channel_controls()

    def initialize_quiet_channel_controls(self):
        """Add empty metadata to a held old idle-only owner without replay.

        The old contract rejected every channel start/write. Its reset-idle
        invariant therefore needs no inferred transfer or command history.
        Existing read/rejection counters and recent records are untouched.
        """
        if hasattr(self, 'quiet_stop_writes'):
            return
        self.accepted_dma_starts = getattr(self, 'accepted_dma_starts', 0)
        self.known_quiet = getattr(self, 'known_quiet', True)
        self.quiet_stop_writes = self.quiet_ack_writes = 0
        self.quiet_stop_pending = False

    def _require_quiet(self, *, address, width):
        if (type(self.accepted_dma_starts) is not int or self.accepted_dma_starts != 0
                or type(self.known_quiet) is not bool or not self.known_quiet):
            self._reject('reset-idle status/quiet controls require no accepted DMA starts and known quiet state',
                         address=address, width=width)

    @staticmethod
    def owns(address):
        return type(address) is int and BASE <= address < END

    def record_external_transfer_start(self,expected_previous=0,*,native_request_sha256=None,native_configuration_writes=None):
        """Retire reset-idle authority when the separate SIM engine really starts."""
        if (type(expected_previous) is not int or not 0 <= expected_previous < 512
                or type(self.accepted_dma_starts) is not int or self.accepted_dma_starts != expected_previous
                or self.known_quiet is not (expected_previous == 0)):
            self._reject('a fresh SIM transfer must follow the exact retained start history',
                         address=QUIET_STOP,width=4)
        if self.quiet_stop_pending:
            self._reject('a real transfer cannot replace an unfinished quiet stop/ack',
                         address=QUIET_STOP, width=4)
        if expected_previous>=2 and (type(native_request_sha256) is not str or len(native_request_sha256)!=64
                or any(c not in '0123456789abcdef' for c in native_request_sha256)
                or type(native_configuration_writes) is not int or native_configuration_writes!=3*(expected_previous+1)):
            self._reject('later transfer lacks its actual fresh INS hash and complete native three-store prefix',
                         address=QUIET_STOP,width=4)
        self.accepted_dma_starts += 1
        self.known_quiet = False
        row=dict(operation='external_sim_channel5_start',address=QUIET_STOP,width=4,value=0x8000)
        if expected_previous>=2:
            row.update(command_serial=expected_previous+1,native_request_sha256=native_request_sha256,
                       native_configuration_writes=native_configuration_writes)
        self.recent.append(row)

    def _reject(self, detail, *, address, width):
        self.rejected += 1
        self.recent.append(dict(operation='rejected', address=address, width=width, detail=detail))
        raise Trap('Unsupported OT208 DMA: ' + detail)

    def read_override(self, address, width):
        if not self.owns(address) or address in DMA_LIMITERS:
            return None  # The existing exact passive limiter owner checks its own width/value.
        if address != GLOBAL_STATUS:
            self._reject('only the exact global reset-idle status is established; other DMA status/configuration is unknown',
                         address=address, width=width)
        if type(width) is not int or width != 4:
            self._reject('DMA_GLBSTA requires the native exact word access', address=address, width=width)
        DMAIdleStatus.initialize_quiet_channel_controls(self)
        DMAIdleStatus._require_quiet(self, address=address, width=width)
        self.reads += 1
        self.recent.append(dict(operation='global_idle_read', address=address, width=width, value=0))
        return 0  # Documented RUN/IT reset fields; no DMA start can be accepted here.

    def write_override(self, address, width, value):
        if not self.owns(address) or address in DMA_LIMITERS:
            return False
        if address == GLOBAL_STATUS:
            self._reject('DMA_GLBSTA is read-only', address=address, width=width)
        if address in (QUIET_STOP, QUIET_ACK):
            DMAIdleStatus.initialize_quiet_channel_controls(self)
            DMAIdleStatus._require_quiet(self, address=address, width=width)
            expected = 0 if address == QUIET_STOP else 0x8000
            if type(width) is not int or width != 4 or type(value) is not int or value != expected:
                self._reject('quiet channel5 stop/ack requires exact word values START0 or ACK8000; '
                             'all DMA transfer starts require an implemented transfer contract',
                             address=address, width=width)
            if address == QUIET_STOP:
                if self.quiet_stop_pending:
                    self._reject('quiet channel5 stop repeats before its observed acknowledgement',
                                 address=address, width=width)
                self.quiet_stop_writes += 1
                self.quiet_stop_pending = True
                operation = 'quiet_channel5_stop'
            else:
                if not self.quiet_stop_pending:
                    self._reject('quiet channel5 acknowledgement requires its actual preceding stop',
                                 address=address, width=width)
                self.quiet_ack_writes += 1
                self.quiet_stop_pending = False
                operation = 'quiet_channel5_ack'
            self.recent.append(dict(operation=operation, address=address, width=width, value=value))
            return True
        self._reject('DMA starts and further channel/configuration writes require an implemented transfer contract',
                     address=address, width=width)

    def snapshot(self):
        DMAIdleStatus.initialize_quiet_channel_controls(self)
        return dict(policy='documented exact DMA global reset-idle status; all transfer starts unsupported',
            global_status_address=GLOBAL_STATUS, global_status_access_width=4,
            global_status=0 if self.known_quiet is True and type(self.accepted_dma_starts) is int
                and self.accepted_dma_starts == 0 else None,
            documented_reset_fields='all defined RUNn and ITn bits0; no accepted DMA starts',
            reserved_read_bits='EMULATOR POLICY: zero; no physical reserved-bit observation',
            global_status_reads=self.reads, rejected_accesses=self.rejected,
            passive_limiter_owner='StartupConfiguration; exact existing six addresses delegate',
            passive_limiter_addresses=sorted(DMA_LIMITERS), accepted_dma_starts=self.accepted_dma_starts,
            known_quiet=self.known_quiet, quiet_control_channel=QUIET_CHANNEL,
            quiet_stop_address=QUIET_STOP, quiet_ack_address=QUIET_ACK,
            quiet_stop_writes=self.quiet_stop_writes, quiet_ack_writes=self.quiet_ack_writes,
            quiet_stop_pending=self.quiet_stop_pending,
            transfers_channel_status_completions_and_interrupts='not implemented',
            recent=[dict(item) for item in self.recent])
