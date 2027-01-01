"""Headless cold-start WAP browsing using an external KK188451 image.

Use --gateway HOST:PORT --allow-nonloopback for an explicitly chosen public
gateway. Without --site, visit the five public WML sites below. Captures and
datagrams are evidence; a delivered HTTP error deck is not a successful page.
"""
from argparse import ArgumentParser, Namespace
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'src'), str(ROOT / 'scripts')]

import validate_ot715_milestones as native
from validate_ot715_text_input import type_text
from ot715.startup_settings import arm
from ot715.text_targets import focused_text_target
from ot715.wap_udp import WapUdp
from scripts.wap_reference_receiver import Cursor, parse_datagram, INVOKE, RESULT, GET


SITES = ('http://gtrxac.fi/', 'http://wap.ad/', 'http://wap.bs0dd.net/',
         'http://wap.ultraata.net/', 'http://wap.hutch3g.eu/')


def open_browser(run):
    run.boot_home()
    for key in ('up', 'select', 'select'):
        run.contact(key, 'open-wap-' + key)
        run.advance(512)


def enter_url(run, url):
    m = run.machine
    # A rendered card's menu starts with Link, Homepage, EnterAddress.
    for key in ('right', 'down', 'down', 'select'):
        run.contact(key, 'address-' + key)
        run.advance(512)
    target = focused_text_target(m)
    if (not target or target.get('kind') != 'wap_address'
            or m.read(target['buffer'], target['count']) != b'http://'):
        raise RuntimeError('Expected the original Enter address field and http:// prefix')
    if not url.startswith('http://') or not url.isascii():
        raise ValueError('Use an ASCII http:// WAP URL')
    m.text_input.set_enabled(True)
    try:
        type_text(run, url[len('http://'):], 'typed-address')
    finally:
        m.text_input.set_enabled(False)
    target = focused_text_target(m)
    if not target or m.read(target['buffer'], target['count']) != url.encode('ascii'):
        raise RuntimeError('The native URL differs from the requested site')
    for _ in range(2):
        run.contact('select', 'submit-address')
        run.advance(256)


def wire_rows(transport):
    transport.trace.flush()
    return [json.loads(line) for line in transport.path.read_text().splitlines()]


def wire_summary(rows):
    requests, replies = {}, []
    for row in rows:
        if row['direction'] not in ('in', 'out'):
            continue
        packet = parse_datagram(bytes.fromhex(row['data']))
        if packet.kind == INVOKE and packet.payload[:1] == bytes([GET]):
            cursor = Cursor(packet.payload[1:])
            requests[packet.tid & 0x7fff] = cursor.take(cursor.uintvar()).decode('ascii')
        elif packet.kind == RESULT and packet.payload[:1] == b'\x04':
            cursor = Cursor(packet.payload[2:])
            headers = Cursor(cursor.take(cursor.uintvar()))
            media = headers.value()
            if isinstance(media, bytes):
                media = Cursor(media).value()
            replies.append(dict(uri=requests.get(packet.tid & 0x7fff), status=packet.payload[1],
                                media=media, tid=packet.tid))
    return list(requests.values()), replies


def browse(run, transport, sites):
    """Retain native parser and LCD evidence for each requested URL."""
    m = run.machine
    parsed, decoded = [], []

    def compiled(_uc, pc, width, _):
        if width != 2 or m.cpu.cpsr & 0x3f != 0x33:
            raise RuntimeError('Unexpected compiled-WML media decoder context')
        decoded.append(dict(pc=pc, width=width, task=m.u32(0x25D4),
                            lr=m.cpu.reg(14), quanta=m.quanta))

    def wbxml(_uc, pc, width, _):
        if width != 2 or m.cpu.cpsr & 0x3f != 0x33:
            raise RuntimeError('Unexpected compiled-WML parser context')
        parsed.append(dict(pc=pc, width=width, task=m.u32(0x25D4),
                           lr=m.cpu.reg(14), quanta=m.quanta))

    hooks = [m._code_hook(wbxml, 0x03EB8A54), m._code_hook(compiled, 0x03E929D8)]
    results = []
    try:
        open_browser(run)
        for index, url in enumerate(sites):
            before = len(parsed)
            media_before = len(decoded)
            start = m.quanta
            if index or url != SITES[0]:
                # The startup homepage may still be in flight on the first
                # iteration. Settle it before opening the browser menu.
                if not index:
                    run.advance(3500)
                    before = len(parsed)
                    media_before = len(decoded)
                    start = m.quanta
                enter_url(run, url)
            # EnterAddress itself uses internal WML. Wait for the network
            # media decoder, then its WBXML parser, before claiming a page.
            def received_page():
                return (len(decoded) > media_before
                        and any(row['quanta'] >= decoded[media_before]['quanta'] for row in parsed[before:]))

            while not received_page() and m.quanta - start < 16000:
                run.advance(32)
            if not received_page():
                raise RuntimeError(f'No native compiled-WML parse for {url}')
            run.advance(1600)
            frame = run.capture(f'site-{index + 1}')
            rows = [row for row in wire_rows(transport) if row['epoch'] >= start]
            # Keep status and URI separate from LCD evidence: proxies can
            # return a compiled error page which the handset also renders.
            requests, replies = wire_summary(rows)
            documents = [reply for reply in replies if reply['uri'] == url or reply['media'] == 0x94]
            statuses = [reply['status'] for reply in documents]
            loaded = (url in requests
                      and any(reply['status'] == 0x20 and reply['media'] == 0x94 for reply in documents)
                      and all(0x20 <= reply['status'] < 0x40 for reply in documents))
            results.append(dict(url=url, image=frame['image'], start_quanta=start,
                                end_quanta=m.quanta, wsp_statuses=statuses,
                                requests=requests, replies=replies, loaded=loaded,
                                native_media=decoded[media_before:],
                                native_parses=parsed[before:]))
            native.write_json(run.output / 'sites.json', results)
            print(f"{url}: WSP {statuses}, LCD {frame['image']}", flush=True)
        return results
    finally:
        for hook in hooks:
            m.uc.hook_del(hook)


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--nvram', type=Path)
    parser.add_argument('--startup-settings', default='optimized-first',
                        choices=('optimized-first', 'optimized-always', 'original-always', 'no-action'))
    parser.add_argument('--gateway', default='127.0.0.1:9201')
    parser.add_argument('--allow-nonloopback', action='store_true')
    parser.add_argument('--site', action='append')
    parser.add_argument('--seconds', type=int, default=600)
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=False)
    results = []
    for index, site in enumerate(args.site or SITES):
        output = args.output / f'site-{index + 1}'
        run_args = Namespace(firmware=args.firmware, config=None, sound_diagnostics=None,
                             quantum=None, nvram=args.nvram or args.output / 'phone.nv',
                             trace='host', host_config=None,
                             host_set=['timing_mode=deterministic', 'allow_any_input=true'],
                             max_quanta=200000, timeout=args.seconds)
        # Reboot with committed NOR between sites. This also starts navigation
        # from the homepage when a preceding site focused an inline form field.
        run = native.Run(run_args, output, fresh=args.nvram is None and index == 0)
        transport = None
        success = False
        try:
            arm(run.machine, args.startup_settings)
            transport = WapUdp(Namespace(wap_udp_adapter=args.gateway,
                allow_nonloopback=args.allow_nonloopback, wap_udp_trace=None, wap_udp_replay=None), output)
            transport.attach(run.machine)
            result, = browse(run, transport, [site])
            result['directory'] = output.name
            results.append(result)
            native.write_json(args.output / 'sites.json', results)
            success = result['loaded']
        finally:
            if transport is not None:
                transport.close()
            run.close(success=success)
    return 0 if all(row['loaded'] for row in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
