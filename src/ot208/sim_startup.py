"""Exact SIM startup configuration/request capture; no SIM or timeout engine."""
from phoneemu.errors import Trap
from .provisioning import UNLOCKED_SHA256


BASE, PAGE_SIZE = 0x80140000, 0x1000
IRQ_ENABLE, IRQ_ENABLE_MASK = BASE + 0x10, 0x07FF
BAUD_RATE, NATIVE_BAUD_RATE = BASE + 8, 0x05D1
CONFIGURATION, CONFIGURATION_MASK = BASE + 4, 0x07FF
WAITING_TIME, NATIVE_WAITING_TIME = BASE + 0x48, 0x09D4
FIFO_COUNT = BASE + 0x34
RETRY_LIMITS, RETRY_LIMIT_MASK, RETRY_LIMIT_RESET = BASE + 0x20, 0x0707, 0x0303
FIFO_TIDE, FIFO_TIDE_MASK = BASE + 0x24, 0x0F0F
INITIAL_IRQ_MASK = 0x0122


class SIMPassiveStartup:
    """The documented interrupt-enable fields reset0 and can be disabled.

    Nonzero interrupt/protocol enables and status remain unsupported. Optional
    exact native configuration and one timeout-enable request can be retained
    after guarded writes; the timeout engine itself remains unimplemented.
    IRQ-enable latch reads use an explicit reserved-zero representation, never
    a status, pending-bit clear, presence indication or card reply.
    """
    def __init__(self, *, retain_baud_rate=False, retain_configuration=False, retain_wait_time=False,
                 capture_timeout_request=False, status_discard_snapshot=None, retain_fifo_flush=False,
                 retain_retry_limits=False, capture_handshake_configuration=False,
                 retain_tide_configuration=False, capture_initial_interrupt_mask=False,
                 status_strobe_snapshot=None):
        self.disable_writes = self.enable_reads = 0
        self.last_write_pc = None
        self.configure_baud_rate(enabled=retain_baud_rate)
        self.configure_configuration(enabled=retain_configuration)
        self.configure_wait_time(enabled=retain_wait_time)
        self.configure_timeout_request(enabled=capture_timeout_request, status_discard_snapshot=status_discard_snapshot)
        self.configure_fifo_flush(enabled=retain_fifo_flush)
        self.configure_retry_limits(enabled=retain_retry_limits)
        self.configure_handshake_configuration(enabled=capture_handshake_configuration)
        self.configure_tide_configuration(enabled=retain_tide_configuration)
        self.configure_initial_interrupt_mask(enabled=capture_initial_interrupt_mask,
                                              status_strobe_snapshot=status_strobe_snapshot)

    def configure_post_cleanup_retry(self, firmware_data, *, memory_read, registers,
                                     shutdown_snapshot, enabled=False):
        """Select one evidence-bound foreign parameter sequence, never outputs."""
        from .sim_retry_configuration import SIMRetryConfiguration
        if getattr(self, '_post_cleanup_retry', None) is not None:
            raise ValueError('SIM post-cleanup retry configuration is already selected')
        self._post_cleanup_retry = SIMRetryConfiguration(firmware_data, owner=self,
            memory_read=memory_read, registers=registers, shutdown_snapshot=shutdown_snapshot, enabled=enabled)

    def retry_configuration_snapshot(self):
        guard = getattr(self, '_post_cleanup_retry', None)
        return guard.snapshot() if guard is not None else None

    def record_retry_status_read_strobe(self, *, pc=0x0817EE4C):
        guard = getattr(self, '_post_cleanup_retry', None)
        if guard is None:
            raise Trap('Unsupported OT208 retry status strobe: no passive reconfiguration owner')
        guard.record_status_read_strobe(pc=pc)

    def configure_repeated_retry_epochs(self, *, enabled=False):
        """Select finite passive accounting only; this does not select replies."""
        guard = getattr(self, '_post_cleanup_retry', None)
        if guard is None:
            raise Trap('Unsupported OT208 repeated SIM accounting: no passive reconfiguration owner')
        guard.configure_repeated_epochs(enabled=enabled)

    def record_external_retry_epoch_write(self, *, address, width, value, pc, epoch, guard_snapshot):
        guard = getattr(self, '_post_cleanup_retry', None)
        if guard is None:
            raise Trap('Unsupported OT208 retry write observation: no passive reconfiguration owner')
        guard.record_external_epoch_write(address=address, width=width, value=value, pc=pc,
            epoch=epoch, guard_snapshot=guard_snapshot)

    def finish_retry_epoch(self, *, epoch, guard_snapshot):
        guard = getattr(self, '_post_cleanup_retry', None)
        if guard is None:
            raise Trap('Unsupported OT208 retry cleanup observation: no passive reconfiguration owner')
        guard.finish_epoch(epoch=epoch, guard_snapshot=guard_snapshot)

    def configure_initial_interrupt_mask(self, *, enabled=False, status_strobe_snapshot=None):
        """Select the bounded preactivation mask; never invent a full status."""
        if (type(enabled) is not bool or enabled and not callable(status_strobe_snapshot)
                or status_strobe_snapshot is not None and not callable(status_strobe_snapshot)):
            raise ValueError('SIM initial interrupt-mask selection requires a boolean and enabled strobe-proof callback')
        if not hasattr(self, 'initial_interrupt_mask_requests'):
            self.initial_interrupt_mask_requests = self.status_clear_strobe_epoch = 0
            self.last_interrupt_mask_write_pc = self.last_status_strobe_pc = None
            self.accepted_controller_writes = self.accepted_rx_producer_inputs = 0
        if not hasattr(self, 'irq_enable_value'):
            self.irq_enable_value = 0  # Earlier owner accepted only documented IRQEN reset/zero.
        self.capture_initial_interrupt_mask = enabled
        self._status_strobe_snapshot = status_strobe_snapshot

    def _inactive_interrupt_context(self):
        """Bounded virtual producer history, not a physical absence claim."""
        expected = dict(timeout_enable_requests=1, timeout_disable_requests=1, handshake_configuration_requests=1,
            configuration_value=3, last_configuration_write_pc=0x0817EE3C, retry_limit_writes=2,
            retry_limit_value=0x101, fifo_flush_writes=2, fifo_count=0, last_fifo_flush_pc=0x0817EE3E,
            tide_writes=1, tide_value=1, last_tide_write_pc=0x081A9B94, disable_writes=1,
            last_write_pc=0x080F6EB4, baud_rate=NATIVE_BAUD_RATE, wait_time=NATIVE_WAITING_TIME)
        return self._producers_quiet() and all(type(getattr(self, name, None)) is int
            and getattr(self, name) == value for name, value in expected.items())

    def _controller_pristine(self):
        value = getattr(self, 'accepted_controller_writes', 0)
        return type(value) is int and value == 0

    def _producers_quiet(self):
        value = getattr(self, 'accepted_rx_producer_inputs', 0)
        return self._controller_pristine() and type(value) is int and value == 0

    def _capture_initial_interrupt_mask(self, value, pc):
        if (type(value) is not int or value != INITIAL_IRQ_MASK or pc != 0x0817EE4A
                or self.initial_interrupt_mask_requests != 0 or self.irq_enable_value != 0
                or not self._inactive_interrupt_context()):
            raise Trap('Unsupported OT208 initial SIM IRQ mask producer/configuration provenance')
        proof = self._status_strobe_snapshot()
        expected = dict(enabled=True, firmware_sha256=UNLOCKED_SHA256, issued=True, completed=True,
            sequence_pending=False, admitted_reads=1, completed_discards=1, read_clear_strobes=1,
            read_pc=0x0822C0A4, address=BASE + 0x14, physical_status_known_mask=0)
        if not isinstance(proof, dict) or any(type(proof.get(key)) is not type(target) or proof[key] != target
                                               for key, target in expected.items()):
            raise Trap('Unsupported OT208 initial SIM IRQ mask: genuine first status strobe is required')
        self.irq_enable_value = value
        self.initial_interrupt_mask_requests += 1
        self.last_interrupt_mask_write_pc = pc
        self.status_clear_strobe_epoch = 1
        self.last_status_strobe_pc = 0x0822C0A4
        return True

    def record_status_read_strobe(self, *, pc=0x0817EE4C):
        """Record only the exact second guarded read; unknown lanes stay unknown."""
        if (type(pc) is not int or pc != 0x0817EE4C or self.initial_interrupt_mask_requests != 1
                or self.irq_enable_value != INITIAL_IRQ_MASK or self.status_clear_strobe_epoch != 1
                or self.last_status_strobe_pc != 0x0822C0A4 or not self._inactive_interrupt_context()):
            raise Trap('Unsupported OT208 SIM status-strobe provenance')
        self.status_clear_strobe_epoch = 2
        self.last_status_strobe_pc = pc

    def record_external_control_write(self, *, pc, value):
        """Invalidate preactivation knowledge after another owner accepts CONT1.

        This observer does not admit a bus write. Its caller must first validate
        and accept the actual native store and its post-store gate. No control
        readback, card input, timeout completion or interrupt is supplied here.
        """
        expected = dict(initial_interrupt_mask_requests=1, irq_enable_value=INITIAL_IRQ_MASK,
            last_interrupt_mask_write_pc=0x0817EE4A, status_clear_strobe_epoch=2,
            last_status_strobe_pc=0x0817EE4C, accepted_controller_writes=0,
            accepted_rx_producer_inputs=0)
        if (type(pc) is not int or pc != 0x0817EE66 or type(value) is not int or value != 1
                or getattr(self, 'capture_initial_interrupt_mask', None) is not True
                or any(type(getattr(self, name, None)) is not int or getattr(self, name) != target
                       for name, target in expected.items())
                or not self._inactive_interrupt_context()):
            raise Trap('Unsupported OT208 external SIM control-write observation provenance')
        # All dependent knowledge is derived from this producer counter. Keep
        # earlier request/configuration history intact rather than resetting it.
        self.accepted_controller_writes += 1

    def record_external_deactivation_write(self, *, address, width, value, pc):
        """Observe a separately admitted first deactivation; supply no reply.

        This metadata-only handoff cannot admit a CONT/IRQEN write through the
        startup bus API. The separate owner must already validate its native
        writer and (for CONT) both observations plus the post-store gate.
        """
        common = dict(initial_interrupt_mask_requests=1, status_clear_strobe_epoch=2,
            last_status_strobe_pc=0x0817EE4C, accepted_rx_producer_inputs=0,
            timeout_enable_requests=1, timeout_disable_requests=1,
            handshake_configuration_requests=1, configuration_value=3,
            last_configuration_write_pc=0x0817EE3C, retry_limit_writes=2,
            retry_limit_value=0x101, fifo_flush_writes=2, fifo_count=0,
            last_fifo_flush_pc=0x0817EE3E, tide_writes=1, tide_value=1,
            last_tide_write_pc=0x081A9B94, disable_writes=1, last_write_pc=0x080F6EB4)
        writers = {0x0817EE98: (BASE, 1, 1, INITIAL_IRQ_MASK, 0x0817EE4A),
                   0x0817EEB2: (IRQ_ENABLE, 0x40, 2, INITIAL_IRQ_MASK, 0x0817EE4A),
                   0x0817EEBA: (BASE, 0, 2, 0x40, 0x0817EEB2),
                   0x0817EEFC: (FIFO_COUNT, 1, 3, 0x40, 0x0817EEB2)}
        if (any(type(item) is not int for item in (address, width, value, pc)) or width != 2
                or pc not in writers or any(type(getattr(self, name, None)) is not int
                    or getattr(self, name) != target for name, target in common.items())):
            raise Trap('Unsupported OT208 external SIM deactivation-write observation provenance')
        target, data, controllers, mask, mask_pc = writers[pc]
        if ((address, value) != (target, data)
                or type(self.accepted_controller_writes) is not int or self.accepted_controller_writes != controllers
                or type(self.irq_enable_value) is not int or self.irq_enable_value != mask
                or type(self.last_interrupt_mask_write_pc) is not int or self.last_interrupt_mask_write_pc != mask_pc):
            raise Trap('Unsupported OT208 external SIM deactivation-write order')
        if address == BASE:
            self.accepted_controller_writes += 1
        elif address == FIFO_COUNT:
            self.fifo_count = 0  # Actual documented flush; producer history still makes readback unknown.
            self.fifo_flush_writes += 1
            self.last_fifo_flush_pc = pc
        else:
            self.irq_enable_value, self.last_interrupt_mask_write_pc = value, pc

    def configure_tide_configuration(self, *, enabled=False):
        """Select only the documented reset and observed RX threshold RMW."""
        if type(enabled) is not bool:
            raise ValueError('SIM tide configuration enable must be boolean')
        if not hasattr(self, 'tide_value'):
            self.tide_value = self.tide_reads = self.tide_writes = 0
            self.last_tide_write_pc = self._tide_read_value = None
        self.retain_tide_configuration = enabled

    def configure_handshake_configuration(self, *, enabled=False):
        """Capture the observed handshake/timeout-disable control output only."""
        if type(enabled) is not bool:
            raise ValueError('SIM handshake configuration capture enable must be boolean')
        if not hasattr(self, 'handshake_configuration_requests'):
            self.handshake_configuration_requests = self.timeout_disable_requests = 0
            self.last_handshake_write_pc = None
        self.capture_handshake_configuration = enabled

    def _capture_handshake_configuration(self, value, pc):
        if (type(value) is not int or value != 3 or pc != 0x0817EE3C
                or self.handshake_configuration_requests != 0
                or self.timeout_enable_requests != 1 or self.last_timeout_write_pc != 0x0822C0AA
                or self.configuration_value != 0x80 or self.configuration_writes != 2
                or self.last_configuration_write_pc != 0x0822C0AA
                or self.retry_limit_writes != 2 or self.retry_limit_value != 0x0101
                or self.last_retry_limit_write_pc != 0x0817EE26
                or self.fifo_flush_writes != 1 or self.fifo_count != 0
                or self.last_fifo_flush_pc != 0x0817F1D2):
            raise Trap('Unsupported OT208 SIM handshake configuration request provenance')
        self.configuration_value = value
        self.configuration_writes += 1
        self.last_configuration_write_pc = self.last_handshake_write_pc = pc
        self.handshake_configuration_requests += 1
        self.timeout_disable_requests += 1
        return True

    def configure_retry_limits(self, *, enabled=False):
        """Select documented limit fields and the observed native RMW pair."""
        if type(enabled) is not bool:
            raise ValueError('SIM retry-limit retention enable must be boolean')
        if not hasattr(self, 'retry_limit_value'):
            self.retry_limit_value = RETRY_LIMIT_RESET
            self.retry_limit_reads = self.retry_limit_writes = 0
            self.last_retry_limit_write_pc = self._retry_read_value = None
        self.retain_retry_limits = enabled

    def configure_fifo_flush(self, *, enabled=False):
        """Select the actual native COUNT1 flush; never seed an empty FIFO."""
        if type(enabled) is not bool:
            raise ValueError('SIM FIFO flush enable must be boolean')
        if not hasattr(self, 'fifo_flush_writes'):
            self.fifo_flush_writes = self.fifo_count_reads = 0
            self.last_fifo_flush_pc = None
            self.fifo_count = None
        self.retain_fifo_flush = enabled

    def configure_timeout_request(self, *, enabled=False, status_discard_snapshot=None):
        """Capture one native enable request; timeout execution stays unsupported."""
        if (type(enabled) is not bool or enabled and not callable(status_discard_snapshot)
                or status_discard_snapshot is not None and not callable(status_discard_snapshot)):
            raise ValueError('SIM timeout-request capture requires a boolean and enabled discard-proof callback')
        if not hasattr(self, 'timeout_enable_requests'):
            self.timeout_enable_requests = 0
            self.last_timeout_write_pc = None
        if not hasattr(self, 'configuration_value'):
            self.configuration_value = 0  # The previous owner admitted only documented CONF reset/zero.
        self.capture_timeout_request = enabled
        self._status_discard_snapshot = status_discard_snapshot

    def _capture_timeout_enable(self, value, pc):
        if (not getattr(self, 'capture_timeout_request', False) or type(value) is not int or value != 0x80
                or pc != 0x0822C0AA or self.timeout_enable_requests != 0
                or self.disable_writes != 1 or self.last_write_pc != 0x080F6EB4
                or self.baud_rate_writes != 1 or self.baud_rate != NATIVE_BAUD_RATE
                or self.last_baud_write_pc != 0x0817F6C0
                or self.configuration_reads != 2 or self.configuration_writes != 1
                or self.last_configuration_write_pc != 0x0822C08C
                or self.wait_time_writes != 1 or self.wait_time != NATIVE_WAITING_TIME
                or self.last_wait_time_write_pc != 0x0822C09A):
            raise Trap('Unsupported OT208 SIM timeout-enable request provenance; counter execution is unimplemented')
        proof = self._status_discard_snapshot()
        expected = dict(enabled=True, firmware_sha256=UNLOCKED_SHA256, issued=True, sequence_pending=False,
            completed=True, admitted_reads=1, completed_discards=1, address=BASE + 0x14,
            read_pc=0x0822C0A4, clobber_gate=0x0822C0A8, physical_status_known_mask=0,
            read_clear_strobes=1)
        if not isinstance(proof, dict) or any(type(proof.get(key)) is not type(target) or proof[key] != target
                                               for key, target in expected.items()):
            raise Trap('Unsupported OT208 SIM timeout-enable request: completed exact status-discard proof is required')
        self.configuration_value = value
        self.configuration_writes += 1
        self.last_configuration_write_pc = self.last_timeout_write_pc = pc
        self.timeout_enable_requests += 1
        return True

    def configure_wait_time(self, *, enabled=False):
        """Opt into the observed WTIME parameter, without starting its counter."""
        if type(enabled) is not bool:
            raise ValueError('SIM waiting-time retention enable must be boolean')
        if not hasattr(self, 'wait_time'):
            self.wait_time = None
            self.wait_time_reads = self.wait_time_writes = 0
            self.last_wait_time_write_pc = None
        self.retain_wait_time = enabled

    def configure_configuration(self, *, enabled=False):
        """Select only the documented all-disabled CONF reset/zero RMW."""
        if type(enabled) is not bool:
            raise ValueError('SIM configuration retention enable must be boolean')
        if not hasattr(self, 'configuration_reads'):
            self.configuration_reads = self.configuration_writes = 0
            self.last_configuration_write_pc = None
        if not hasattr(self, 'configuration_value'):
            self.configuration_value = 0
        self.retain_configuration = enabled

    def configure_baud_rate(self, *, enabled=False):
        """Opt into native digital BRR retention, never seed a reset/reply."""
        if type(enabled) is not bool:
            raise ValueError('SIM baud-rate retention enable must be boolean')
        if not hasattr(self, 'baud_rate'):
            self.baud_rate = None
            self.baud_rate_writes = self.baud_rate_reads = 0
            self.last_baud_write_pc = None
        self.retain_baud_rate = enabled

    @staticmethod
    def _in_page(address):
        return type(address) is int and BASE <= address < BASE + PAGE_SIZE

    def _access(self, address, width):
        if type(width) is not int or width != 2 or address & 1:
            raise Trap(f'Unsupported OT208 SIM startup access width/alignment: address={address:#010x}, width={width!r}')
        if (address != IRQ_ENABLE
                and not (address == BAUD_RATE and getattr(self, 'retain_baud_rate', False))
                and not (address == CONFIGURATION and getattr(self, 'retain_configuration', False))
                and not (address == WAITING_TIME and getattr(self, 'retain_wait_time', False))
                and not (address == FIFO_COUNT and getattr(self, 'retain_fifo_flush', False))
                and not (address == RETRY_LIMITS and getattr(self, 'retain_retry_limits', False))
                and not (address == FIFO_TIDE and getattr(self, 'retain_tide_configuration', False))):
            raise Trap(f'Unsupported essential OT208 SIM register: {address:#010x}; '
                       'only explicitly enabled passive startup configuration is modeled')

    def read_override(self, address, width):
        if not self._in_page(address):
            return None
        self._access(address, width)
        retry = getattr(self, '_post_cleanup_retry', None)
        if retry is not None:
            value = retry.read_override(address, width)
            if value is not None:
                return value
        if address == FIFO_TIDE:
            if type(self.tide_value) is not int or self.tide_value not in (0, 1):
                raise Trap('Unsupported OT208 SIM_TIDE retained threshold configuration')
            self.tide_reads += 1
            self._tide_read_value = self.tide_value
            return self.tide_value  # Programmed parameters only, never FIFO/tide interrupt status.
        if address == RETRY_LIMITS:
            if type(self.retry_limit_value) is not int or self.retry_limit_value not in (0x0303, 0x0301, 0x0101):
                raise Trap('Unsupported OT208 SIM_RETRY retained limit configuration')
            self.retry_limit_reads += 1
            self._retry_read_value = self.retry_limit_value
            return self.retry_limit_value  # Maximum configured limits, never current retry/error status.
        if address == FIFO_COUNT:
            if not self._producers_quiet():
                raise Trap('Unsupported OT208 SIM_COUNT knowledge after an unmodeled controller/RX producer')
            if self.fifo_flush_writes <= 0 or type(self.fifo_count) is not int or self.fifo_count != 0:
                raise Trap('Unsupported OT208 SIM_COUNT read before a modeled native FIFO flush')
            self.fifo_count_reads += 1
            return 0  # Documented flush made the modeled FIFO empty; no receiver/card engine is accepted.
        if address == WAITING_TIME:
            if type(self.wait_time) is not int or self.wait_time != NATIVE_WAITING_TIME:
                raise Trap('Unsupported OT208 SIM WTIME read before an actual native configuration write')
            self.wait_time_reads += 1
            return self.wait_time
        if address == CONFIGURATION:
            value = self.configuration_value
            expected = (3 if getattr(self, 'handshake_configuration_requests', 0)
                        else 0x80 if getattr(self, 'timeout_enable_requests', 0) else 0)
            if type(value) is not int or value != expected:
                raise Trap('Unsupported OT208 SIM_CONF retained request provenance/value')
            self.configuration_reads += 1
            return value  # R/W configuration/request only, never counter status or completion.
        if address == BAUD_RATE:
            if type(self.baud_rate) is not int or self.baud_rate != NATIVE_BAUD_RATE:
                raise Trap('Unsupported OT208 SIM BRR read before an actual native configuration write')
            self.baud_rate_reads += 1
            return self.baud_rate
        value = getattr(self, 'irq_enable_value', 0)
        if (type(value) is not int or value not in (0, INITIAL_IRQ_MASK)
                or value == INITIAL_IRQ_MASK and not self._inactive_interrupt_context()):
            raise Trap('Unsupported OT208 SIM_IRQEN producer history or retained mask')
        self.enable_reads += 1
        return value  # Actual R/W mask; this is never a status or pending-bit read.

    def write_override(self, address, width, value, *, pc=None):
        if not self._in_page(address):
            return False
        self._access(address, width)
        if pc is not None and (type(pc) is not int or not 0 <= pc <= 0xFFFFFFFF):
            raise ValueError('SIM startup diagnostic PC must be null or an unsigned word')
        retry = getattr(self, '_post_cleanup_retry', None)
        if retry is not None and retry.write_override(address, width, value, pc=pc):
            return True
        if (address == IRQ_ENABLE and type(value) is int and value == INITIAL_IRQ_MASK
                and getattr(self, 'capture_initial_interrupt_mask', False)):
            return self._capture_initial_interrupt_mask(value, pc)
        if (address == CONFIGURATION and type(value) is int and value == 3
                and getattr(self, 'capture_handshake_configuration', False)):
            return self._capture_handshake_configuration(value, pc)
        if (getattr(self, 'timeout_enable_requests', 0)
                and address in (CONFIGURATION, BAUD_RATE, WAITING_TIME)):
            raise Trap('Unsupported OT208 SIM configuration change while the requested timeout engine is unimplemented')
        if address == FIFO_TIDE:
            if (type(value) is not int or value != 1 or pc != 0x081A9B94
                    or self.tide_writes != 0 or self.tide_value != 0 or self._tide_read_value != 0
                    or self.handshake_configuration_requests != 1 or self.timeout_disable_requests != 1
                    or self.timeout_enable_requests != 1 or self.last_timeout_write_pc != 0x0822C0AA
                    or self.configuration_value != 3 or self.last_configuration_write_pc != 0x0817EE3C
                    or self.fifo_flush_writes != 2 or self.last_fifo_flush_pc != 0x0817EE3E or self.fifo_count != 0
                    or self.retry_limit_writes != 2 or self.retry_limit_value != 0x0101):
                raise Trap('Unsupported OT208 SIM_TIDE write: only the observed native threshold RMW after handshake/flush is supported')
            self.tide_value = value
            self.tide_writes += 1
            self.last_tide_write_pc = pc
            self._tide_read_value = None
            return True
        if address == RETRY_LIMITS:
            step = self.retry_limit_writes
            expected = ((0x0303, 0x0301, 0x0817EE1C), (0x0301, 0x0101, 0x0817EE26))
            if (step >= len(expected) or type(value) is not int
                    or (self.retry_limit_value, value, pc) != expected[step]
                    or self._retry_read_value != self.retry_limit_value
                    or self.timeout_enable_requests != 1 or self.configuration_value != 0x80
                    or self.last_timeout_write_pc != 0x0822C0AA
                    or self.fifo_flush_writes != 1 or self.fifo_count != 0
                    or self.last_fifo_flush_pc != 0x0817F1D2):
                raise Trap('Unsupported OT208 SIM_RETRY write: only the observed native limit RMW pair after request/flush is supported')
            self.retry_limit_value = value
            self.retry_limit_writes += 1
            self.last_retry_limit_write_pc = pc
            self._retry_read_value = None
            return True
        if address == FIFO_COUNT:
            first = (pc == 0x0817F1D2 and self.fifo_flush_writes == 0
                and self.configuration_value == 0x80 and self.last_configuration_write_pc == 0x0822C0AA
                and getattr(self, 'handshake_configuration_requests', 0) == 0)
            second = (pc == 0x0817EE3E and self.fifo_flush_writes == 1 and self.last_fifo_flush_pc == 0x0817F1D2
                and self.configuration_value == 3 and self.last_configuration_write_pc == 0x0817EE3C
                and getattr(self, 'handshake_configuration_requests', 0) == 1
                and getattr(self, 'timeout_disable_requests', 0) == 1)
            if (type(value) is not int or value != 1 or not (first or second)
                    or self.timeout_enable_requests != 1 or self.last_timeout_write_pc != 0x0822C0AA
                    or self.disable_writes != 1 or self.last_write_pc != 0x080F6EB4
                    or self.baud_rate != NATIVE_BAUD_RATE or self.last_baud_write_pc != 0x0817F6C0
                    or self.wait_time != NATIVE_WAITING_TIME or self.last_wait_time_write_pc != 0x0822C09A):
                raise Trap('Unsupported OT208 SIM_COUNT flush: only the ordered native1 writers after the exact startup/request prefix are supported')
            self.fifo_count = 0  # Actual write semantics; no guessed pre-flush reset or physical card reply.
            self.fifo_flush_writes += 1
            self.last_fifo_flush_pc = pc
            return True
        if address == WAITING_TIME:
            if (type(value) is not int or value != NATIVE_WAITING_TIME or pc != 0x0822C09A
                    or self.disable_writes <= 0 or self.last_write_pc != 0x080F6EB4
                    or getattr(self, 'baud_rate_writes', 0) <= 0
                    or getattr(self, 'baud_rate', None) != NATIVE_BAUD_RATE
                    or getattr(self, 'last_baud_write_pc', None) != 0x0817F6C0
                    or getattr(self, 'configuration_writes', 0) <= 0
                    or getattr(self, 'last_configuration_write_pc', None) != 0x0822C08C):
                raise Trap('Unsupported OT208 SIM WTIME configuration: only native09D4 after the exact disabled startup prefix is supported')
            self.wait_time = value
            self.wait_time_writes += 1
            self.last_wait_time_write_pc = pc
            return True
        if address == CONFIGURATION:
            if type(value) is int and value == 0x80 and getattr(self, 'capture_timeout_request', False):
                return self._capture_timeout_enable(value, pc)
            if type(value) is not int or value != 0:
                raise Trap('Unsupported OT208 SIM_CONF operation: only the all-disabled native zero configuration is supported')
            self.configuration_writes += 1
            self.last_configuration_write_pc = pc
            return True
        if address == BAUD_RATE:
            if type(value) is not int or value != NATIVE_BAUD_RATE or self.disable_writes <= 0:
                raise Trap('Unsupported OT208 SIM BRR configuration: only native05D1 after IRQ disable is supported')
            self.baud_rate = value
            self.baud_rate_writes += 1
            self.last_baud_write_pc = pc
            return True
        if type(value) is not int or value != 0:
            raise Trap(f'Unsupported OT208 SIM interrupt enable: value={value!r}; '
                       'nonzero enables require supported status/interrupt behavior')
        self.disable_writes += 1
        self.irq_enable_value = 0
        self.last_write_pc = pc
        return True

    def snapshot(self):
        eligible_known = (getattr(self, 'initial_interrupt_mask_requests', 0) == 1
                          and getattr(self, 'status_clear_strobe_epoch', 0) in (1, 2)
                          and self._inactive_interrupt_context())
        return dict(policy='exact SIM startup configuration and optional timeout-request capture; timeout execution unsupported',
            base=BASE, access_width=2, irq_enable=getattr(self, 'irq_enable_value', 0), irq_enable_field_mask=IRQ_ENABLE_MASK,
            disable_writes=self.disable_writes, enable_reads=self.enable_reads,
            last_write_pc=self.last_write_pc,
            control_knowledge=dict(address=BASE,
                known_mask=3 if self._controller_pristine() else 0,
                known_value=0 if self._controller_pristine() else None,
                accepted_writes=getattr(self, 'accepted_controller_writes', 0),
                scope='documented SIMON/CSTOP R/W reset fields only; WRST/reserved readback UNKNOWN; generic CONT reads/writes unsupported'),
            retry_limits=dict(enabled=getattr(self, 'retain_retry_limits', False), address=RETRY_LIMITS,
                value=getattr(self, 'retry_limit_value', RETRY_LIMIT_RESET), defined_field_mask=RETRY_LIMIT_MASK,
                RX_limit=getattr(self, 'retry_limit_value', RETRY_LIMIT_RESET) & 7,
                TX_limit=(getattr(self, 'retry_limit_value', RETRY_LIMIT_RESET) >> 8) & 7,
                reads=getattr(self, 'retry_limit_reads', 0), writes=getattr(self, 'retry_limit_writes', 0),
                last_write_pc=getattr(self, 'last_retry_limit_write_pc', None),
                readback='documented RX/TX limit field resets3 each; reserved lanes represented0; then retained native writes',
                scope='maximum configured limits only; no current retry counts, parity/error response, protocol execution or IRQ'),
            tide_configuration=dict(enabled=getattr(self, 'retain_tide_configuration', False), address=FIFO_TIDE,
                value=getattr(self, 'tide_value', 0), defined_field_mask=FIFO_TIDE_MASK,
                RX_threshold_encoding=getattr(self, 'tide_value', 0) & 0xF,
                TX_threshold_encoding=(getattr(self, 'tide_value', 0) >> 8) & 0xF,
                reads=getattr(self, 'tide_reads', 0), writes=getattr(self, 'tide_writes', 0),
                last_write_pc=getattr(self, 'last_tide_write_pc', None),
                readback='documented RX/TX threshold field resets0; reserved lanes represented0; then actual native write',
                scope='programmed threshold parameters only; no FIFO/tide status, comparator execution or IRQ output'),
            fifo=dict(enabled=getattr(self, 'retain_fifo_flush', False), address=FIFO_COUNT,
                count=getattr(self, 'fifo_count', None) if self._producers_quiet() else None,
                flush_writes=getattr(self, 'fifo_flush_writes', 0),
                reads=getattr(self, 'fifo_count_reads', 0), last_write_pc=getattr(self, 'last_fifo_flush_pc', None),
                scope='known empty only after actual native COUNT1 flush; no receive/card engine, ATR/data/status or timeout reply'),
            accepted_active_commands=(getattr(self, 'timeout_enable_requests', 0)
                + getattr(self, 'handshake_configuration_requests', 0)
                + getattr(self, 'initial_interrupt_mask_requests', 0)),
            interrupt_mask=dict(enabled=getattr(self, 'capture_initial_interrupt_mask', False),
                requests=getattr(self, 'initial_interrupt_mask_requests', 0), value=getattr(self, 'irq_enable_value', 0),
                last_write_pc=getattr(self, 'last_interrupt_mask_write_pc', None)),
            status_eligibility=dict(known_mask=INITIAL_IRQ_MASK if eligible_known else 0,
                known_value=0 if eligible_known else None, unknown_mask=0xFFFF ^ INITIAL_IRQ_MASK if eligible_known else 0xFFFF,
                clear_strobe_epoch=getattr(self, 'status_clear_strobe_epoch', 0),
                last_strobe_pc=getattr(self, 'last_status_strobe_pc', None),
                accepted_rx_producer_inputs=getattr(self, 'accepted_rx_producer_inputs', 0),
                RXERR_ATRERR_scope='first genuine R/C strobe plus no accepted controller activation/RX producers',
                RX_producer_gating_classification='STRONG INFERENCE in the inactive virtual model; not physical pin/card facts',
                RXTIDE_scope='known empty FIFO0 does not exceed programmed RX threshold1',
                full_status_readback='UNKNOWN; generic status reads stay diagnostic',
                effects='metadata only; no card/ATR/error input, full-status zero, pending-IRQ clear or IRQ generation'),
            handshake_configuration=dict(enabled=getattr(self, 'capture_handshake_configuration', False),
                requests=getattr(self, 'handshake_configuration_requests', 0),
                last_write_pc=getattr(self, 'last_handshake_write_pc', None),
                value=3 if getattr(self, 'handshake_configuration_requests', 0) else None,
                scope='MCU-authored RXACK/TXACK enables and TOUT-disable request; no handshake/retry/error/card execution or IRQ'),
            timeout_request=dict(enabled=getattr(self, 'capture_timeout_request', False),
                requests=getattr(self, 'timeout_enable_requests', 0), last_write_pc=getattr(self, 'last_timeout_write_pc', None),
                disable_requests=getattr(self, 'timeout_disable_requests', 0),
                last_disable_write_pc=getattr(self, 'last_handshake_write_pc', None),
                last_requested_enable=(False if getattr(self, 'timeout_disable_requests', 0)
                    else True if getattr(self, 'timeout_enable_requests', 0) else None),
                waiting_time=getattr(self, 'wait_time', None),
                pending_execution_unimplemented=bool(getattr(self, 'timeout_enable_requests', 0)),
                counter_start_gating_completion='UNIMPLEMENTED; request capture is not execution or completion',
                output='MCU-authored CONF.TOUT enable/disable requests only; no deadline, stop acknowledgement, status, card/ATR reply or IRQ'),
            waiting_time=dict(enabled=getattr(self, 'retain_wait_time', False), address=WAITING_TIME,
                value=getattr(self, 'wait_time', None), writes=getattr(self, 'wait_time_writes', 0),
                reads=getattr(self, 'wait_time_reads', 0),
                last_write_pc=getattr(self, 'last_wait_time_write_pc', None),
                units='4 ETU; retained parameter only', allowed_native_value=NATIVE_WAITING_TIME,
                scope='no reset readback, running counter, completion, timeout status or IRQ'),
            configuration=dict(enabled=getattr(self, 'retain_configuration', False), address=CONFIGURATION,
                value=getattr(self, 'configuration_value', 0), defined_field_mask=CONFIGURATION_MASK,
                reads=getattr(self, 'configuration_reads', 0), writes=getattr(self, 'configuration_writes', 0),
                last_write_pc=getattr(self, 'last_configuration_write_pc', None),
                readback='documented reset0 or exact retained MCU request; reserved lanes represented0',
                timeout_protocol_flow_handshake_or_voltage_changes='only separately selected native TOUT and handshake requests; execution and other changes unsupported'),
            baud_rate=dict(enabled=getattr(self, 'retain_baud_rate', False), address=BAUD_RATE,
                value=getattr(self, 'baud_rate', None), writes=getattr(self, 'baud_rate_writes', 0),
                reads=getattr(self, 'baud_rate_reads', 0), last_write_pc=getattr(self, 'last_baud_write_pc', None),
                allowed_native_value=NATIVE_BAUD_RATE, field_mask=0x7FF,
                ETU_field_mask=0x7FC, SIMCLK_field_mask=3,
                ETU=372 if getattr(self, 'baud_rate', None) == NATIVE_BAUD_RATE else None,
                SIMCLK_selector=1 if getattr(self, 'baud_rate', None) == NATIVE_BAUD_RATE else None,
                scope='MCU-authored R/W configuration only; no reset readback, output clock, completion or card input'),
            reset_readback_policy='documented IRQEN field resets0; reserved lanes represented0',
            physical_card_presence='UNKNOWN; no input supplied',
            status_pending_atr_clock_completion_and_data='UNKNOWN; unsupported',
            effects='no pending-bit clear, protocol/card response, clock completion or IRQ generation')
