"""Procedural host startup artwork; never a guest framebuffer or boot claim."""
from math import cos, sin, pi
from time import monotonic


class StartupSplash:
    """A 128-square LG monogram unfolds into eight mirrored radial copies.

    Host time drives only artwork. Firmware execution can preempt any animation
    phase immediately; no minimum splash duration or guest state is involved.
    """
    FPS = 30
    SIZE = 128
    BACKGROUND = (13, 18, 27)
    # Simple vector letters centered around the origin, in logical pixels.
    LETTERS = (
        ((-18, -12), (-18, 12), (-7, 12)),
        ((16, -9), (12, -12), (4, -12), (-2, -7), (-3, 0),
         (-1, 7), (5, 12), (13, 11), (17, 7), (17, 1), (9, 1)),
    )

    def __init__(self, pygame, clock=None):
        self.pg = pygame
        self.clock = clock or monotonic
        self.started = self.clock()
        self.font = pygame.font.Font(None, 14)
        self.small = pygame.font.Font(None, 10)
        self._cached_index = None
        self._cached_surface = None

    def frame_index(self):
        return max(0, int((self.clock() - self.started) * self.FPS))

    def render(self, index):
        if index == self._cached_index:
            return self._cached_surface
        pg = self.pg
        supersample = 3
        canvas = pg.Surface((self.SIZE * supersample,) * 2)
        canvas.fill(self.BACKGROUND)
        seconds = index / self.FPS
        morph = (0.5 - 0.5 * cos(2 * pi * seconds / 5.6)) ** 1.35
        angle = seconds * 0.20
        center = (64, 53)

        def points(path):
            return [(round(x * supersample), round(y * supersample)) for x, y in path]

        def color(rgb, intensity=1):
            return tuple(round(b + (c - b) * intensity) for b, c in zip(self.BACKGROUND, rgb))

        def line(path, rgb, width=1, closed=False):
            pg.draw.lines(canvas, rgb, closed, points(path), max(1, round(width * supersample)))

        def transformed(path, rotation=0, scale=1, radial=0, mirror=1):
            c, s = cos(rotation), sin(rotation)
            return [(center[0] + (x * mirror * scale + radial) * c - y * scale * s,
                     center[1] + (x * mirror * scale + radial) * s + y * scale * c)
                    for x, y in path]

        # The circle itself opens into a radial contour as the letters unfold.
        contour = []
        for n in range(160):
            theta = n * 2 * pi / 160
            radius = 31 + 7 * morph * cos(8 * (theta - angle))
            contour.append((center[0] + radius * cos(theta), center[1] + radius * sin(theta)))
        line(contour, color((209, 53, 99), 0.88), 1.15, closed=True)
        for sector in range(8):
            rotation = angle + sector * pi / 4
            mirror = -1 if sector % 2 else 1
            tint = (249, 119, 150) if sector % 2 else (180, 41, 83)
            for path in self.LETTERS:
                line(transformed(path, rotation, 0.22 + 0.24 * morph,
                                 31 * morph, mirror), color(tint, morph * 0.82), 1.0)
            radius = 44 + 2 * sin(seconds + sector * pi / 4)
            point = points([(center[0] + radius * cos(rotation), center[1] + radius * sin(rotation))])[0]
            pg.draw.circle(canvas, color((247, 171, 194), 0.22 + morph * 0.48), point, supersample)

        for path in self.LETTERS:
            line(transformed(path, rotation=0.10 * sin(seconds) * morph,
                             scale=1 - 0.30 * morph), color((250, 237, 243), 1 - 0.70 * morph), 2.6 - morph)
        surface = pg.transform.smoothscale(canvas, (self.SIZE, self.SIZE))
        label = self.font.render("W5200", True, (222, 225, 233))
        surface.blit(label, label.get_rect(center=(64, 108)))
        caption = self.small.render("STARTING", True, (120, 132, 152))
        surface.blit(caption, caption.get_rect(center=(64, 119)))
        self._cached_index, self._cached_surface = index, surface
        return surface
