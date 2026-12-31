"""Host audio monitor for the virtual W5200 CSD bearer."""

from math import sin, tau
from time import monotonic

from phoneemu.audio.codecs import _pcm_bytes, fade_pcm_edges, synthesize_tone


_CONNECT = 'dialup-connect'
_SEND = 'dialup-send'
_RECEIVE = 'dialup-receive'
_PACKET_TONES = {_SEND: (1200, 2200), _RECEIVE: (1300, 2100)}
_BAUD = 1200
_MAX_PACKET_BYTES = 16
_BURST_INTERVAL = 0.16


def _packet_pcm(data, frequencies, rate, gain):
    """Render a short prefix as phase-continuous FSK with start and stop bits."""
    amplitude = 32767 * gain
    steps = tuple(tau * frequency / rate for frequency in frequencies)
    samples = []
    frame = symbol = 0
    phase = 0.0
    for octet in b'\x55\x55' + data[:_MAX_PACKET_BYTES]:
        word = (octet << 1) | (1 << 9)
        for bit in range(10):
            symbol += 1
            end = round(symbol * rate / _BAUD)
            step = steps[(word >> bit) & 1]
            for _ in range(end - frame):
                samples.append(round(amplitude * sin(phase)))
                phase += step
            frame = end
    return fade_pcm_edges(_pcm_bytes(samples), rate)


class DialupAudio:
    def __init__(self, audio):
        self.audio = audio
        self.next_burst = {}

    def connect(self):
        if self.audio.monitor_available:
            rate = self.audio.sample_rate
            gain = self.audio.config['volume'] * 0.45
            pcm = (synthesize_tone((1300,), 100, rate, gain)
                   + bytes(2 * round(rate * 0.025))
                   + synthesize_tone((2100,), 160, rate, gain))
            self.audio.play_monitor_pcm(pcm, channel=_CONNECT)

    def transmit(self, data):
        self._packet(_SEND, data)

    def receive(self, data):
        self._packet(_RECEIVE, data)

    def _packet(self, channel, data):
        if not self.audio.monitor_available:
            return
        now = monotonic()
        if now < self.next_burst.get(channel, 0):
            return
        self.next_burst[channel] = now + _BURST_INTERVAL
        gain = self.audio.config['volume'] * 0.35
        pcm = _packet_pcm(data, _PACKET_TONES[channel], self.audio.sample_rate, gain)
        self.audio.play_monitor_pcm(pcm, channel=channel)

    def stop(self):
        if not self.audio.closed:
            for channel in (_CONNECT, _SEND, _RECEIVE):
                self.audio.stop(channel)
        self.next_burst.clear()
