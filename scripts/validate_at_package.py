"""Validate frozen Windows AT endpoints with external firmware and owned windows.

All input targets HWNDs belonging to the launched emulator process tree. There
is no global keyboard injection, guest-code patch, firmware bundling or separate
Python terminal process. Runtime captures stay beneath ignored artifacts/.
"""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import time


ROOT = Path(__file__).resolve().parents[1]
DEVICES = {'lg-w5200': ('native', 'ATI', b'LG Electronics Inc.'),
           'alcatel-ot715': ('wired', 'AT+CGMI', b'ALCATEL')}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def until(predicate, timeout, process=None, description='operation'):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        if process is not None and process.poll() is not None:
            raise RuntimeError(f'Emulator exited during {description}: status {process.returncode}')
        time.sleep(0.05)
    raise TimeoutError(f'Timed out waiting for {description}')


class OwnedWindows:
    """Windows test instrumentation restricted to one launched process tree."""
    WM_CHAR, WM_KEYDOWN, WM_KEYUP, WM_CLOSE = 0x102, 0x100, 0x101, 0x10

    def __init__(self, pid):
        self.pid = pid
        self.user = ctypes.WinDLL('user32', use_last_error=True)
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.gdi = ctypes.WinDLL('gdi32', use_last_error=True)
        self.callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        declarations = (
            (self.user.EnumWindows, [self.callback, wintypes.LPARAM], wintypes.BOOL),
            (self.user.GetWindowThreadProcessId, [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            (self.user.GetWindowTextLengthW, [wintypes.HWND], ctypes.c_int),
            (self.user.GetWindowTextW, [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            (self.user.PostMessageW, [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], wintypes.BOOL),
            (self.user.SetForegroundWindow, [wintypes.HWND], wintypes.BOOL),
            (self.user.GetClientRect, [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
            (self.user.GetDC, [wintypes.HWND], wintypes.HDC),
            (self.user.ReleaseDC, [wintypes.HWND, wintypes.HDC], ctypes.c_int),
            (self.user.PrintWindow, [wintypes.HWND, wintypes.HDC, wintypes.UINT], wintypes.BOOL),
            (self.gdi.CreateCompatibleDC, [wintypes.HDC], wintypes.HDC),
            (self.gdi.CreateCompatibleBitmap, [wintypes.HDC, ctypes.c_int, ctypes.c_int], wintypes.HBITMAP),
            (self.gdi.SelectObject, [wintypes.HDC, wintypes.HGDIOBJ], wintypes.HGDIOBJ),
            (self.gdi.DeleteObject, [wintypes.HGDIOBJ], wintypes.BOOL),
            (self.gdi.DeleteDC, [wintypes.HDC], wintypes.BOOL),
            (self.kernel.CreateToolhelp32Snapshot, [wintypes.DWORD, wintypes.DWORD], wintypes.HANDLE),
            (self.kernel.CloseHandle, [wintypes.HANDLE], wintypes.BOOL),
        )
        for function, arguments, result in declarations:
            function.argtypes, function.restype = arguments, result

    def pids(self):
        class Entry(ctypes.Structure):
            _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD),
                        ('heap', ctypes.c_size_t), ('module', wintypes.DWORD), ('threads', wintypes.DWORD),
                        ('parent', wintypes.DWORD), ('priority', wintypes.LONG), ('flags', wintypes.DWORD),
                        ('name', wintypes.WCHAR * 260)]
        first, following = self.kernel.Process32FirstW, self.kernel.Process32NextW
        for function in (first, following):
            function.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
            function.restype = wintypes.BOOL
        snapshot = self.kernel.CreateToolhelp32Snapshot(2, 0)
        if snapshot == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        parents = {}
        try:
            item = Entry()
            item.size = ctypes.sizeof(item)
            available = first(snapshot, ctypes.byref(item))
            while available:
                parents[item.pid] = item.parent
                available = following(snapshot, ctypes.byref(item))
        finally:
            self.kernel.CloseHandle(snapshot)
        owned = {self.pid}
        while True:
            expanded = owned | {pid for pid, parent in parents.items() if parent in owned}
            if expanded == owned:
                return owned
            owned = expanded

    def windows(self):
        owned, windows = self.pids(), []

        @self.callback
        def collect(handle, unused):
            pid = wintypes.DWORD()
            self.user.GetWindowThreadProcessId(handle, ctypes.byref(pid))
            if pid.value in owned:
                text = ctypes.create_unicode_buffer(self.user.GetWindowTextLengthW(handle) + 1)
                self.user.GetWindowTextW(handle, text, len(text))
                if text.value:
                    windows.append({'handle': int(handle), 'pid': pid.value, 'title': text.value})
            return True

        self.user.EnumWindows(collect, 0)
        return windows

    def assert_owned(self, handle):
        pid = wintypes.DWORD()
        self.user.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        if pid.value not in self.pids():
            raise RuntimeError('Refusing to access a window outside the launched process tree')

    def post(self, handle, message, first=0, second=0):
        self.assert_owned(handle)
        if not self.user.PostMessageW(handle, message, first, second):
            raise ctypes.WinError(ctypes.get_last_error())

    def command(self, handle, command):
        self.assert_owned(handle)
        self.user.SetForegroundWindow(handle)
        for character in command:
            self.post(handle, self.WM_CHAR, ord(character), 1)
        self.post(handle, self.WM_KEYDOWN, 0x0D, 1 | (0x1C << 16))
        self.post(handle, self.WM_KEYUP, 0x0D, 1 | (0x1C << 16) | (3 << 30))

    def capture(self, handle, path):
        from PIL import Image
        self.assert_owned(handle)

        class Header(ctypes.Structure):
            _fields_ = [('size', wintypes.DWORD), ('width', wintypes.LONG), ('height', wintypes.LONG),
                        ('planes', wintypes.WORD), ('bits', wintypes.WORD), ('compression', wintypes.DWORD),
                        ('image_size', wintypes.DWORD), ('xppm', wintypes.LONG), ('yppm', wintypes.LONG),
                        ('used', wintypes.DWORD), ('important', wintypes.DWORD)]

        class BitmapInfo(ctypes.Structure):
            _fields_ = [('header', Header), ('colors', wintypes.DWORD * 3)]

        self.gdi.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                     wintypes.LPVOID, ctypes.POINTER(BitmapInfo), wintypes.UINT]
        self.gdi.GetDIBits.restype = ctypes.c_int
        rectangle = wintypes.RECT()
        if not self.user.GetClientRect(handle, ctypes.byref(rectangle)):
            raise ctypes.WinError(ctypes.get_last_error())
        width, height = rectangle.right, rectangle.bottom
        source = self.user.GetDC(handle)
        target = self.gdi.CreateCompatibleDC(source)
        bitmap = self.gdi.CreateCompatibleBitmap(source, width, height)
        previous = self.gdi.SelectObject(target, bitmap)
        try:
            if not self.user.PrintWindow(handle, target, 1):
                raise RuntimeError('Windows could not capture the owned SDL window')
            self.gdi.SelectObject(target, previous)
            information = BitmapInfo()
            information.header = Header(ctypes.sizeof(Header), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
            pixels = ctypes.create_string_buffer(width * height * 4)
            if not self.gdi.GetDIBits(target, bitmap, 0, height, pixels, ctypes.byref(information), 0):
                raise ctypes.WinError(ctypes.get_last_error())
            Image.frombuffer('RGB', (width, height), pixels, 'raw', 'BGRX', 0, 1).save(path)
        finally:
            self.gdi.SelectObject(target, previous)
            self.gdi.DeleteObject(bitmap)
            self.gdi.DeleteDC(target)
            self.user.ReleaseDC(handle, source)


def original_bytes(directory, device):
    if device == 'lg-w5200':
        path = directory / 'at-transcript.jsonl'
        rows = path.read_text(encoding='utf8').splitlines() if path.exists() else []
        return b''.join(bytes.fromhex(row['raw_hex']) for line in rows
                        if (row := json.loads(line)).get('origin') == 'firmware' and 'raw_hex' in row)
    path = directory / 'trace.jsonl'
    result = bytearray()
    if path.exists():
        for line in path.read_text(encoding='utf8').splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue  # The final live trace row may still be buffered.
            if (row.get('category') == 'async_serial' and row.get('base') == 0x0600A000
                    and row.get('event') == 'tx_completed'):
                result.append(row['value'])
    return bytes(result)


def wired_ready(directory):
    """Observe the original UART initialization/reopen, without touching RAM."""
    path = directory / 'trace.jsonl'
    enables = 0
    if path.exists():
        for line in path.read_text(encoding='utf8').splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if (row.get('category') == 'async_serial' and row.get('base') == 0x0600A000
                    and row.get('event') == 'configuration_write'
                    and row.get('address') == 0x0600A014 and row.get('value') == 0x79):
                enables += 1
    return enables >= 2


def wait_for_original_channel(args, process, directory, device):
    if device == 'alcatel-ot715':
        until(lambda: wired_ready(directory), args.timeout, process, 'original wired UART initialization/reopen')
        # The proved native ready helper follows the final reopen by four
        # deterministic ticks. Let the running child schedule that path.
        time.sleep(1)


def launch(args, device, firmware, endpoint, directory):
    channel = DEVICES[device][0]
    directory.mkdir(parents=True, exist_ok=False)
    command = [str(args.exe), '--machine', device, str(firmware), '--deterministic', '--mute',
               '--fresh-nvram', '--nvram', str(directory / f'{device}.nv'), '--output', str(directory),
               '--trace', '']  # Complete original peripheral evidence; no injected probes.
    if endpoint == 'socket':
        command += ['--headless', '--at-socket', f'{channel}=127.0.0.1:0', '--max-quanta',
                    str(args.lg_quanta if device == 'lg-w5200' else args.ot_quanta)]
    else:
        command += ['--at-console', channel, '--max-quanta', '0']
    log = (directory / 'process-output.txt').open('w', encoding='utf8')
    environment = dict(os.environ)
    environment.pop('SDL_VIDEODRIVER', None)
    environment['SDL_AUDIODRIVER'] = 'dummy'
    process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                               creationflags=subprocess.CREATE_NO_WINDOW, env=environment)
    return process, log, command


def socket_case(args, device, firmware, directory):
    process, log, command = launch(args, device, firmware, 'socket', directory)
    report = {'device': device, 'endpoint': 'socket', 'command': command, 'checks': {}, 'errors': []}
    responses = []
    try:
        def address():
            text = (directory / 'process-output.txt').read_text(encoding='utf8', errors='replace')
            match = re.search(r'AT socket \w+: ([0-9.]+):(\d+)', text)
            return (match[1], int(match[2])) if match else None

        listening = until(address, args.timeout, process, 'socket listener')
        wait_for_original_channel(args, process, directory, device)
        with socket.create_connection(listening, timeout=2) as client:
            client.settimeout(0.2)
            for instruction in ('AT', DEVICES[device][1]):
                payload = instruction.encode('ascii') + b'\r'
                client.sendall(payload[:1])
                time.sleep(0.025)
                client.sendall(payload[1:])
                response = bytearray()

                def complete():
                    try:
                        data = client.recv(65536)
                    except socket.timeout:
                        return False
                    if not data:
                        raise RuntimeError(f'AT connection closed during {instruction}: {bytes(response)!r}')
                    response.extend(data)
                    return b'\r\nOK\r\n' in response

                until(complete, args.timeout, process, f'original {instruction} socket reply')
                responses.append(bytes(response))
        process.wait(timeout=args.timeout)
        summary = json.loads((directory / 'summary.json').read_text(encoding='utf8'))
        trace = original_bytes(directory, device)
        report['checks'] = {'loopback_listener': listening[0] == '127.0.0.1',
                            'native_ok': all(b'\r\nOK\r\n' in response for response in responses),
                            'native_identity': DEVICES[device][2] in responses[-1],
                            'original_tx_matches_socket': all(response in trace for response in responses),
                            'normal_budget_exit': process.returncode == 2 and summary['result'] == 'budget_exhausted'}
        if device == 'alcatel-ot715':
            serial = summary['wired_serial']
            report['checks']['native_uart_consumed_commands'] = serial['rx_consumed'] == 3 + len(DEVICES[device][1]) + 1
            report['checks']['native_uart_transmitted_responses'] = serial['tx_completed'] >= sum(map(len, responses))
            report['uart'] = serial
        report.update(address=listening, responses=[value.decode('ascii', errors='backslashreplace') for value in responses],
                      returncode=process.returncode)
    except (OSError, ValueError, RuntimeError, TimeoutError, subprocess.TimeoutExpired) as error:
        report['errors'].append(str(error))
    finally:
        if process.poll() is None:
            try:
                process.wait(timeout=args.timeout)
            except subprocess.TimeoutExpired:
                report['errors'].append('Bounded headless process exceeded the shutdown timeout')
                process.kill()
                process.wait(timeout=10)
        log.close()
    report['passed'] = bool(report['checks']) and all(report['checks'].values()) and not report['errors']
    return report


def console_case(args, device, firmware, directory):
    process, log, command = launch(args, device, firmware, 'console', directory)
    report = {'device': device, 'endpoint': 'console', 'command': command, 'checks': {}, 'errors': []}
    windows = OwnedWindows(process.pid)
    try:
        terminal = until(lambda: next((item for item in windows.windows() if item['title'].startswith('AT console')), None),
                         args.timeout, process, 'dedicated SDL AT console')
        phone = until(lambda: next((item for item in windows.windows() if 'original firmware' in item['title']), None),
                      args.timeout, process, 'phone window')
        report['windows'] = [phone, terminal]
        wait_for_original_channel(args, process, directory, device)
        for instruction in ('AT', DEVICES[device][1]):
            previous = len(original_bytes(directory, device))
            windows.command(terminal['handle'], instruction)
            # UART trace writes are buffered; wait for a reply if visible,
            # otherwise allow guest progress before sending the next line.
            deadline = time.monotonic() + args.console_wait
            while time.monotonic() < deadline and process.poll() is None:
                if b'\r\nOK\r\n' in original_bytes(directory, device)[previous:]:
                    break
                time.sleep(0.1)
        time.sleep(0.3)
        windows.capture(terminal['handle'], directory / 'console.png')
        windows.capture(phone['handle'], directory / 'phone.png')
        windows.post(terminal['handle'], windows.WM_CLOSE)
        until(lambda: not any(item['handle'] == terminal['handle'] for item in windows.windows()),
              10, process, 'console-only close')
        phone_survived = process.poll() is None and any(item['handle'] == phone['handle'] for item in windows.windows())
        windows.post(phone['handle'], windows.WM_CLOSE)
        process.wait(timeout=args.timeout)
        summary = json.loads((directory / 'summary.json').read_text(encoding='utf8'))
        response = original_bytes(directory, device)
        report['checks'] = {'dedicated_console_created': terminal['handle'] != phone['handle'],
                            'console_close_keeps_phone_running': phone_survived,
                            'normal_window_exit': process.returncode == 0 and summary['result'] == 'window_closed',
                            'native_ok_twice': response.count(b'\r\nOK\r\n') >= 2,
                            'native_identity': DEVICES[device][2] in response}
        if device == 'alcatel-ot715':
            serial = summary['wired_serial']
            report['checks']['native_uart_consumed_commands'] = serial['rx_consumed'] == 3 + len(DEVICES[device][1]) + 1
            report['checks']['native_uart_transmitted_responses'] = serial['tx_completed'] >= len(response)
            report['uart'] = serial
        report.update(response=response.decode('ascii', errors='backslashreplace'), returncode=process.returncode,
                      screenshot=str(directory / 'console.png'))
    except (OSError, ValueError, RuntimeError, TimeoutError, subprocess.TimeoutExpired) as error:
        report['errors'].append(str(error))
    finally:
        if process.poll() is None:
            for item in windows.windows():
                try:
                    windows.post(item['handle'], windows.WM_CLOSE)
                except OSError:
                    pass
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        log.close()
    report['passed'] = bool(report['checks']) and all(report['checks'].values()) and not report['errors']
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', required=True, type=Path)
    parser.add_argument('--lg-firmware', type=Path, default=os.environ.get('W5200_FIRMWARE'))
    parser.add_argument('--ot-firmware', type=Path, default=os.environ.get('OT715_FIRMWARE'))
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--timeout', type=float, default=300)
    parser.add_argument('--console-wait', type=float, default=20)
    parser.add_argument('--lg-quanta', type=int, default=400)
    parser.add_argument('--ot-quanta', type=int, default=10000)
    parser.add_argument('--endpoint', choices=('socket', 'console', 'both'), default='both')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Detached frozen SDL window validation requires Windows')
    if args.lg_firmware is None or args.ot_firmware is None:
        parser.error('Supply both external firmware paths or their environment variables')
    args.exe, args.output = args.exe.resolve(), args.output.resolve()
    firmware = {'lg-w5200': args.lg_firmware.resolve(), 'alcatel-ot715': args.ot_firmware.resolve()}
    args.output.mkdir(parents=True, exist_ok=True)
    hashes = {device: digest(path) for device, path in firmware.items()}
    report = {'executable': str(args.exe), 'executable_sha256': digest(args.exe),
              'firmware_sha256': hashes, 'launch_policy': 'CREATE_NO_WINDOW; owned-child HWND messages only', 'cases': []}
    started = time.monotonic()
    for device, path in firmware.items():
        for endpoint in ('socket', 'console') if args.endpoint == 'both' else (args.endpoint,):
            case = (socket_case if endpoint == 'socket' else console_case)(args, device, path, args.output / f'{device}-{endpoint}')
            report['cases'].append(case)
            print(json.dumps({key: case[key] for key in ('device', 'endpoint', 'passed', 'checks', 'errors')}), flush=True)
    report['firmware_unchanged'] = all(digest(path) == hashes[device] for device, path in firmware.items())
    report['executable_unchanged'] = digest(args.exe) == report['executable_sha256']
    report['seconds'] = time.monotonic() - started
    report['passed'] = all(case['passed'] for case in report['cases']) and report['firmware_unchanged'] and report['executable_unchanged']
    (args.output / 'validation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
