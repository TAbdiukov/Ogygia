"""Byte-only TCP client for any emulator AT channel.

Start the emulator with --at-socket wired=127.0.0.1:7150, then run:
    python examples/at-client.py 7150

Type a line such as AT and press Enter. Lines are sent with one carriage return;
received bytes are written verbatim. Ctrl+C exits. After emulator reset/load or
a disconnect, reopen the emulator endpoint, then rerun this client. This client does not interpret AT
commands or manufacture phone responses.
"""
import argparse
import socket
import sys
import threading


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', type=int, help='Emulator localhost TCP port')
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('Port must be from 1 to 65535')
    try:
        connection = socket.create_connection(('127.0.0.1', args.port), timeout=5)
    except OSError as error:
        parser.exit(1, f'Cannot connect to the emulator: {error}\n')
    connection.settimeout(None)
    connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    finished = threading.Event()

    def receive():
        try:
            while not finished.is_set():
                data = connection.recv(4096)
                if not data:
                    break
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()
        except OSError as error:
            if not finished.is_set():
                print(f'Connection ended: {error}', file=sys.stderr)
        finally:
            if not finished.is_set():
                print('Disconnected. Press Ctrl+C, then rerun to reconnect.', file=sys.stderr)
            finished.set()

    receiver = threading.Thread(target=receive, daemon=True)
    receiver.start()
    print(f'Connected to 127.0.0.1:{args.port}. Enter sends a line; Ctrl+C exits.',
          file=sys.stderr)
    try:
        while not finished.is_set():
            line = sys.stdin.buffer.readline()
            if not line or finished.is_set():
                break
            connection.sendall(line.rstrip(b'\r\n') + b'\r')
    except KeyboardInterrupt:
        pass
    except OSError as error:
        print(f'Connection ended: {error}', file=sys.stderr)
    finally:
        finished.set()
        try:
            connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        connection.close()
        receiver.join(timeout=1)


if __name__ == '__main__':
    main()
