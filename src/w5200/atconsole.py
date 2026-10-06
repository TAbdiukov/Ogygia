"""Host AT transport using the firmware's original task-29 command parser.

The host creates input through original allocator/send wrappers. It observes
original task-28 TX messages; it never substitutes command handlers or OK replies.
"""
from collections import deque
from pathlib import Path
import json
from unicorn import UC_HOOK_CODE
from .trace import Trap


class NativeATConsole:
    RX_EVENT = 0x5B08
    TX_EVENT = 0x5B07
    OPEN_EVENT = 0x5C01
    TASK = 29
    TX_TASK = 28
    ALLOC_OFFSET = 0x29740
    SEND_OFFSET = 0x296D8
    QUEUE_TABLE = 0x08038C48
    TERMINATOR = 0x0811B556
    MAX_COMMAND = 250
    HOST_BUFFER = 65536
    MAX_STREAM_MESSAGE = 255

    def __init__(self, machine, *, transcript_path=None,
                 timeout_quanta=500, sentinel=None):
        if timeout_quanta <= 0:
            raise ValueError('AT timeout_quanta must be positive')
        self.machine, self.cpu = machine, machine.cpu
        memory = machine.config['memory']
        self.sentinel = sentinel if sentinel is not None else memory['hle_base'] + memory['hle_size'] - 16
        if not memory['hle_base'] <= self.sentinel < memory['hle_base'] + memory['hle_size']:
            raise ValueError('AT return sentinel must lie inside the synthetic aperture')
        self.timeout_quanta = timeout_quanta
        self.transcript_path = Path(transcript_path) if transcript_path else None
        if self.transcript_path:
            self.transcript_path.parent.mkdir(parents=True, exist_ok=True)
            self.transcript_path.write_text('', encoding='utf8')
        self.commands = deque()
        self.active = None
        self.waiting = None
        self.session_open = False
        self.completed = 0
        self.sequence = 0
        self.records = []
        self._saved_context = None
        # These are host staging bytes, not guest serial or saved RTOS state.
        # Native allocation/send work below remains on the emulation thread.
        self._host_rx = bytearray()
        self._host_tx = bytearray()
        self._host_tx_overflow = False
        self._response = bytearray()
        self.hooks = [machine.uc.hook_add(UC_HOOK_CODE, self._returned_hook,
                                         begin=self.sentinel, end=self.sentinel)]
        target = (machine.code_base + 0xFFFEBCE4) & 0xffffffff
        self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self._observe_tx,
                                             begin=target, end=target))

    def _record(self, origin, direction, text='', **fields):
        row = dict(sequence=len(self.records) + 1, origin=origin, direction=direction,
                   text=text, quanta=self.machine.quanta, **fields)
        self.records.append(row)
        if self.transcript_path:
            with self.transcript_path.open('a', encoding='utf8') as stream:
                stream.write(json.dumps(row, ensure_ascii=True) + '\n')
        self.machine.trace('at', direction, origin=origin, text=text, **fields)
        return row

    def submit(self, command):
        """Queue one diagnostic-script line using the firmware's current S3.

        Interactive endpoints use receive(), which never changes guest bytes.
        Scripts retain their explicit serialization and diagnostic timeouts.
        """
        if not isinstance(command, str):
            raise ValueError('AT command must be a string')
        command = command.rstrip('\r\n')
        if not command:
            return False
        if self._host_rx or self.active and self.active['kind'] == 'stream':
            raise ValueError('AT scripts cannot share pending interactive input')
        try:
            encoded = command.encode('ascii')
        except UnicodeEncodeError as error:
            raise ValueError('AT command must contain ASCII only') from error
        if len(encoded) > self.MAX_COMMAND or any(byte < 32 or byte > 126 for byte in encoded):
            raise ValueError('AT line must contain at most 250 printable ASCII characters')
        self.sequence += 1
        self.commands.append(dict(id=self.sequence, command=command, raw=encoded))
        self._record('host', 'queued', command, command_id=self.sequence)
        return True

    def load_script(self, path):
        path = Path(path)
        text = path.read_text(encoding='utf8')
        commands = json.loads(text) if path.suffix.lower() == '.json' else [
            line for line in text.splitlines() if line.strip() and not line.lstrip().startswith('#')]
        if not isinstance(commands, list) or any(not isinstance(line, str) for line in commands):
            raise ValueError('AT script must be a JSON string array or one command per text line')
        for line in commands:
            self.submit(line)
        return len(commands)

    @property
    def has_pending_input(self):
        return bool(self.commands or self._host_rx)

    @property
    def script_busy(self):
        return bool(self.commands or self.waiting or
                    self.active and self.active['kind'] == 'command')

    def receive(self, data):
        """Stage exact stream bytes for the original serial RX message path."""
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError('Native AT receive requires bytes')
        if self.script_busy:
            return 0
        count = min(len(data), self.HOST_BUFFER - len(self._host_rx))
        self._host_rx.extend(data[:count])
        return count

    def drain_tx(self, max_bytes):
        """Drain only bytes observed in original task-28 transmit messages."""
        if type(max_bytes) is not int or max_bytes < 0:
            raise ValueError('Native AT TX drain limit must be nonnegative')
        if self._host_tx_overflow:
            raise ValueError('Native AT output exceeded its host buffer; endpoint closed')
        count = min(max_bytes, len(self._host_tx))
        data = bytes(self._host_tx[:count])
        del self._host_tx[:count]
        return data

    def clear_host_input(self):
        """Cancel unsubmitted host bytes without aborting native allocation/send."""
        self._host_rx.clear()

    def reset_host_buffers(self):
        self.clear_host_input()
        self._host_tx.clear()
        self._host_tx_overflow = False

    def _safe(self):
        m = self.machine
        if m.callbacks is None or m.callbacks.active or m.kernel:
            return None
        info = m.callbacks._safe_context()
        if info is None or info['logical_id'] in (self.TASK, self.TX_TASK):
            return None
        if not m.u32(self.QUEUE_TABLE + self.TASK * 4):
            return None
        # Original task initialization owns S3. A zero byte means not initialized.
        if not self.session_open and m.read(self.TERMINATOR, 1) != b'\r':
            return None
        return info

    def maybe_start(self):
        if self.active is not None:
            return False
        if self.waiting:
            if self.machine.quanta - self.waiting['start_quanta'] >= self.timeout_quanta:
                self._record('emulator', 'timeout', 'No terminal firmware response within the AT quantum budget.',
                             command_id=self.waiting['id'], command=self.waiting['command'])
                self.waiting = None
                self._response.clear()
            else:
                return False
        if not self.has_pending_input:
            return False
        info = self._safe()
        if info is None:
            return False
        if not self.session_open:
            work = dict(kind='open', event=self.OPEN_EVENT, payload=b'\x01\x00\x00\x00', size=4)
        elif self.commands:
            command = self.commands.popleft()
            line = command['raw'] + self.machine.read(self.TERMINATOR, 1)
            work = dict(kind='command', event=self.RX_EVENT,
                        payload=bytes([len(line)]) + line, size=260,
                        command=command['command'], id=command['id'])
            self.waiting = dict(id=command['id'], command=command['command'], start_quanta=self.machine.quanta)
            self._response.clear()
        else:
            # The native RX event has one length byte. Arbitrary host fragments,
            # CR/LF, NUL and changed S3 bytes pass through without line parsing.
            data = bytes(self._host_rx[:self.MAX_STREAM_MESSAGE])
            del self._host_rx[:len(data)]
            work = dict(kind='stream', event=self.RX_EVENT,
                        payload=bytes([len(data)]) + data, size=260)
        sp = self.cpu.reg(13)
        scratch = (sp - 32) & ~7
        self._saved_context = self.cpu.save()
        self.active = dict(work, stage='allocate', tcb=info['tcb'], task=info['logical_id'],
                           origin_sp=sp, scratch=scratch, original_scratch=self.machine.read(scratch, sp - scratch),
                           saved_cpu=self.cpu.snapshot())
        self.machine.write(scratch, bytes(sp - scratch))
        self.cpu.set_reg(13, scratch)
        self._call(self.ALLOC_OFFSET, [work['event'], work['size'], scratch])
        return True

    def _call(self, offset, args):
        for n, value in enumerate(args):
            self.cpu.set_reg(n, value)
        self.cpu.set_reg(14, self.sentinel | 1)
        self.cpu.branch((self.machine.code_base + offset) | 1)

    def _returned_hook(self, uc, address, size, user):
        self.machine.pending = ('at_return', None) if self.active else ('trap', 'Unexpected AT callback return')
        uc.emu_stop()

    def on_return(self):
        work = self.active
        if not work or self._saved_context is None or self.cpu.reg(15) != self.sentinel:
            raise Trap('AT callback return without matching saved context/sentinel')
        current = self.machine.native.current()
        if current is None or current['tcb'] != work['tcb'] or self.cpu.reg(13) != work['scratch']:
            raise Trap('AT callback returned on a different native task or stack')
        if work['stage'] == 'allocate':
            descriptor = self.machine.u32(work['scratch'])
            payload = self.machine.u32(work['scratch'] + 4)
            if not descriptor or payload != descriptor + 2:
                raise Trap('Original AT message allocation returned an invalid descriptor')
            if int.from_bytes(self.machine.read(descriptor, 2), 'little') != work['event']:
                raise Trap('Original AT allocation returned a different message identifier')
            self.machine.write(payload, work['payload'] + bytes(work['size'] - len(work['payload'])))
            work['stage'] = 'send'
            self._call(self.SEND_OFFSET, [self.TASK, work['scratch']])
            return False
        self.machine.write(work['scratch'], work['original_scratch'])
        self.cpu.restore(self._saved_context)
        if self.cpu.snapshot() != work['saved_cpu']:
            raise Trap('AT callback CPU context restoration failed')
        self.active, self._saved_context = None, None
        if work['kind'] == 'open':
            self.session_open = True
            self._record('host', 'session', 'Original AT session-open event sent to task29.')
        elif work['kind'] == 'command':
            self._record('host', 'sent', work['command'], command_id=work['id'])
        else:
            self._record('host', 'stream_sent', raw_hex=work['payload'][1:].hex())
        return True

    def _observe_tx(self, uc, address, size, user):
        if not self.session_open and not self.active:
            return
        try:
            pointer = self.machine.u32(self.cpu.reg(1))
            header = self.machine.read(pointer, 12)
            if header[5] != self.TX_TASK or int.from_bytes(header[10:12], 'little') != self.TX_EVENT:
                return
            length = self.machine.read(pointer + 12, 1)[0]
            capacity = int.from_bytes(header[8:10], 'little')
            if length + 1 > capacity:
                raise Trap('Original AT TX length exceeds its message payload')
            data = self.machine.read(pointer + 13, length)
            capacity = self.HOST_BUFFER - len(self._host_tx)
            self._host_tx.extend(data[:capacity])
            if len(data) > capacity and not self._host_tx_overflow:
                self._host_tx_overflow = True
                self._record('emulator', 'overflow', 'Native AT output exceeded its bounded host buffer.')
            self._record('firmware', 'tx', data.decode('ascii', errors='replace'), raw_hex=data.hex(),
                         command_id=self.waiting['id'] if self.waiting else None)
            if self.waiting:
                self._response.extend(data)
                lines = [line.strip() for line in bytes(self._response).decode('ascii', errors='replace').splitlines()]
                terminal = any(line in {'OK', 'ERROR', 'NO CARRIER', 'NO DIALTONE', 'BUSY', 'NO ANSWER', '0', '1', '3', '4', '6', '7', '8'}
                               or line.startswith(('+CME ERROR:', '+CMS ERROR:', 'CONNECT')) for line in lines)
                if terminal:
                    self.completed += 1
                    self.waiting = None
                    self._response.clear()
        except Trap as error:
            self.machine.pending = ('trap', str(error))
            uc.emu_stop()

    def snapshot(self):
        active = None if self.active is None else {k:v for k,v in self.active.items()
            if k not in {'payload', 'original_scratch', 'saved_cpu'}}
        return dict(session_open=self.session_open, active=active, waiting=self.waiting,
                    queued=[{'id':x['id'], 'command':x['command']} for x in self.commands],
                    completed=self.completed, host_rx_buffered=len(self._host_rx),
                    host_tx_buffered=len(self._host_tx), host_tx_overflow=self._host_tx_overflow,
                    sentinel=self.sentinel,
                    mechanism='original task29 parser, native allocation/send, observed task28 TX')
