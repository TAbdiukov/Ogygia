"""Smooth host labels without filtering firmware LCD pixels or changing layout."""
from collections import OrderedDict


class HostFont:
    """Render at twice the resolution, retaining the original font metrics.

    SDL's small hinted default glyphs have coarse curves even with antialiasing
    enabled. Only host text is supersampled. The cache bounds repeated redraw
    work; callers receive independent surfaces, just as with pygame.font.Font.
    """
    CACHE_ENTRIES = 128

    def __init__(self, pygame, filename, size):
        self.pg = pygame
        self._font = pygame.font.Font(filename, size)
        self._large = pygame.font.Font(filename, size * 2)
        self._cache = OrderedDict()

    def size(self, text):
        return self._font.size(text)

    def get_height(self):
        return self._font.get_height()

    def get_linesize(self):
        return self._font.get_linesize()

    def render(self, text, antialias, color, background=None):
        if not antialias:
            return self._font.render(text, False, color, background)
        foreground = tuple(self.pg.Color(color))
        backdrop = None if background is None else tuple(self.pg.Color(background))
        key = text, foreground, backdrop
        cached = self._cache.get(key)
        if cached is None:
            baseline = self._font.render(text, True, foreground, backdrop)
            width, height = baseline.get_size()
            # Font.size(text)'s height can differ from the rendered surface's
            # height. Preserve the latter, including empty text and descenders.
            if width and height:
                large = self._large.render(text, True, foreground)
                cached = self.pg.transform.smoothscale(large, (width, height))
                if backdrop is not None:
                    # Composite after filtering: opaque font renders can be
                    # palettized, and scaling RGB can darken flat backgrounds.
                    opaque = self.pg.Surface((width, height), depth=32)
                    opaque.fill(backdrop)
                    opaque.blit(cached, (0, 0))
                    cached = opaque
            else:
                cached = baseline
            self._cache[key] = cached
            if len(self._cache) > self.CACHE_ENTRIES:
                self._cache.popitem(last=False)
        else:
            self._cache.move_to_end(key)
        return cached.copy()


def wrap_lines(font, text, width):
    """Wrap host copy at word boundaries using the displayed font."""
    lines = []
    line = ''
    for word in text.split():
        candidate = f'{line} {word}' if line else word
        if line and font.size(candidate)[0] > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    lines.append(line)
    return lines
