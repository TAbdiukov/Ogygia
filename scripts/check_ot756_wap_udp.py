"""Bounded L3 check of an OT756 browser request through virtual WDP."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.parse import urlsplit

from unicorn import UC_HOOK_CODE

from audit_ot756_provider_receive import TimeLimit
from ot756 import wap_udp
from ot756_campaign.openwave_body_copy import POST_RETURN
from ot756_campaign.openwave_forms import (
    Budget, BudgetLimit, FIXTURES, FormRun, HUB, UPLOAD_URL, confirm_typed_value, l3_profile, new_row, restored,
)
from ot756_campaign.openwave_forms_jar import JAR_URI, controls
from ot756_campaign.openwave_hub import dispatch_idle, request_hub
from phoneemu.savestates import save_state
from wap_reference_receiver import FORM_PAGE


SITES = {
    0x03F4B1A4: 'poll profile', 0x03F4B1C0: 'status result',
    0x03F41EB8: 'evaluate bearer', 0x03F41F94: 'select bearer',
    0x03F41938: 'request open', 0x03F41974: 'configure connection',
    0x03F54BF8: 'build context', 0x03F40C6C: 'get endpoint',
    0x03F12414: 'open wrapper', 0x03E7BC58: 'platform open',
    0x03E7BD20: 'platform profile property', 0x03E6E424: 'platform pump',
    0x03F21D30: 'platform mailbox receive',
    0x03F42030: 'start session', 0x03F140CC: 'propose Connect',
    0x03F1B1E0: 'WTP transmit', 0x03E7BAEE: 'platform send',
    0x03ED5274: 'datagram ready', 0x03E7BB6C: 'pull datagram',
    0x03F13564: 'ConnectReply SDU store', 0x03F135BA: 'ConnectReply header page count',
    0x03F1549E: 'WSP method Reply',
    0x03F15154: 'WSP indication', 0x03F15400: 'WSP method send', 0x03F42792: 'WSP session POST',
    0x03F08CE0: 'browser ConnectReply decision', 0x03F41AE4: 'browser session ready',
    0x03F08D24: 'ConnectReply release branch', 0x03F08D2A: 'ConnectReply x-up-1 branch',
    0x03F11044: 'WSP handoff', 0x03F42286: 'browser queues method',
    0x03F424AC: 'browser checks request URI', 0x03F4BB54: 'browser clears request',
    0x03F4CA68: 'browser reports request error', 0x03F41C2C: 'browser reevaluates method queue',
    0x03F413B6: 'browser accepts reconnect mode',
    0x03F40884: 'browser checks proxy selection', 0x03F4088E: 'browser checks profile activation',
    0x03F418E0: 'browser bearer release', 0x03E7BCDA: 'platform close',
    0x03F1B270: 'server SDU check', 0x03F1B29A: 'send rejected',
    0x03F1B358: 'segmented send', 0x03F60D80: 'group refill',
}
ESTABLISHED = 'ConnectReply store and WSP state 2 observed'
DELIVERED = 'matching POST received and native WSP method Reply observed'
POST_RENDERED = 'matching POST received and native browser painted the exact receiver reply'
GET_REPLIED = 'native WSP reply to the GET observed'
GET_RENDERED = 'native browser painted the matching GET document'
GET_URL = 'http://origin.test/upload'
GET_SESSION_EPOCHS = 1024
WARM_PHASE_EPOCHS = 4096


def received_post(directory, before, staged_sha256, part_sha256):
    for path in sorted(set(directory.glob('post-*/receipt.json')) - before):
        try:
            receipt = json.loads(path.read_text(encoding='utf-8'))
        except (FileNotFoundError, json.JSONDecodeError):
            continue  # The receiver may still be writing the receipt.
        body = (path.parent / 'entity.bin').read_bytes()
        if sha256(body).hexdigest() != staged_sha256:
            continue
        if part_sha256 is not None and not any(
                sha256((path.parent / part['file']).read_bytes()).hexdigest() == part_sha256
                for part in receipt['parts']):
            continue
        return dict(receipt=receipt, path=str(path))
    return None


def queue_get(session, requests):
    session.submitting = True
    session.row.pop('hub_request', None)
    request_hub(session)
    requests.append(session.row['hub_request'])


def warm_post_session(session, probe, hits, file_uri=UPLOAD_URL, phase_epochs=WARM_PHASE_EPOCHS,
                      *, prepare_only=False):
    """Exercise the native proxy route before loading a fresh local F2 form."""
    row = session.row
    probe['original_document'] = session.browser_document()
    if probe['original_document'] is None:
        raise ValueError('The warm POST needs a foreground browser document')
    expected, form_url = session.expected, row['url']
    requests = probe['requests'] = []

    def queue(url):
        row.update(case=HUB, url=url)
        try:
            queue_get(session, requests)
        finally:
            row.update(case='F2', url=form_url)

    def watch_document(page):
        session.expected = page
        row.pop('parser', None)
        row.pop('matched_browser_paint', None)
        row['presentation'].clear()

    machine = session.m
    try:
        watch_document(FORM_PAGE)
        probe['phase'] = 'warm GET proxy initialization'
        queue(GET_URL)
        established = session.wait(
            probe['phase'], lambda: machine.quanta if machine.read(0x0331AB80, 1) == b'\x02' else None,
            epochs=phase_epochs)
        probe.update(established_epoch=established, phase='warm GET with initialized proxy')
        session.wait(probe['phase'], lambda: (row.get('matched_browser_paint') or
                     (machine.quanta - established >= GET_SESSION_EPOCHS
                      and machine.read(0x0331AB80, 1) == b'\x02'
                      and dispatch_idle(session.browser_schedule()))), sample=16, epochs=phase_epochs)
        if not hits['WSP method send']:
            queue(GET_URL)
        session.wait('warm GET fixture paint', lambda: row.get('matched_browser_paint'),
                     sample=16, epochs=phase_epochs)
        probe['get_paint'] = row.pop('matched_browser_paint')

        probe['phase'] = 'reload local F2 form'
        watch_document((FIXTURES / 'F2.XHTML').read_bytes())
        queue(form_url)
        session.wait(probe['phase'], lambda: row.get('matched_browser_paint'), sample=16, epochs=phase_epochs)
        probe['form_paint'] = row.pop('matched_browser_paint')
        if not prepare_only:
            if error := enter_file_uri(session, probe, file_uri):
                return error
    except BudgetLimit:
        raise
    except TimeLimit as error:
        return f'warm POST observation cap: {error}'
    finally:
        watch_document(expected)
        probe['active_document'] = session.browser_document()
    probe.update(before_submit_epoch=machine.quanta, form=session.saved_frame('before-warm-submit'))
    return None


def enter_file_uri(session, probe, file_uri):
    probe['phase'] = 'type and confirm file URI'
    field, _button = controls(session)
    session.focus_index(field['index'])
    entered = probe['input'] = confirm_typed_value(session, field, file_uri, path_probe=True)
    if entered['status'] != 'CHANGED' or entered.get('after_text') != file_uri:
        if file_uri == UPLOAD_URL:
            return 'native editor did not confirm the F0 file URI'
        return 'native editor did not confirm the selected JAR URI'
    return None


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
        # Keep a pre-handoff checkpoint so receiver changes can be verified
        # without repeating the deferred native Select timer and file read.
        allowance = self.machine._frame_poll_run
        self.machine._frame_poll_run = None
        try:
            save_state(self.machine, self.output / 'staged.ppst')
        finally:
            self.machine._frame_poll_run = allowance

    def matches_post(self):
        return self.machine.cpu.reg(1) == 1 and self.machine.cpu.reg(14) == POST_RETURN

    def network(self):
        self.epoch = self.machine.quanta
        self.started = perf_counter()


def run(machine, work, args, budget, receipt, adapter, managed=None):
    submission = Submission(machine, args.out)
    case = HUB if args.get_url else 'F2'
    row = new_row(case)
    if args.get_url:
        row['url'] = args.get_url
    form = getattr(managed, 'form_factory', FormRun)
    session = form(machine, work, args.out, row, case, budget,
                   inspect_staged_body=submission.store_body, handoff=submission)
    if args.expect_document is not None:
        session.expected = args.expect_document.read_bytes()
        receipt['expected_document_sha256'] = sha256(session.expected).hexdigest()
    file_uri = getattr(managed, 'file_uri', JAR_URI if args.u3 else UPLOAD_URL)
    probe = receipt['submission'] = dict(path_probe=file_uri)
    events = receipt['events'] = []
    hits = receipt['hits'] = dict.fromkeys(SITES.values(), 0)
    reply_epoch = None
    established_epoch = None
    prior_posts = (set(args.receiver_output.glob('post-*/receipt.json'))
                   if args.receiver_output is not None else set())
    if managed:
        managed.bind(machine, adapter, session)

    def observe(_uc, pc, _size, _data):
        nonlocal reply_epoch
        name = SITES[pc]
        hits[name] += 1
        if name == 'WSP method Reply' and reply_epoch is None:
            reply_epoch = machine.quanta
            if managed:
                managed.method_reply()
        if hits[name] <= 16:
            cpu = machine.cpu
            events.append(dict(epoch=machine.quanta, site=f'{pc:08X}', event=name,
                               task=machine.u32(wap_udp.CURRENT_TASK),
                               registers=[cpu.reg(i) for i in range(4)], lr=cpu.reg(14)))

    hooks = [machine.uc.hook_add(UC_HOOK_CODE, observe, begin=pc, end=pc) for pc in SITES]
    try:
        if getattr(managed, 'prepare_only', False):
            stop = warm_post_session(session, receipt.setdefault('warmup', {}), hits, file_uri,
                                     args.prepare_epochs, prepare_only=True)
            if stop:
                return stop
            managed.ready()
            return 'native GET and local F2 form painted'
        if args.get_url:
            requests = receipt['get_requests'] = []
            queue_get(session, requests)
            observation_epoch = machine.quanta
        elif args.resume_after_handoff:
            observation_epoch = machine.quanta
            if managed:
                session.submitting = True
        else:
            if args.warm_post_session:
                if stop := warm_post_session(session, receipt.setdefault('warmup', {}), hits,
                                             file_uri, args.prepare_epochs):
                    return stop
                reply_epoch = None
            elif getattr(managed, 'ready_pair', False):
                if stop := enter_file_uri(session, probe, file_uri):
                    return stop
                # GET replies belong to preparation. This run starts with a new method.
                reply_epoch = None
            _, button = controls(session)
            if before_submit := getattr(managed, 'before_submit', None):
                before_submit()
            session.submit(button['index'], probe)
            if submission.epoch is None:
                if probe.get('multipart_allocation_failure'):
                    return 'native multipart allocation failed before POST handoff'
                return 'native Submit returned before the POST handoff'
            body = (args.out / 'staged-entity.bin').read_bytes()
            staged_digest = sha256(body).hexdigest()
            if capture := getattr(managed, 'record_staging', None):
                capture(dict(bytes=len(body), sha256=staged_digest, epoch=submission.epoch))
            if managed:
                receipt['staged_entity_sha256'] = staged_digest
            elif staged_digest != args.staged_sha256:
                return 'staged entity differs from the expected multipart entity'
            observation_epoch = submission.epoch
        receipt['observation_epoch'] = observation_epoch
        if managed:
            managed.begin_observation()
        while True:
            if not managed and not adapter.counts['sent'] and machine.quanta - observation_epoch >= 512:
                return '512 observation epochs without a platform datagram'
            if args.observation_epochs is not None and machine.quanta - observation_epoch >= args.observation_epochs:
                return f'{args.observation_epochs} post-handoff observation epoch cap'
            if adapter.callback is None:
                if args.get_url:
                    if reply_epoch is not None:
                        if args.expect_document is not None:
                            if row.get('matched_browser_paint'):
                                return GET_RENDERED
                        elif machine.quanta - reply_epoch >= 512:
                            return GET_REPLIED
                    if machine.read(0x0331AB80, 1) == b'\x02':
                        if established_epoch is None:
                            established_epoch = machine.quanta
                        if (len(requests) == 1 and not hits['WSP method send']
                                and machine.quanta - established_epoch >= GET_SESSION_EPOCHS):
                            # The first request may only establish WSP. Use a
                            # fresh native GET to exercise the live session.
                            queue_get(session, requests)
                elif args.receiver_output is None:
                    if hits['ConnectReply SDU store'] and machine.read(0x0331AB80, 1) == b'\x02':
                        return ESTABLISHED
                elif reply_epoch is not None and machine.quanta - reply_epoch >= 512:
                    post = receipt.get('received_post')
                    if post is None:
                        post = (managed.post if managed else
                                received_post(args.receiver_output, prior_posts, args.staged_sha256, args.part_sha256))
                    if post:
                        receipt['received_post'] = post
                        if args.expect_document is None:
                            return DELIVERED
                        if row.get('matched_browser_paint'):
                            return POST_RENDERED
            session.step('WDP observation')
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
        receipt['handoff_epoch'] = submission.epoch
        receipt['reply_epoch'] = reply_epoch
        receipt['established_epoch'] = established_epoch
        receipt['wsp_state'] = machine.u32(0x0331AB80)
        receipt['native_frame'] = session.saved_frame('wdp-stop')
        if 'typing_interruption' in row:
            receipt['typing_interruption'] = row['typing_interruption']
        if args.expect_document is not None:
            receipt['document'] = {key: row[key] for key in ('parser', 'matched_browser_paint', 'local_errors')
                                   if key in row}
        staged = args.out / 'staged.ppst'
        if staged.exists():
            receipt['staged_checkpoint_sha256'] = sha256(staged.read_bytes()).hexdigest()


def main(argv=None, *, managed=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path, required=True,
                        help='For a fresh POST, an F2 checkpoint with the file path already entered')
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=3600)
    parser.add_argument('--staged-sha256')
    parser.add_argument('--receiver-output', type=Path,
                        help='Observe through POST and compare the receiver output directory')
    parser.add_argument('--part-sha256', help='Also require an exact saved file part')
    parser.add_argument('--expect-document', type=Path,
                        help='Require a native paint matched to these exact GET or POST reply bytes')
    parser.add_argument('--observation-epochs', type=int, help='Optional cap after handoff or GET queue')
    parser.add_argument('--prepare-epochs', type=int, default=WARM_PHASE_EPOCHS,
                        help='Epoch cap for each warm GET or F2 reload phase')
    parser.add_argument('--u3', action='store_true', help='Use the warm POST sequence with the factory JAR')
    start = parser.add_mutually_exclusive_group()
    start.add_argument('--resume-after-handoff', action='store_true',
                       help='Observe from a staged or post-handoff checkpoint without submitting again')
    start.add_argument('--get-fixture', action='store_true',
                       help='Queue a native GET for http://origin.test/upload from a loaded browser checkpoint')
    start.add_argument('--get-url', help='Queue a native GET for an HTTP(S) URL from a loaded browser checkpoint')
    start.add_argument('--warm-post-session', action='store_true',
                       help='Verify the native GET route, reload F2, then type the file URI and submit')
    wap_udp.add_arguments(parser)
    args = parser.parse_args(argv)
    if not wap_udp.enabled(args) or args.seconds <= 0 or (not managed and args.seconds > 10800):
        parser.error('Supply a WDP mode and a wall cap of 1 through 10800 seconds')
    if args.prepare_epochs <= 0 or (args.observation_epochs is not None and args.observation_epochs <= 0):
        parser.error('Epoch caps must be positive')
    if args.u3 and (args.get_fixture or args.get_url is not None):
        parser.error('--u3 requires a POST')
    if args.u3 and not args.resume_after_handoff:
        args.warm_post_session = True
    if args.get_fixture:
        args.get_url = GET_URL
    if args.get_url is not None:
        try:
            url = urlsplit(args.get_url)
            if (not 0 < len(args.get_url) < 127 or not args.get_url.isascii()
                    or any(ord(char) <= 32 or ord(char) == 127 for char in args.get_url)
                    or url.scheme not in ('http', 'https') or not url.hostname
                    or url.port == 0 or url.username is not None or url.password is not None):
                raise ValueError('Use an absolute ASCII HTTP(S) URL under 127 bytes without credentials')
        except ValueError as error:
            parser.error(str(error))
        if args.receiver_output is not None or args.part_sha256 is not None:
            parser.error('POST comparison options cannot be combined with a GET')
    if args.part_sha256 is not None and args.receiver_output is None:
        parser.error('--part-sha256 requires --receiver-output')
    if args.expect_document is not None and args.get_url is None and args.receiver_output is None:
        parser.error('--expect-document requires a GET or a POST comparison')
    if args.warm_post_session and args.receiver_output is None:
        parser.error('--warm-post-session requires --receiver-output')
    if ((not (args.resume_after_handoff or args.get_url) or args.receiver_output is not None)
            and args.staged_sha256 is None and not getattr(managed, 'record_staging', None)):
        parser.error('Supply --staged-sha256 for a fresh submission or POST comparison')
    profile, work = l3_profile(args.profile)
    args.out.mkdir(parents=True, exist_ok=bool(managed))
    budget = managed if managed else Budget(None, 'OT756 WDP', args.seconds)
    started = perf_counter()
    receipt = dict(lineage='L3', checkpoint_sha256=sha256(args.checkpoint.read_bytes()).hexdigest())
    reason = 'execution error'
    with TemporaryDirectory(prefix='ogygia-u-backing-', dir=getattr(managed, 'backing', None)) as storage:
        with restored(args.firmware, profile, args.checkpoint, Path(storage)) as machine:
            receipt['begin_epoch'] = machine.quanta
            nor = machine.flash.completed_operations
            adapter = wap_udp.WapUdp(args, args.out)
            try:
                adapter.attach(machine)
                reason = run(machine, work, args, budget, receipt, adapter, managed)
            except BudgetLimit as error:
                reason = f'wall cap ({error})'
            finally:
                if managed and managed.stop_reason:
                    reason = managed.stop_reason
                receipt.update(stop=reason, elapsed_seconds=round(perf_counter()-started, 3),
                               end_epoch=machine.quanta, nor_operations=machine.flash.completed_operations-nor,
                               adapter=adapter.counts)
                try:
                    if managed:
                        managed.capture_end(reason)
                    save_state(machine, args.out / 'end.ppst')
                    end_profile = args.out / 'end-profile.json'
                    if machine.profile == profile:
                        copyfile(args.profile, end_profile)
                    else:
                        end_profile.write_text(json.dumps(dict(profile=machine.profile.snapshot()), indent=2) + '\n',
                                               encoding='utf-8')
                    receipt['end_checkpoint_sha256'] = sha256((args.out / 'end.ppst').read_bytes()).hexdigest()
                finally:
                    adapter.close()
                    (args.out / 'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
                    print(json.dumps({key: receipt[key] for key in ('stop', 'end_epoch', 'adapter')}), flush=True)
    return 0 if reason in (ESTABLISHED, DELIVERED, POST_RENDERED, GET_REPLIED, GET_RENDERED) else 1


if __name__ == '__main__':
    raise SystemExit(main())
