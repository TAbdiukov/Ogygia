"""Host label smoothing preserves geometry, transparency and redraw behavior."""
import pytest

from phoneemu.host_font import HostFont


@pytest.fixture
def pg():
    import pygame
    pygame.font.init()
    return pygame


@pytest.mark.parametrize('size', [18, 20, 22])
@pytest.mark.parametrize('text', ['', ' ', 'Interface', 'gypq · …', 'With by Tim Abdiukov'])
@pytest.mark.parametrize('family', [None, 'consolas,couriernew,monospace'])
def test_font_preserves_measurement_and_actual_surface_dimensions(pg, size, text, family):
    filename = None if family is None else pg.font.match_font(family)
    original = pg.font.Font(filename, size)
    font = HostFont(pg, filename, size)
    assert font.size(text) == original.size(text)
    assert font.get_height() == original.get_height()
    assert font.get_linesize() == original.get_linesize()
    assert font.render(text, True, 'white').get_size() == original.render(text, True, 'white').get_size()


def test_smoothed_curves_have_transparent_background_and_blended_edges(pg):
    font = HostFont(pg, None, 18)
    image = font.render('Sounds · Interface', True, 'white')
    alpha = pg.image.tobytes(image, 'RGBA')[3::4]
    assert 0 in alpha and any(0 < value < 255 for value in alpha)
    original = pg.font.Font(None, 18).render('Sounds · Interface', True, 'white')
    assert pg.image.tobytes(image, 'RGBA') != pg.image.tobytes(original, 'RGBA')
    assert image.get_size() == original.get_size()


def test_cached_render_does_not_repeat_rasterization_or_share_mutable_surfaces(pg):
    font = HostFont(pg, None, 18)
    first = font.render('Interface', True, 'white')
    expected = pg.image.tobytes(first, 'RGBA')
    class NoRaster:
        def render(self, *args):
            pytest.fail('Static host label was rasterized again')
    font._font = font._large = NoRaster()
    first.fill('red')
    second = font.render('Interface', True, (255, 255, 255))
    assert first is not second and pg.image.tobytes(second, 'RGBA') == expected


def test_cache_is_bounded_and_keeps_recent_labels(pg):
    font = HostFont(pg, None, 18)
    font.render('Pinned label', True, 'white')
    for number in range(font.CACHE_ENTRIES + 3):
        font.render(str(number), True, 'white')
        font.render('Pinned label', True, 'white')
    assert len(font._cache) == font.CACHE_ENTRIES
    assert any(key[0] == 'Pinned label' for key in font._cache)
    assert not any(key[0] == '0' for key in font._cache)


def test_color_background_and_explicit_unaliased_render_remain_supported(pg):
    font = HostFont(pg, None, 18)
    image = font.render('AT', True, 'white', 'navy')
    assert image.get_at((0, 0))[:3] == pg.Color('navy')[:3]
    unaliased = font.render('AT', False, 'white')
    original = pg.font.Font(None, 18).render('AT', False, 'white')
    assert pg.image.tobytes(unaliased, 'RGBA') == pg.image.tobytes(original, 'RGBA')
