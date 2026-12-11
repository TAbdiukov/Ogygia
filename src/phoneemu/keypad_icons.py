"""Handset icons shared by the on-screen call and hang-up buttons."""
from functools import lru_cache


@lru_cache(maxsize=16)
def call_icon(pg, *, hang_up=False, size=26):
    if hang_up:
        color = (222, 91, 91)
        points = ((2, 15), (2, 12), (5, 9), (9, 7), (13, 6),
                  (17, 7), (21, 9), (24, 12), (24, 15), (20, 17),
                  (17, 16), (17, 13), (13, 12), (9, 13), (9, 16), (6, 17))
    else:
        color = (83, 194, 108)
        points = ((3, 1), (7, 1), (10, 6), (8, 9), (10, 12),
                  (13, 15), (16, 17), (19, 15), (23, 18), (23, 22),
                  (21, 24), (17, 23), (12, 20), (7, 15), (3, 10), (1, 5), (1, 3))
    extent = size * 4
    image = pg.Surface((extent, extent), pg.SRCALPHA)
    pg.draw.polygon(image, color, [(round(x * extent / 26), round(y * extent / 26))
                                   for x, y in points])
    return pg.transform.smoothscale(image, (size, size))
