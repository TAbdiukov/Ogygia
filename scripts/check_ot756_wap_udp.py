"""Bounded L3 observation of an OT756 F2 submission through virtual WDP."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from time import perf_counter

from unicorn import UC_HOOK_CODE

from ot756 import wap_udp
from ot756_campaign.openwave_body_copy import POST_RETURN
from ot756_campaign.openwave_forms import Budget, BudgetLimit, FormRun, UPLOAD_URL, l3_profile, new_row, restored
from ot756_campaign.openwave_forms_jar import controls
from phoneemu.savestates import save_state


SITES = {
    0x03F4B1A4: 'poll profile', 0x03F4B1C0: 'status result',
    0x03F41EB8: 'evaluate bearer', 0x03F41F94: 'select bearer',
    0x03F41938: 'request open', 0x03F41974: 'configure connection',
    0x03F54BF8: 'build context', 0x03F40C6C: 'get endpoint',
    0x03F12414: 'open wrapper', 0x03E7BC58: 'platform open',
    0x03E7BD20: 'platform profile property', 0x03E6E424: 'platform pump',
    0x03F42030: 'start session', 0x03F140CC: 'propose Connect',
    0x03F1B1E0: 'WTP transmit', 0x03E7BAEE: 'platform send',
    0x03ED5274: 'datagram ready', 0x03E7BB6C: 'pull datagram',
    0x03F13564: 'ConnectReply SDU store',
}
ESTABLISHED = 'ConnectReply store and WSP state 2 observed'


class Submission:
    def __init__(self, machine, output):
        self.machine = machine
        self.output = output
        self.epoch = None
        self.started = None

    def store_body(self, body):
        (self.output / 'staged-entity.bin').write_bytes(body)
        return dict(length=len(body), sha256=sha256(body).hexdigest())

    def stage(self, _handle):
        pass

    def matches_post(self):
        return self.machine.cpu.reg(1) == 1 and self.machine.cpu.reg(14) == POST_RETURN

    def network(self):
        self.epoch = self.machine.quanta
        self.started = perf_counter()


def run(machine, work, args, budget, receipt, adapter):
    submission = Submission(machine, args.out)
    session = FormRun(machine, work, args.out, new_row('F2'), 'F2', budget,
                      inspect_staged_body=submission.store_body, handoff=submission)
    probe = receipt['submission'] = dict(path_probe=UPLOAD_URL)
    events = receipt['events'] = []
    hits = receipt['hits'] = dict.fromkeys(SITES.values(), 0)

    def observe(_uc, pc, _size, _data):
        name = SITES[pc]
        hits[name] += 1
        if hits[name] <= 16:
            cpu = machine.cpu
            events.append(dict(epoch=machine.quanta, site=f'{pc:08X}', event=name,
                               task=machine.u32(wap_udp.CURRENT_TASK),
                               registers=[cpu.reg(i) for i in range(4)], lr=cpu.reg(14)))

    hooks = [machine.uc.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc) for pc in SITES]
    try:
        if args.resume_after_handoff:
            observation_epoch = machine.quanta
        else:
            _, button = controls(session)
            session.submit(button['index'], probe)
            if submission.epoch is None:
                return 'native Submit returned before the POST handoff'
            body = (args.out / 'staged-entity.bin').read_bytes()
            if sha256(body).hexdigest() != args.staged_sha256:
                return 'staged entity differs from the F0 comparison'
            observation_epoch = submission.epoch
        receipt['observation_epoch'] = observation_epoch
        while True:
            if not adapter.counts['sent'] and machine.quanta - observation_epoch >= 512:
                return '512 observation epochs without a platform datagram'
            if (hits['ConnectReply SDU store'] and machine.read(0x0331AB80, 1) == b'\x02'
                    and adapter.callback is None):
                return ESTABLISHED
            session.step('WDP observation')
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
        receipt['handoff_epoch'] = submission.epoch
        receipt['wsp_state'] = machine.u32(0x0331AB80)
        receipt['native_frame'] = session.saved_frame('wdp-stop')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path, required=True,
                        help='F2/path-confirmed.ppst with the F0 path already entered')
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=3600)
    parser.add_argument('--staged-sha256')
    parser.add_argument('--resume-after-handoff', action='store_true',
                        help='Observe from a post-handoff checkpoint without submitting again')
    wap_udp.add_arguments(parser)
    args = parser.parse_args()
    if not wap_udp.enabled(args) or not 0 < args.seconds <= 3600:
        parser.error('Supply a WDP mode and a wall cap of 1 through 3600 seconds')
    if not args.resume_after_handoff and args.staged_sha256 is None:
        parser.error('Supply --staged-sha256 for a fresh submission')
    profile, work = l3_profile(args.profile)
    args.out.mkdir(parents=True)
    budget = Budget(None, 'U1 F0 WDP', args.seconds)
    started = perf_counter()
    receipt = dict(lineage='L3', checkpoint_sha256=sha256(args.checkpoint.read_bytes()).hexdigest())
    reason = 'execution error'
    with TemporaryDirectory(prefix='ogygia-u-backing-') as storage:
        with restored(args.firmware, profile, args.checkpoint, Path(storage)) as machine:
            receipt['begin_epoch'] = machine.quanta
            nor = machine.flash.completed_operations
            adapter = wap_udp.WapUdp(args, args.out)
            try:
                adapter.attach(machine)
                reason = run(machine, work, args, budget, receipt, adapter)
            except BudgetLimit as error:
                reason = f'wall cap ({error})'
            finally:
                receipt.update(stop=reason, elapsed_seconds=round(perf_counter()-started, 3),
                               end_epoch=machine.quanta, nor_operations=machine.flash.completed_operations-nor,
                               adapter=adapter.counts)
                try:
                    save_state(machine, args.out / 'end.ppst')
                    copyfile(args.profile, args.out / 'end-profile.json')
                    receipt['end_checkpoint_sha256'] = sha256((args.out / 'end.ppst').read_bytes()).hexdigest()
                finally:
                    adapter.close()
                    (args.out / 'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
                    print(json.dumps({key: receipt[key] for key in ('stop', 'end_epoch', 'adapter')}), flush=True)
    return 0 if reason == ESTABLISHED else 1


if __name__ == '__main__':
    raise SystemExit(main())
