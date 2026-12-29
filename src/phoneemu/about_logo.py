"""The logo's LCD is a host-only animated scene."""

from functools import lru_cache
from io import BytesIO
from math import hypot, pi, sin, tau
from pathlib import Path
from time import monotonic_ns
import webbrowser

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .screen_palettes import palette_swatches, resolve_palette_id


BRANDING = Path(__file__).with_name('branding')
ARTWORK = (150, 101, 1103, 1137)  # Illustration and wordmark in the supplied artwork.
LCD = (345, 174, 602, 485)  # Bounds relative to the About crop.
GRID = (64, 78)
WATERLINE = 60
SUN_ZONE_RADIUS = 10
MOON_RADIUS = 7
FRAME_MS = 80
BIRD_FRAME_MS = 200
WATER_FRAME_MS = 100
BREACH_MS = 3200
BREACH_TRAVEL = 26
LANDING_MS = BREACH_MS * 84 // 100
WAKE_MS = 2200
EASTER_EGG = 'https://youtu.be/rsbzM18flUY'
ORIGINAL_COLORS = ((214, 253, 198), (126, 181, 120), (61, 103, 70), (5, 23, 19))
STARS = ((7, 18, 1), (14, 23, 3), (44, 17, 2), (54, 22, 3),
         (39, 26, 2), (59, 30, 1), (5, 37, 1), (19, 43, 2))


def _animation_time_ms():
    # Standalone phone windows can run without initializing SDL's timer.
    return monotonic_ns() // 1_000_000


def set_window_icon(pg):
    with Image.open(BRANDING / 'ogygia.ico') as icon:
        small = icon.ico.getimage((32, 32))
        pg.display.set_icon(pg.image.frombytes(small.tobytes(), small.size, 'RGBA'))


def _about_cutout(logo):
    red, green, blue = logo.split()
    brightness = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    outline = brightness.point(lambda level: 255 if level >= 48 else 0)
    alpha = Image.new('L', logo.size)
    draw = ImageDraw.Draw(alpha)
    # Follow the frame, the handset and ribbon, then the lower handset bezel.
    # Fill between the visible edges so the dark details inside them stay opaque.
    for left, top, right, bottom in ((150, 103, 1103, 685), (440, 685, 1080, 727), (440, 727, 800, 895)):
        for y in range(top, bottom):
            bounds = outline.crop((left, y, right, y + 1)).getbbox()
            if bounds is not None:
                draw.line((left + bounds[0], y, left + bounds[2] - 1, y), fill=255)
    alpha = alpha.filter(ImageFilter.GaussianBlur(0.65))
    lettering = brightness.crop((260, 896, 996, 1137))
    lettering = lettering.point(lambda level: max(0, min(255, (level - 34) * 255 // 60)))
    alpha.paste(lettering, (260, 896))
    logo.putalpha(alpha)
    return logo.crop(ARTWORK)


@lru_cache(maxsize=1)
def _artwork():
    with Image.open(BRANDING / 'ogygia-logo.png') as source:
        logo = _about_cutout(source.convert('RGB'))
    # Put the original bezel color behind the separate vector LCD.
    left, top, right, bottom = LCD
    ImageDraw.Draw(logo).rectangle((left, top, right - 1, bottom - 1), fill=(4, 12, 17, 255))
    return logo


@lru_cache(maxsize=1)
def _landscape_svg():
    return (BRANDING / 'about-landscape.svg').read_text(encoding='utf8')


def _render_landscape(pg, size, colors, *, night=False):
    def hex_color(rgb):
        return '#%02x%02x%02x' % rgb

    svg = _landscape_svg()
    for original, color in zip(ORIGINAL_COLORS, colors):
        svg = svg.replace(hex_color(original), hex_color(color))
    svg = svg.replace('#bcedb4', hex_color(colors[1] if night else colors[0]))
    return pg.image.load_sized_svg(BytesIO(svg.encode('utf8')), size)


@lru_cache(maxsize=1)
def _landscape_grid(pg):
    return _render_landscape(pg, GRID, ORIGINAL_COLORS)


class AboutLogo:
    def __init__(self, pg):
        self.pg = pg
        self.rect = None
        self._frame = None
        self._background_key = None
        self._landscape_key = None
        self.celestial = None
        self.breach = None
        self.wake = None

    def reset(self):
        self.rect = self.celestial = self.breach = self.wake = None

    def needs_redraw(self):
        return self.rect is not None and self._frame != _animation_time_ms() // FRAME_MS

    def fit(self, width, height):
        natural_width = ARTWORK[2] - ARTWORK[0]
        natural_height = ARTWORK[3] - ARTWORK[1]
        scale = min(width / natural_width, height / natural_height)
        return round(natural_width * scale), round(natural_height * scale)

    def _background(self, size):
        if size != self._background_key:
            artwork = _artwork().resize(size, Image.Resampling.LANCZOS)
            self._surface = self.pg.image.frombytes(artwork.tobytes(), size, 'RGBA')
            self._background_key = size
        return self._surface

    def _lcd_rect(self, rect):
        logo = _artwork()
        left, right = (round(coord * rect.width / logo.width) for coord in LCD[::2])
        top, bottom = (round(coord * rect.height / logo.height) for coord in LCD[1::2])
        return self.pg.Rect(rect.x + left, rect.y + top, right - left, bottom - top)

    def draw(self, screen, rect, palette):
        self.rect = rect
        if rect is None:
            return
        now = _animation_time_ms()
        palette = resolve_palette_id(palette)
        self._frame = now // FRAME_MS
        screen.blit(self._background(rect.size), rect)
        colors = palette_swatches(palette) if palette else ORIGINAL_COLORS
        light, mid, shade, ink = colors
        lcd = self._lcd_rect(rect)
        key = (lcd.size, palette)
        if key != self._landscape_key:
            self._landscape = _render_landscape(self.pg, lcd.size, colors, night=palette == 'one-day')
            self._landscape_key = key
        screen.blit(self._landscape, lcd)
        scene = self.pg.Surface(GRID, self.pg.SRCALPHA)
        if palette == 'one-day':
            self._draw_stars(scene, light, mid, shade)
        if self.celestial is not None:
            self._draw_celestial(scene, palette, light, mid, shade)
            self._draw_reflection(scene, light, mid, now // WATER_FRAME_MS)
        bird_frame = now // BIRD_FRAME_MS
        for index, (x, y) in enumerate(((14, 36), (27, 30))):
            phase = (bird_frame + index * 5) % 16
            wing = (4, 4, 4, 3, 2, 1, 1, 2, 3, 4, 5, 5, 4, 4, 4, 4)[phase]
            x += phase // 8
            self.pg.draw.lines(scene, ink, False, [(x - 6, y - wing), (x - 4, y - wing),
                               (x, y), (x + 4, y - wing), (x + 6, y - wing)], 2)
        self._advance_breach(now)
        if self.breach is not None:
            self._draw_breach(scene, now, light, mid, shade, ink)
        screen.blit(self.pg.transform.scale(scene, lcd.size), lcd)
        self._ripple_water(screen, lcd, now, light, mid)

    def click(self, pos, palette):
        if self.rect is None:
            return False
        palette = resolve_palette_id(palette)
        sun_is_up = palette != 'one-day' and self.celestial is not None
        area = self._lcd_rect(self.rect)
        if not area.collidepoint(pos):
            if sun_is_up:
                self.celestial = None
            return sun_is_up
        x = (pos[0] - area.x) * GRID[0] // area.width
        y = (pos[1] - area.y) * GRID[1] // area.height
        if sun_is_up and y < WATERLINE:
            sx, sy = self.celestial
            if (x - sx) ** 2 + (y - sy) ** 2 <= SUN_ZONE_RADIUS ** 2:
                return True
            self.celestial = None
        landscape_pixel = _landscape_grid(self.pg).get_at((x, y))
        if landscape_pixel.a < 128:
            return sun_is_up
        if self.celestial is not None and palette == 'one-day':
            mx, my = self.celestial
            if (x - mx) ** 2 + (y - my) ** 2 <= MOON_RADIUS ** 2:
                try:
                    webbrowser.open(EASTER_EGG, new=2)
                except (OSError, webbrowser.Error):
                    pass  # Leave About open if the host cannot launch a browser.
                return True
        if palette == 'one-day' and any((x - sx) ** 2 + (y - sy) ** 2 <= max(3, size) ** 2
                                        for sx, sy, size in STARS):
            self.celestial = (32, 13) if self.celestial is None else None
            return True
        if y >= WATERLINE:
            now = _animation_time_ms()
            self._advance_breach(now)
            if self.breach is None:
                self.breach = (min(22, max(11, x - 15)), now)
            return True
        if not sun_is_up and landscape_pixel.g >= ORIGINAL_COLORS[1][1]:
            # Keep the sun and moon between the status icons, above the birds' flight path.
            self.celestial = (min(34, max(27, x)), 13)
            return True
        return sun_is_up

    def _draw_stars(self, scene, light, mid, shade):
        for index, (x, y, size) in enumerate(STARS):
            phase = (self._frame + index * 7) % 24
            flashing = phase < 5
            color = light if flashing else mid
            if size > 1 or flashing:
                arm = size + (flashing and size > 1)
                self.pg.draw.line(scene, color, (x - arm, y), (x + arm, y))
                self.pg.draw.line(scene, color, (x, y - arm), (x, y + arm))
            if size == 3:
                self.pg.draw.line(scene, mid, (x - 2, y - 2), (x + 2, y + 2))
                self.pg.draw.line(scene, mid, (x - 2, y + 2), (x + 2, y - 2))
            scene.set_at((x, y), light if phase < 16 else shade)

    def _draw_celestial(self, scene, palette, light, mid, shade):
        draw = self.pg.draw
        x, y = self.celestial
        if palette == 'one-day':
            draw.circle(scene, shade, (x, y), MOON_RADIUS)
            draw.circle(scene, mid, (x, y), MOON_RADIUS - 1)
            draw.circle(scene, (0, 0, 0, 0), (x + 3, y - 1), MOON_RADIUS - 1)
            return
        draw.circle(scene, shade, (x, y), 5)
        draw.circle(scene, mid, (x, y), 4)
        draw.circle(scene, light, (x - 1, y - 1), 2)
        for dx, dy in ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)):
            distance = 7 if dx == 0 or dy == 0 else 5
            draw.line(scene, shade, (x + dx * distance, y + dy * distance),
                      (x + dx * (distance + 2), y + dy * (distance + 2)))

    def _draw_reflection(self, scene, light, mid, frame):
        x, _ = self.celestial
        ripples = _landscape_grid(self.pg)
        # Lighten the ripples where the reflection widens toward the foreground.
        for depth in range(1, 16):
            row = WATERLINE + depth
            width = 5 + 2 * depth // 3
            for offset in range(-width + 1, width):
                pixel = (x + offset, row)
                strength = min(224, 2 * (ORIGINAL_COLORS[0][1] - ripples.get_at(pixel).g))
                edge = min(4, width - abs(offset))
                scene.set_at(pixel, (*mid, strength * edge // 4))

        draw = self.pg.draw
        glint = tuple((channel + 255) // 2 for channel in light)
        for index, row in enumerate(range(WATERLINE + 2, WATERLINE + 16, 3)):
            phase = (frame + index * 3) % 10
            width = 4 + 2 * index
            crest = max(1, width - 2 - phase % 3)
            draw.line(scene, (*mid, 196), (x - width, row + 1), (x + width, row + 1))
            draw.line(scene, glint, (x - crest, row), (x + crest, row))
            if index:
                flank = x + (width if index % 2 else -width)
                draw.line(scene, glint, (flank - 1, row - 1), (flank + 1, row - 1))
                if phase in (1, 6):
                    draw.line(scene, glint, (flank, row - 2), (flank, row))

    def _ripple_water(self, screen, lcd, now, light, mid):
        # Shift the water and its glitter together after compositing the scene.
        # Leave the shoreline and the LCD's rounded edges in place.
        scale_x = lcd.width / GRID[0]
        scale_y = lcd.height / GRID[1]
        inset = max(1, round(6 * scale_x))
        first = WATERLINE + 1
        end = GRID[1] - 1
        water_top = round(first * scale_y)
        water_height = round(end * scale_y) - water_top
        area = self.pg.Rect(lcd.x, lcd.y + water_top, lcd.width, water_height)
        if not area.height or lcd.width <= 2 * inset or not screen.get_rect().contains(area):
            return
        water = screen.subsurface(area).copy()
        for row in range(first, end):
            depth = row - WATERLINE
            phase = (now // WATER_FRAME_MS - depth) % 24
            offset = round(scale_x * (1 + depth / 24) * sin(tau * phase / 24))
            y = round(row * scale_y)
            height = round((row + 1) * scale_y) - y
            if offset and height:
                source = self.pg.Rect(inset - offset, y - water_top, lcd.width - 2 * inset, height)
                screen.blit(water, (lcd.x + inset, lcd.y + y), source)

        if self.wake is not None:
            self._ripple_wake(screen.subsurface(area), (scale_x, scale_y), inset, now, light, mid)

    def _ripple_wake(self, water, scale, inset, now, light, mid):
        impact_x, started = self.wake
        progress = (now - started) / WAKE_MS
        if progress >= 1:
            self.wake = None
            return
        scale_x, scale_y = scale
        width, height = water.get_size()
        radius = 4 + 34 * progress ** 0.8
        fade = (1 - progress) ** 0.8
        stretch = 0.46  # Circles on the water look shorter in the direction of the shore.
        wave_width = 14
        glint = tuple((channel + 255) // 2 for channel in light)
        source = water.copy()
        left = max(inset, round((impact_x - radius) * scale_x))
        right = min(width - inset, round((impact_x + radius) * scale_x) + 1)
        for y in range(height):
            dy = (y / scale_y - 1) / stretch
            for x in range(left, right):
                dx = x / scale_x - impact_x
                distance = hypot(dx, dy)
                behind = radius - distance
                if not 0 < behind < wave_width:
                    continue
                # The widening wake moves the water and reflected highlights together.
                edge = min(1, (x - inset + 1) / (2 * scale_x), (width - inset - x) / (2 * scale_x))
                pulse = sin(tau * behind / 4.5) * fade * edge * min(1, behind, (wave_width - behind) / 3)
                displacement = 4 * pulse / max(1, distance)
                sx = max(0, min(width - 1, round(x - dx * displacement * scale_x)))
                sy = max(0, min(height - 1, round(y - dy * displacement * scale_y * stretch)))
                tint = glint if pulse > 0 else mid
                water.set_at((x, y), source.get_at((sx, sy)).lerp(tint, abs(pulse) * 0.8))

    def _advance_breach(self, now):
        if self.breach is None:
            return
        start_x, started = self.breach
        if now >= started + LANDING_MS:
            self.wake = (start_x + BREACH_TRAVEL, started + LANDING_MS)
        if now >= started + BREACH_MS:
            self.breach = None

    def _draw_breach(self, scene, now, light, mid, shade, ink):
        start_x, started = self.breach
        progress = (now - started) / BREACH_MS
        draw = self.pg.draw
        dolphin = self.pg.Surface((21, 15), self.pg.SRCALPHA)
        outline = [(0, 8), (3, 9), (5, 8), (9, 5), (11, 4), (10, 1), (14, 3), (15, 4),
                   (17, 5), (18, 7), (20, 8), (20, 9), (17, 9), (15, 10), (12, 13),
                   (10, 13), (11, 10), (7, 10), (5, 11), (3, 13), (3, 10)]
        draw.polygon(dolphin, shade, outline)
        draw.polygon(dolphin, ink, outline, 1)
        draw.lines(dolphin, mid, False, [(6, 9), (10, 8), (14, 8), (17, 7)])
        dolphin.set_at((16, 6), light)
        dolphin = self.pg.transform.rotate(dolphin, 48 - 96 * progress)
        center = (round(start_x + BREACH_TRAVEL * progress), round(WATERLINE + 8 - 32 * sin(pi * progress)))
        scene.set_clip(self.pg.Rect(0, 0, GRID[0], WATERLINE + 1))
        scene.blit(dolphin, dolphin.get_rect(center=center))
        scene.set_clip(None)
        # Spray at takeoff and re-entry, with a short arc for each particle.
        if progress < 0.3 or progress > 0.74:
            landing = progress > 0.74
            phase = (progress - 0.74) / 0.26 if landing else progress / 0.3
            x = start_x + BREACH_TRAVEL if landing else start_x
            for dx, height in ((-13, 4), (-9, 8), (-4, 12), (4, 11), (9, 8), (13, 4)):
                px, py = round(x + dx * phase), WATERLINE - round(height * sin(pi * phase))
                draw.line(scene, shade, (px, py), (px + 2, py + 1))
                draw.line(scene, light, (px, py), (px + 1, py))
            width = round(3 + 11 * phase)
            draw.line(scene, mid, (x - width, WATERLINE + 2), (x + width, WATERLINE + 2))
