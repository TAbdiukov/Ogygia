"""Passive status for one continuously observed original Java install request.

The native terminal event proves its installer result, not durable registration.
This host presentation observer never calls guest code, writes guest memory,
supplies replies, or reconstructs a request from a loaded state.
"""
from copy import deepcopy

from unicorn import UC_HOOK_CODE

from .firmware import IMAGE_SHA256

PRODUCER, SENDER, DISPATCH = 0x03B025BC, 0x03CEEFB2, 0x03B00162
PARSER, TERMINAL, PARSER_RETURN = 0x03B012AC, 0x03CEFEE4, 0x03B0196A
GLOBAL, CONTEXT, MESSAGE = 0x033BE1AC, 0x033BE2F0, 0x5318
PRODUCER_RETURN, SENDER_RETURN = 0x1B931, 0x03B025F1
DISPATCH_RETURN, WRAPPER_RETURN, CORE_RETURN = 0x03CF0A0B, 0x03B001CB, 0x03B0196B
EVENT_RETURN, EVENT_OWNER = 0x03B01925, 0x033BC05C
FRAME_SIZE, EVENT_OFFSET = 0x5E0, 0x48
CODE = ((PRODUCER, 0x36), (0x03B028E8, 8), (0x03CEEF5A, 0x28),
        (0x03CEEE96, 0x66), (SENDER, 0x4E), (0x03B7D788, 0x50),
        (0x03CF09DC, 0x36), (DISPATCH, 0x7C), (0x03B01960, 0xC),
        (PARSER, 0x6B4), (TERMINAL, 0x6E), (0x03B6AD88, 6),
        (0x03AFFF2C, 6), (0x03B1BA0C, 0x50), (0x03B1B9FC, 8),
        (0x03CEF09C, 8), (0x03B002F8, 4), (0x03CF0A14, 4))


def _original(machine):
    from phoneemu.firmware import FirmwareImage
    from .rom_library import RomLibrary
    image, library = machine.firmware, machine.rom_library
    if (type(image) is not FirmwareImage or type(image.data) is not bytes
            or image.data is not image.file_data or image.sha256 != IMAGE_SHA256
            or type(library) is not RomLibrary or library.machine is not machine):
        raise ValueError('Native Java status requires the supported original phone library')
    library._image()
    for address, size in CODE:
        library._original(address, size)


def create(machine, file_id, channel):
    """Arm before the fresh host bridge calls B025BC(file_id,28,36).

    The caller must separately validate the original producer's return before
    publishing any observed installer result. Native execution can deliver the
    terminal event before that producer has returned to the host bridge.
    """
    return JavaInstallStatus(machine, file_id, channel)


class JavaInstallStatus:
    def __init__(self, machine, file_id, channel):
        if (type(file_id) is not int or not 0x80000000 <= file_id < 0x90000000
                or type(channel) is not int or not 0 < channel <= 255):
            raise ValueError('Native Java status requires a user file ID and an actual channel')
        _original(machine)
        self.machine, self.file_id, self.channel = machine, file_id, channel
        self._stage, self._result, self._closed = 'awaiting-producer', None, False
        self._producer = self._delivery = self._parser = None
        self._packet = self._body = self._signature = None
        self._history, self._hooks = [], []
        try:
            for address in (PRODUCER, SENDER, DISPATCH, PARSER, TERMINAL, PARSER_RETURN):
                self._hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self._observe,
                    begin=address, end=address))
        except BaseException:
            self.close()
            raise

    @property
    def result(self):
        return deepcopy(self._result)

    def snapshot(self):
        return deepcopy(dict(stage=self._stage, file_id=self.file_id, category=28,
            media=36, channel=self.channel, message=MESSAGE, packet=self._packet,
            result=self._result, closed=self._closed, history=self._history,
            policy='passive original native Java installer status',
            producer_return_confirmed=False, persistence_confirmed=False,
            scope='Native event only; producer return and durable registration remain separate checks'))

    def close(self):
        if self._closed:
            return
        self._closed = True
        for handle in self._hooks:
            self.machine.uc.hook_del(handle)
        self._hooks.clear()

    def _read(self, address, size):
        if (type(address) is not int or type(size) is not int or not 0 < size <= 0x1000
                or not any(row.base <= address < address+size <= row.base+row.size
                    and 'r' in row.permissions and 'w' in row.permissions
                    for row in self.machine.memory.descriptors)):
            raise ValueError('Native Java observation is outside bounded task RAM')
        value = self.machine.read(address, size)
        if len(value) != size:
            raise ValueError('Native Java observation returned short task RAM')
        return value

    def _word(self, address):
        return int.from_bytes(self._read(address, 4), 'little')

    def _constructed(self):
        if (self._word(GLOBAL) != 0x03B1BA0C
                or tuple(self._word(CONTEXT+4*i) for i in range(6))
                   != (0x03B1B9FC, GLOBAL+0xC, GLOBAL+0x190,
                       GLOBAL+0x10, GLOBAL+0xF8, GLOBAL+0x22C)):
            raise ValueError('Native Java service changed its original constructed context')

    def _task(self):
        machine, cpu = self.machine, self.machine.cpu
        if (cpu.cpsr & 0x3F != 0x33 or self._read(0x2D34, 2) != b'\0\0'
                or machine.board.interrupts.depth):
            raise ValueError('Native Java observation changed task mode or interrupt ownership')
        tcb, sp = self._word(0x2D30), cpu.reg(13)
        if (self._word(0x660), self._word(0x664), self._word(0x668)) != (0x1A3C, 50, 0x40):
            raise ValueError('Native Java observation changed the task pool')
        if not 0x1A3C <= tcb < 0x1A3C+50*0x40 or (tcb-0x1A3C) % 0x40:
            raise ValueError('Native Java observation has a foreign task')
        base, size = self._word(tcb+0x18), self._word(tcb+0x1C)
        if sp & 3 or not 0 < size <= 0x10000 or not base <= sp < sp+16 <= base+size:
            raise ValueError('Native Java observation changed its task stack')
        self._read(sp, 16)
        return dict(tcb=tcb, sp=sp, base=base, size=size)

    def _record(self, site, **values):
        self._history.append(dict(site=site, quanta=self.machine.quanta, **values))

    def _unknown(self, reason):
        if self._result is None:
            self._stage = 'unknown'
            self._result = dict(status='unknown', diagnostic=reason,
                file_id=self.file_id, producer_return_confirmed=False,
                persistence_confirmed=False)

    def _same_task(self, expected, actual, *, sp):
        if (actual['tcb'], actual['base'], actual['size'], actual['sp']) != (
                expected['tcb'], expected['base'], expected['size'], sp):
            raise ValueError('Native Java request changed its observed task or frame')

    def _packet_bytes(self):
        packet = self._read(self._packet, 24)
        if self._signature is not None and packet[6:] != self._signature:
            raise ValueError('Native Java request packet changed after delivery')
        return packet

    def _observe(self, uc, address, width, data):
        if self._closed or self._result is not None:
            return
        try:
            self._observe_native(address, width)
        except Exception as error:
            # This is a presentation observer. Losing proof cannot halt or
            # repair guest work, and can never create an installed claim.
            self._unknown(str(error))

    def _observe_native(self, address, width):
        machine, cpu = self.machine, self.machine.cpu
        if address == PRODUCER:
            if cpu.reg(0) != self.file_id:
                return
            if self._stage != 'awaiting-producer':
                raise ValueError('Native Java producer repeated before its request completed')
            _original(machine)
            self._constructed()
            if width != 2 or (cpu.reg(1), cpu.reg(2), cpu.reg(14)) != (28, 36, PRODUCER_RETURN):
                raise ValueError('Native Java producer does not match the fresh host request')
            self._producer = self._task()
            self._stage = 'awaiting-packet'
            self._record('producer', **self._producer)
        elif address == SENDER:
            if cpu.reg(14) != SENDER_RETURN:
                return
            if self._stage != 'awaiting-packet' or self._producer is None:
                raise ValueError('Native Java packet has no continuously observed producer')
            _original(machine)
            self._constructed()
            task = self._task()
            self._same_task(self._producer, task, sp=self._producer['sp']-24)
            pointer = cpu.reg(3)
            packet = self._read(pointer, 24)
            if (width != 2 or (cpu.reg(0), cpu.reg(1), cpu.reg(2)) != (self.channel, self.channel, MESSAGE)
                    or self._word(task['sp']) != 0
                    or int.from_bytes(packet[6:8], 'little') != 24
                    or int.from_bytes(packet[16:20], 'little') != self.file_id
                    or packet[20:22] != bytes((28, 36))):
                raise ValueError('Native Java packet differs from the original request envelope')
            self._packet, self._body = pointer, packet[16:]
            self._stage = 'awaiting-delivery'
            self._record('packet', packet=pointer, raw_packet=packet.hex(), **task)
        elif address == DISPATCH:
            if self._packet is None or cpu.reg(1) != self._packet:
                return
            if self._stage != 'awaiting-delivery':
                raise ValueError('Native Java request delivery repeated or lost its producer history')
            _original(machine)
            self._constructed()
            packet, task = self._packet_bytes(), self._task()
            if (width != 2 or cpu.reg(0) != GLOBAL or cpu.reg(14) != DISPATCH_RETURN
                    or int.from_bytes(packet[6:8], 'little') != 24
                    or int.from_bytes(packet[8:10], 'little') != self.channel
                    or int.from_bytes(packet[10:12], 'little') != self.channel
                    or int.from_bytes(packet[12:16], 'little') != MESSAGE
                    or packet[16:] != self._body):
                raise ValueError('Native Java delivery changed the original message or dispatcher')
            self._signature, self._delivery = packet[6:], task
            self._stage = 'awaiting-parser'
            self._record('delivery', raw_packet=packet.hex(), **task)
        elif address == PARSER:
            if self._packet is None or cpu.reg(1) != self._packet:
                return
            if self._stage != 'awaiting-parser' or self._delivery is None:
                raise ValueError('Native Java parser lacks its continuously observed delivery')
            _original(machine)
            self._constructed()
            task, packet = self._task(), self._packet_bytes()
            self._same_task(self._delivery, task, sp=self._delivery['sp']-16)
            if (width != 2 or (cpu.reg(0), cpu.reg(2), cpu.reg(3), cpu.reg(14))
                    != (CONTEXT, 0, 0, CORE_RETURN)
                    or self._word(task['sp']+4) != WRAPPER_RETURN
                    or self._word(task['sp']+12) != DISPATCH_RETURN
                    or task['sp']-FRAME_SIZE < task['base']):
                raise ValueError('Native Java parser changed the original context or caller')
            self._parser = task
            self._stage = 'parsing'
            self._record('parser', raw_packet=packet.hex(), **task)
        elif address == TERMINAL:
            if cpu.reg(14) != EVENT_RETURN or self._parser is None:
                return
            if self._stage != 'parsing':
                raise ValueError('Native Java terminal event lost its parser history')
            _original(machine)
            self._constructed()
            task, packet = self._task(), self._packet_bytes()
            frame = self._parser['sp']-FRAME_SIZE
            self._same_task(self._parser, task, sp=frame)
            pointer = cpu.reg(3)
            payload = self._read(pointer, 24)
            if (width != 2 or pointer != frame+EVENT_OFFSET
                    or (cpu.reg(0), cpu.reg(1), cpu.reg(2)) != (EVENT_OWNER, self._read(GLOBAL+4, 1)[0], 0)
                    or (self._word(frame), self._word(frame+4)) != (24, 1)
                    or tuple(self._word(frame+offset) for offset in (0x5BC, 0x5C0, 0x5C4, 0x5C8, 0x5DC))
                       != (CONTEXT, self._packet, 0, 0, CORE_RETURN)
                    or self._word(self._parser['sp']+4) != WRAPPER_RETURN
                    or self._word(self._parser['sp']+12) != DISPATCH_RETURN):
                raise ValueError('Native Java terminal event changed its original caller or saved request')
            event, value = payload[19:21]
            if event not in (0x86, 0x87) or event == 0x86 and not 1 <= value <= 100:
                raise ValueError('Native Java terminal event has an unknown result shape')
            self._record('terminal', raw_packet=packet.hex(), raw_event=payload.hex(), event=event, value=value, **task)
            self._stage = 'terminal'
            self._result = dict(status='native-installer-succeeded' if event == 0x86 else 'native-installer-rejected',
                file_id=self.file_id, event=event, raw_event=payload.hex(), native_value=value,
                app_id=value if event == 0x86 else None, reason=value if event == 0x87 else None,
                tcb=task['tcb'], packet=self._packet, caller=EVENT_RETURN,
                producer_return_confirmed=False, persistence_confirmed=False)
        elif address == PARSER_RETURN and self._parser is not None and self._stage == 'parsing':
            _original(machine)
            self._constructed()
            self._same_task(self._parser, self._task(), sp=self._parser['sp'])
            self._packet_bytes()
            raise ValueError('Native Java installer returned without an observed terminal event')
