"""Cut the panels' textures from flat views of a reference model (maps.npz), in the game's palette."""
import model
import numpy as np
from scipy import ndimage

R, FINE = 2, 6                                 # map pixels per unit, samples per texel
VIEWS = {"side": (2, 1, -600, 300), "top": (0, 2, -10, 600), "front": (0, 1, -10, 300), "rear": (0, 1, -10, 300)}


def view_of(name, p):
    n = np.abs(np.cross(p[1] - p[0], p[-1] - p[0]))
    mid = p.mean(0)
    if name[0] == "b" and mid[1] > 222 and -330 < mid[2] < -80 and mid[0] > 124 or name in ("gl02", "gl03"):
        return "side"                               # the vents beside the cabin
    if name[0] == "d" and mid[1] > 95 and mid[2] > 0:
        return "top"                                # the slope the badge is on
    k = (n * (1, 1.15, 1)).argmax()
    return ("side", "top", "front" if p[:, 2].mean() > 0 else "rear")[k]


def points(p, n):
    u, v = np.meshgrid((np.arange(n) + .5) / n, 1 - (np.arange(n) + .5) / n)
    u, v = u[..., None], v[..., None]
    if len(p) == 3:                                 # point 2 twice: the lower right half of the texture
        return p[0] + u * (p[1] - p[0]) + np.minimum(v, u) * (p[2] - p[1])
    low = p[0] + u * (p[1] - p[0]) + v * (p[2] - p[1])
    return np.where(u >= v, low, p[0] + v * (p[3] - p[0]) + u * (p[2] - p[3]))


def to_palette(rgb, paint, palette):
    pal = palette.astype(int)
    r, g, b = pal.T
    green = (r < 12) & (b < 12) & (g >= 128)
    other = ~((g > r + 8) & (g > b + 8))
    out = np.zeros(paint.shape, np.uint8)
    for mask, ok in ((paint, green), (~paint, other)):
        ids = np.flatnonzero(ok)
        d = ((rgb[mask][:, None] - pal[ids][None]) ** 2).sum(-1)
        out[mask] = ids[d.argmin(-1)]
    return out


def panels(faces, maps, palette):
    out = {}
    for name, p in faces.items():
        if name in ("body", "blac", "dark", "stee", "shad", "wing", "exha") or name[:2] == "gl" and name not in ("gl02", "gl03"):
            continue
        n = 32
        view = view_of(name, p)
        ax, up, left, top = VIEWS[view]
        img = maps[view].astype(float)                       # r, g, b, is paint
        q = points(p, n * FINE)
        c = np.clip((q[..., ax] - left) * R, 0, img.shape[1] - 1).astype(int)
        r = np.clip((top - q[..., up]) * R, 0, img.shape[0] - 1).astype(int)
        s = img[r, c].reshape(n, FINE, n, FINE, 4).swapaxes(1, 2).reshape(n, n, -1, 4)
        cover = s[..., 3].mean(-1)
        paint = cover > .5
        g = (np.where(s[..., 3] > 0, s[..., 1], 20)).mean(-1)
        w = (s[..., 3] == 0)[..., None]
        rgb = (s[..., :3] * w).sum(2) / np.maximum(w.sum(2), 1)
        if name in ("gl02", "gl03"):                         # side windows: darker towards the bottom
            rgb *= np.linspace(.9, .2, n)[:, None, None]
        rgb[paint] = np.stack([g * 0, np.maximum(g, 132), g * 0], -1)[paint]
        out[name] = to_palette(rgb, paint, palette)
        if view == "rear":
            red = ~paint & (rgb[..., 0] > 1.7 * rgb[..., 2]) & (rgb[..., 0] > 60)
            wide = red.sum(1)
            red[wide < ndimage.maximum_filter1d(wide, 5) / 2] = False           # the gap between two blocks
            blocks, count = ndimage.label(red)
            for block in range(1, count + 1):
                if np.ptp(np.nonzero(blocks == block), 1).min() > 1:
                    red |= model.outline(blocks == block)
            fringe = ~paint & ~red & (rgb[..., 0] > 1.15 * rgb[..., 2])         # pinkish pixels round a light
            rgb[fringe] = rgb[fringe][:, 1:].mean(-1, keepdims=True)
            off, lit = model.lamp(rgb, red)
            out[name] = to_palette(off, paint, palette)
            if name in ("l000", "l001"):
                out["l1" + name[2:]] = to_palette(lit, paint, palette)

    def flat(rgb, n=8, paint=False):
        return to_palette(np.full((n, n, 3), rgb, float), np.full((n, n), paint), palette)
    out |= {"body": flat((0, 214, 0), paint=True), "blac": flat((8, 8, 8)), "dark": flat((26, 26, 26)), "stee": flat((120, 120, 120)),
            "wing": flat((0, 214, 0), paint=True), "shad": flat((0, 150, 0), paint=True)}
    x, y = np.meshgrid(np.arange(32) + .5, np.arange(32) + .5)          # grille: two slots with a bar between them
    bar = np.abs(y - 16) < 1.7
    bar |= (x < 4) & (np.hypot((x - 4) / 4, (np.abs(y - 16) - 8.5) / 7) > 1)      # rounded outer ends
    out["gril"] = to_palette(np.where(bar[..., None], (0, 176, 0), (12, 12, 12)), bar, palette)
    y, x = np.mgrid[:32, :32] - 15.5                                    # exhaust: a bright lip round a dark pipe
    d = np.hypot(x, y) / 15.5
    lip = 120 + 70 * np.clip(-y / 15.5, -.6, 1)
    out["exha"] = to_palette(np.where(d > 1, 8, np.where(d > .84, lip, 8 + 34 * np.clip(y / 15.5, 0, 1)))[..., None] * np.ones(3),
                             np.zeros((32, 32), bool), palette)
    # glass: grey at the top to black at the bottom, like the other cars'. All grey looks foggy under the reflections
    for name in ("gl00", "gl01", "gl04"):
        q = points(faces[name], 32)
        low = 224 if name == "gl04" else 188
        a = 2 + 60 * np.clip((q[..., 1] - low - 12) / (258 - low), 0, 1) ** 1.6
        a = a + 10 * np.exp(-((q[..., 0] * .5 + q[..., 2] * .35 + q[..., 1] * .2 - 95) / 14) ** 2) * (name in ("gl00",))
        out[name] = to_palette(np.stack([a, a * 1.02, a * 1.1], -1), np.zeros((32, 32), bool), palette)
    return out
