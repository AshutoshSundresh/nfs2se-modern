"""Cut the Vector M12's panel textures from pictures of the whole car.

assets/m12_*.png show it from five directions at one pixel per unit. Every texel is read at the place its
panel has on the car, so a line that crosses panels meets at the seam. Green is the paint: the game recolours it.
"""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

import model

SIZE, FINE = 32, 6              # texels per side, samples per texel
PANELS = {                      # picture: textures, the axes across and up, and what its top left corner shows
    "side": (("f001", "f023", "f025", "f026", "f028", "f029", "f031", "h024", "h027",
              "e700", "e708", "e702", "e703", "e704", "e705", "e706"), 2, 1, -640, 300),
    "top": (("b005", "b006", "b009", "b027", "b028"), 0, 2, -290, 640),
    "front": (("b002", "b003", "b032", "b033", "d020", "d021", "d022", "d023"), 0, 1, -290, 300),
    "rear": (("a013", "a014", "l000", "l001", "e025", "e030", "e031", "e032", "e033", "e035", "e036", "e037", "e038",
              "e039", "e400", "e402", "e403", "e404", "e405", "e500", "e502", "e503", "e504", "e505", "e506",
              "e600", "e608", "e602", "e603", "e604", "e605", "e606"), 0, 1, -290, 300),
    "deck": (("a008", "a017", "e034"), 0, 2, -290, -90),
}


def measured(points):
    """Undo model.place() for an array of points."""
    x, y, z = np.moveaxis(points, -1, 0)
    z = np.interp(z + 10, (-612, model.REAR_AXLE, model.FRONT_AXLE, 612), (-612, -384, 351, 612))
    return np.abs(x), y + 145, z


def samples(corners, size):
    """Points of a face, for a texture whose top row is the edge from point 3 to point 2."""
    n = size * FINE
    u, v = np.meshgrid((np.arange(n) + .5) / n, 1 - (np.arange(n) + .5) / n)
    u, v = u[..., None], v[..., None]
    p0, p1, p2, p3 = np.array(corners, float)
    lower = p0 + u * (p1 - p0) + v * (p2 - p1)
    if np.allclose(p2, p3):
        return lower
    return np.where(u >= v, lower, p0 + v * (p3 - p0) + u * (p2 - p3))


def panels(geo, palette):
    """Palette indices of every panel texture, by name."""
    palette = palette.astype(int)
    r, g, b = palette.T
    greenish = (g > r + 8) & (g > b + 8)
    usable = np.flatnonzero(~greenish | ((r < 12) & (b < 12) & (g >= 128)))     # the game leaves darker greens green
    faces = {}
    for _, v, f in model.read(geo)[1][:12]:
        for flags, points, name in f:
            if not flags & model.MIRRORED:
                faces.setdefault(name, [v[i] for i in points])
    out = {}
    for picture, (names, across, up, left, top) in PANELS.items():
        image = np.asarray(Image.open(Path(__file__).parent / f"assets/m12_{picture}.png").convert("RGB")).astype(float)
        for name in names:
            size = 16 if name[:2] in ("e6", "e7") else SIZE       # narrow panels at the corners of the tail
            at = measured(samples(faces[name], size))
            column = np.clip(at[across] - left, 0, image.shape[1] - 1).astype(int)
            row = np.clip(top - at[up], 0, image.shape[0] - 1).astype(int)
            fine = image[row, column].reshape(size, FINE, size, FINE, 3).swapaxes(1, 2).reshape(size, size, -1, 3)
            # lamps and badges do not blend with the paint around them, which would give a third colour
            lamp = (fine.max(-1) > 60) & (fine[..., 1] < 1.8 * fine[..., [0, 2]].max(-1))
            mostly = lamp.mean(-1) > .4
            weight = (lamp == mostly[..., None])[..., None]
            rgb = (fine * weight).sum(2) / weight.sum(2)
            looks = {name: rgb}
            if name[0] == "l":                      # the same lamp with the brakes on
                lit = (rgb[..., 0] > 1.6 * rgb[..., 2]) & (rgb[..., 0] > 45)
                lit = ndimage.median_filter(lit, 3)
                lit[lit.sum(1) < lit.sum(1).max() / 2] = False
                looks[name], looks["l1" + name[2:]] = model.lamp(rgb, model.outline(lit))
            for look, colours in looks.items():
                distance = ((colours[:, :, None] - palette[usable]) ** 2).sum(-1)
                distance += 1e6 * (mostly[..., None] & greenish[usable])
                out[look] = usable[distance.argmin(-1)].astype(np.uint8)
    return out
