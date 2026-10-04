"""Optional instruction-retirement observation, independent of timing policy.

Unicorn's code callbacks precede instructions. The native sparse dispatcher
counts admissions only after its observers; a stopped MMIO load can still abort
an admitted instruction. Reconcile that last attempt at the architectural
successor, including software-completed compatibility loads and exceptions.
This meter never supplies instruction budgets, advances a clock or changes a
guest register. Live ``emu_stop`` is the same opt-in contract as the dispatcher.
"""
from collections import Counter


class WorkMeter:
    def __init__(self, cpu):
        sparse = cpu.native_hooks.sparse_code
        if sparse is None:
            raise ValueError('Committed-work measurement requires the current native sparse dispatcher')
        self.cpu, self.sparse = cpu, sparse
        self.requested = self.admitted = self.committed = self.aborted = self.runs = 0
        self.software_completed_unadmitted = 0
        self.stops = Counter()
        self.last = None
        sparse.reset_meter(enabled=True)

    def begin(self, requested):
        self._before = self.sparse.instruction_entries
        self._compat_before = (self.cpu.thumb_bx_pc_branches, self.cpu.unaligned_loads,
                               self.cpu.unaligned_halfword_loads)
        self._requested = requested
        self._stopped = False
        self._missing = object()
        self._saved_stop = self.cpu.uc.__dict__.get('emu_stop', self._missing)
        original = self.cpu.uc.emu_stop

        def stopped():
            self._stopped = True
            return original()

        self._wrapper = stopped
        self.cpu.uc.emu_stop = stopped

    def finish(self, error=None):
        uc = self.cpu.uc
        if uc.__dict__.get('emu_stop') is self._wrapper:
            if self._saved_stop is self._missing:
                delattr(uc, 'emu_stop')
            else:
                uc.emu_stop = self._saved_stop
        info = self.sparse.meter_snapshot()
        admitted = info['entries'] - self._before
        compat_after = (self.cpu.thumb_bx_pc_branches, self.cpu.unaligned_loads,
                        self.cpu.unaligned_halfword_loads)
        compat_completed = tuple(after - before for before, after in
                                 zip(self._compat_before, compat_after))
        # A scoped BX PC is completed after its preinstruction hook cancels
        # native dispatch, so it has no admission. Unaligned loads were already
        # admitted; their completion counters instead prove retirement even
        # when LDR PC legitimately returns to its own instruction address.
        unadmitted_completed = compat_completed[0]
        completed_load = any(compat_completed[1:])
        unfinished = bool(admitted and info['last_seen_admitted']
            and (self._stopped or error is not None)
            and self.cpu.reg(15) == info['last_address']
            and self.cpu.last_stop_reason != 'exception_entry' and not completed_load)
        committed = admitted - int(unfinished) + unadmitted_completed
        if error is not None:
            reason = type(error).__name__
        else:
            reason = self.cpu.last_stop_reason or ('observer_stop' if self._stopped else 'budget')
        self.runs += 1
        self.requested += self._requested
        self.admitted += admitted
        self.committed += committed
        self.aborted += int(unfinished)
        self.software_completed_unadmitted += unadmitted_completed
        self.stops[reason] += 1
        self.last = dict(requested=self._requested, admitted=admitted, committed=committed,
                         aborted=int(unfinished), software_completed_unadmitted=unadmitted_completed,
                         reason=reason, final_pc=self.cpu.reg(15))

    def snapshot(self):
        return dict(requested=self.requested, admitted=self.admitted, committed=self.committed,
                    aborted=self.aborted, runs=self.runs, stops=dict(self.stops), last=self.last,
                    software_completed_unadmitted=self.software_completed_unadmitted,
                    meaning='architectural instructions completed across CPU.run calls; not clock cycles',
                    contract='native sparse admissions plus final-attempt reconciliation; live emu_stop only')

    def close(self):
        self.sparse.reset_meter(enabled=False)
        if getattr(self.cpu, 'work_meter', None) is self:
            self.cpu.work_meter = None
