"""Validation-only read-only observer of original audio failure cleanup.

Usage after Machine construction: probe = AudioCleanupProbe(machine).
Add probe.snapshot() to validation output and call probe.close() when finished.
"""
from unicorn import UC_HOOK_CODE


class AudioCleanupProbe:
    # File offsets: failed start returns to CMP; reset/mute/off BLs; epilogue.
    STAGES = {0x209FF4: 'reset', 0x209FFA: 'mute', 0x20A000: 'amplifier_off',
              0x20A016: 'epilogue', 0x20A01C: 'return_branch'}

    def __init__(self, machine):
        self.machine = machine
        self.transactions = []
        self.active = None
        self.seen_failures = 0
        self.hooks = []
        self.return_hook = None
        offsets = [0x209FF0, *self.STAGES]
        for offset in offsets:
            address = machine.code_base + offset
            self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self._observe, begin=address, end=address))

    def _observe(self, uc, address, size, user):
        m = self.machine
        info = m.native.current() if m.native else None
        if not info or info['logical_id'] != 8:
            return
        offset = address - m.code_base
        if offset == 0x209FF0:
            policy = m.audio.start_policy
            count = policy.counts.get('unsupported_score_failures', 0)
            if count <= self.seen_failures or m.cpu.reg(0) != 0xffffffff:
                return
            self.seen_failures = count
            sp = m.cpu.reg(13)
            # Original sub209E98: PUSH r4-r7,lr then SUB sp,#20.
            target = int.from_bytes(m.read(sp + 36, 4), 'little')
            row = dict(sequence=count, accepted=dict(policy.recent[-1]), task=8,
                       tcb=info['tcb'], entry_sp=sp, expected_return=target,
                       observations=[], completed=False)
            self.transactions.append(row)
            self.active = row
            self._record('failure_received', address)
            return
        row = self.active
        if row is None or info['tcb'] != row['tcb']:
            return
        stage = self.STAGES[offset]
        expected_sp = row['entry_sp'] + (40 if stage == 'return_branch' else 0)
        if m.cpu.reg(13) != expected_sp:
            row['error'] = 'unexpected original cleanup stack'
            return
        self._record(stage, address)
        if stage == 'return_branch':
            if m.read(address, 2) != b'\x18\x47' or m.cpu.reg(3) != row['expected_return']:
                row['error'] = 'original return opcode or target differs'
                return
            target = row['expected_return'] & ~1
            self.return_hook = m.uc.hook_add(UC_HOOK_CODE, self._returned, begin=target, end=target)

    def _record(self, phase, address):
        self.active['observations'].append(dict(phase=phase, pc=address,
                                               sp=self.machine.cpu.reg(13),
                                               result=self.machine.cpu.reg(0)))

    def _returned(self, uc, address, size, user):
        m, row = self.machine, self.active
        info = m.native.current() if m.native else None
        if not row or not info or info['tcb'] != row['tcb'] or m.cpu.reg(13) != row['entry_sp'] + 40:
            return
        self._record('caller_returned', address)
        phases = [observation['phase'] for observation in row['observations']]
        row['completed'] = phases == ['failure_received', 'reset', 'mute', 'amplifier_off',
                                      'epilogue', 'return_branch', 'caller_returned']
        uc.hook_del(self.return_hook)
        self.return_hook = None
        self.active = None

    def snapshot(self):
        return dict(accepted=self.seen_failures,
                    completed=sum(row['completed'] for row in self.transactions),
                    transactions=self.transactions, active=self.active)

    def close(self):
        if self.return_hook is not None:
            self.machine.uc.hook_del(self.return_hook)
            self.return_hook = None
        for handle in self.hooks:
            self.machine.uc.hook_del(handle)
        self.hooks.clear()
