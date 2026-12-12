"""On-demand native LCD previews for firmware selection."""
from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from PIL import Image

from .device_definition import load_device_entrypoint, select_firmware_device
from .errors import Trap


@dataclass(frozen=True)
class FirmwarePreview:
    device_id: str
    image: Image.Image
    palette_affected: bool


def capture_firmware_preview(firmware: str | Path, *, device_id: str | None = None,
                             timeout: float = 180,
                             cancelled: Callable[[], bool] | None = None) -> FirmwarePreview | None:
    """Boot a disposable, silent phone and return its first suitable native image.

    Images are in native LCD orientation with no host palette applied. The flag
    tells the caller whether it can tint the image. A timeout, cancellation, or
    normal stop before a suitable frame returns None. Invalid inputs and guest
    diagnostics before a frame raise their usual errors. Timeouts and cancellation
    are checked between native execution slices. UI callers should use a worker.
    """
    if type(timeout) not in (int, float) or not isfinite(timeout) or timeout <= 0:
        raise ValueError('Preview timeout must be a finite positive number of seconds')
    if cancelled is not None and not callable(cancelled):
        raise ValueError('Preview cancellation must be a callable')
    deadline = monotonic() + timeout
    if cancelled is not None and cancelled():
        return None

    firmware = Path(firmware).expanduser().resolve(strict=True)
    selected, _ = select_firmware_device(firmware, device_id)
    capture = _PreviewCapture(selected, deadline, cancelled)
    if not capture.stopped():
        adapter = load_device_entrypoint(selected, 'firmware_preview')
        with TemporaryDirectory(prefix='ogygia-preview-') as output:
            adapter(firmware, Path(output), capture)
    if cancelled is not None and cancelled():
        return None
    return capture.preview


class _PreviewCapture:
    """Keep only the accepted image while a model runs its native boot."""

    def __init__(self, device_id, deadline, cancelled):
        self.device_id = device_id
        self.deadline = deadline
        self.cancelled = cancelled
        self.preview = None

    def stopped(self):
        return (self.preview is not None or monotonic() >= self.deadline
                or self.cancelled is not None and self.cancelled())

    def watch_display(self, display, *, minimum_detail=0):
        """Observe main LCD publications from the shared framebuffer display."""
        def on_capture(category, event, **fields):
            if (category == 'lcd' and event == 'frame' and fields['changed']
                    and fields['display'] == 'main'):
                self.offer(display.frames['main'].image,
                           palette_affected=display.screen().format.is_monochrome,
                           minimum_detail=minimum_detail)
        display.trace = on_capture

    def offer(self, image, *, palette_affected, minimum_detail=0):
        if self.stopped():
            return
        extrema = image.getextrema()
        bands = (extrema,) if image.mode == 'L' else extrema
        if not any(low != high for low, high in bands):
            return
        if minimum_detail and image.width * image.height - max(image.histogram()) < minimum_detail:
            return
        self.preview = FirmwarePreview(self.device_id, image.copy(), palette_affected)

    def run(self, step):
        while not self.stopped():
            try:
                result = step()
            except Trap:
                if self.preview is None:
                    raise
                break  # The disposable boot trapped after publishing a valid LCD frame.
            if result != 'budget_exhausted':
                break
