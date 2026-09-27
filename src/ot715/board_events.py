"""OT-715 board-input event latch feeding the original source3 handler.

The original handler accepts either bit0 or bit1 for the board serial cause.
Using bit0 for an ADC-ready assertion and read-to-clear acknowledgement is a
local provisional policy; electrical edge polarity is not recovered.
"""
from phoneemu.errors import Trap


class BoardEvents:
    STATUS = 0x06004018
    SOURCE = 3
    ADC_EVENT = 1
    EMPTY = 0x8000

    def __init__(self, irq=None, trace=None, context=None, *, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('OT715 board events require a boolean profile selection')
        self.irq, self.trace, self.context, self.enabled = irq, trace, context, enabled
        self.adc_line = False
        self.pending = 0
        self.events = self.reads = self.acknowledgements = 0

    def _event(self, event, **fields):
        if self.trace:
            self.trace('serial', event, **(dict(self.context()) if self.context else {}), **fields)

    def _sync(self):
        if self.irq is not None:
            self.irq.set_line(self.SOURCE, bool(self.pending))

    def set_adc_line(self, asserted):
        if type(asserted) is not bool:
            raise ValueError('OT715 ADC event line must be boolean')
        if not self.enabled:
            if asserted:
                raise Trap('OT715 board ADC events require the explicit compatibility profile')
            return
        if asserted and not self.adc_line:
            self.pending |= self.ADC_EVENT
            self.events += 1
            self._sync()
            self._event('board_adc_event', source=self.SOURCE, value=self.ADC_EVENT,
                        confidence='PROVISIONAL assertion edge bit0; native source3 and consumer confirmed')
        self.adc_line = asserted

    def read(self, address, width):
        if address != self.STATUS or width != 2:
            raise Trap(f'OT715 board-event unsupported read {address:#010x}/{width}')
        if not self.enabled:
            raise Trap('OT715 board-event status requires the explicit compatibility profile')
        value = self.pending or self.EMPTY
        self.reads += 1
        self.acknowledgements += bool(self.pending)
        self.pending = 0
        self._sync()
        self._event('board_event_status', address=address, width=width, value=value,
                    confidence='STRONG INFERENCE read-to-clear; TENTATIVE empty bit15')
        return value

    def write(self, address, width, value):
        raise Trap(f'OT715 board-event status write is not established: {address:#010x}/{width}')

    def snapshot(self):
        return dict(enabled=self.enabled, source=self.SOURCE, pending=self.pending,
                    adc_line=self.adc_line, events=self.events, reads=self.reads,
                    acknowledgements=self.acknowledgements,
                    limitation='ADC assertion only; physical edge polarity and other causes unknown')
