"""Offline Living Eikons v1 reference path."""

import json
import math
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from .eikon import D30_CHARSET

BITS = np.array([[1, 8], [2, 16], [4, 32], [64, 128]], dtype=np.uint8)
SCREENS = ("fixed", "bayer", "blue")
RAMPS = {"ascii": " .:-=+*#%@", "d30": " " + D30_CHARSET}


def register(sub):
    p = sub.add_parser("scene", help="Compile a PNG or v1 plate into a UTF-8 frame")
    p.add_argument("source", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--proof", type=Path, help="Braille dot atlas PNG")
    p.add_argument("--data", type=Path, help="Cell masks and palette indices JSON")
    p.add_argument("--columns", type=int)
    p.add_argument("--screen", choices=SCREENS)
    p.add_argument("--format", choices=["braille", *RAMPS])
    p.add_argument("--seed", type=int)
    p.add_argument("--gamma", type=float)
    p.add_argument("--time", type=float, default=0)
    p.add_argument("--pose", nargs=2, type=float, default=(0, 0))
    p.add_argument("--state")


def check(condition, label):
    if not condition:
        raise ValueError("invalid " + label)


def linear(a):
    x = np.asarray(a, dtype=np.float32) / 255
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def render(rgb, columns, aspect, palette, screen, seed, gamma):
    h, w = rgb.shape[:2]
    rows = max(1, round(columns * aspect * h / w))
    check(1 <= columns <= 1024 and rows <= 1024 and rows * columns <= 131072, "grid")
    samples = np.stack(
        [
            np.asarray(
                Image.fromarray(c).resize((columns * 2, rows * 4), Image.Resampling.BOX)
            )
            for c in rgb.transpose(2, 0, 1)
        ],
        axis=-1,
    )
    tone = np.clip(samples @ np.array([0.2126, 0.7152, 0.0722]), 0, 1) ** gamma
    dots = tone >= threshold(screen, seed, tone.shape)
    cells = dots.reshape(rows, 4, columns, 2)
    mask = (cells * BITS[:, None, :]).sum((1, 3), dtype=np.uint8)
    colors = (samples * dots[..., None]).reshape(rows, 4, columns, 2, 3).sum(
        (1, 3)
    ) / np.maximum(1, cells.sum((1, 3)))[..., None]
    ink = np.zeros(mask.shape, dtype=np.uint8)
    best = np.full(mask.shape, np.inf)
    for i, color in enumerate(linear(palette)):
        dist = ((colors - color) ** 2).sum(-1)
        ink[dist < best] = i
        best = np.minimum(best, dist)
    return mask, ink, tone.reshape(rows, 4, columns, 2).mean((1, 3))


@lru_cache(maxsize=8)
def blue(seed):
    # Toroidal void-and-cluster ranking: relax a half-filled tile, then
    # erode clusters and fill voids independently from the relaxed seed.
    n = 32
    x = np.minimum(np.arange(n), n - np.arange(n)) ** 2
    kernel = np.exp(-(x[:, None] + x) / 4.5)

    def spot(i):
        return np.roll(kernel, divmod(int(i), n), (0, 1))

    active = np.random.default_rng(seed).permutation(n * n).reshape(n, n) < n * n // 2
    density = sum(spot(i) for i in np.flatnonzero(active))
    for _ in range(n * n):
        i = np.where(active, density, -np.inf).argmax()
        active.flat[i] = False
        density -= spot(i)
        j = np.where(active, np.inf, density).argmin()
        active.flat[j] = True
        density += spot(j)
        if i == j:
            break
    ranks = np.empty_like(density)
    for fill in (False, True):
        a = active.copy()
        d = density.copy()
        for k in range(n * n // 2):
            i = np.where(a == fill, np.inf, d if fill else -d).argmin()
            ranks.flat[i] = n * n // 2 + (k if fill else -k - 1)
            a.flat[i] = fill
            d += spot(i) * (1 if fill else -1)
    return (ranks + 0.5) / ranks.size


def threshold(screen, seed, shape):
    if screen == "fixed":
        return 0.5
    tile = (
        blue(seed)
        if screen == "blue"
        else (
            np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]])
            + 0.5
        )
        / 16
    )
    h, w = shape
    return tile[np.arange(h)[:, None] % len(tile), np.arange(w) % len(tile)]


def proof(mask, ink, palette):
    dots = (mask[:, None, :, None] & BITS[:, None, :]) != 0
    pixels = dots.reshape(mask.shape[0] * 4, -1).repeat(4, 0).repeat(4, 1)
    stencil = np.array([[0, 1, 0, 0], [1, 1, 1, 0], [0, 1, 0, 0], [0, 0, 0, 0]], bool)
    pixels &= np.tile(stencil, dots.reshape(mask.shape[0] * 4, -1).shape)
    return Image.fromarray(
        np.where(pixels[..., None], palette[ink].repeat(16, 0).repeat(8, 1), 0)
    )


def number(x, lo, hi):
    return type(x) in (float, int) and lo <= x <= hi


def validate(spec):
    check(
        isinstance(spec, dict)
        and type(spec.get("version")) is int
        and spec["version"] == 1,
        "plate version",
    )
    check(re.fullmatch("[a-zA-Z0-9_-]{1,80}", spec.get("id", "")), "id")
    size = spec.get("sourceSize")
    check(
        isinstance(size, list)
        and len(size) == 2
        and all(type(i) is int and 0 < i <= 8192 for i in size)
        and math.prod(size) <= 8388608,
        "sourceSize",
    )
    w, h = size
    region = [0, 0, w, h]
    for name in ("crop", "safe"):
        rect = spec.get(name, region)
        check(
            isinstance(rect, list)
            and len(rect) == 4
            and all(type(i) is int for i in rect),
            "rectangle",
        )
        x, y, cw, ch = rect
        u, v, r, b = region
        check(u <= x < x + cw <= u + r and v <= y < y + ch <= v + b, name)
        region = rect
    for key, lo, hi in [
        ("gamma", 0.05, 5),
        ("cellAspect", 0.1, 4),
        ("loop", 0.01, 3600),
    ]:
        check(number(spec.get(key, 1), lo, hi), key)
    check(
        spec.get("screen", "bayer") in SCREENS
        and spec.get("fallback", "braille") in ("braille", *RAMPS),
        "screen or fallback",
    )
    grids = spec.get("grids", [96])
    check(
        isinstance(grids, list)
        and 1 <= len(grids) <= 16
        and all(type(i) is int and 1 <= i <= 1024 for i in grids),
        "grids",
    )
    colors = spec.get("palette", ["#ffffff"])
    check(
        isinstance(colors, list)
        and 1 <= len(colors) <= 64
        and all(re.fullmatch("#[0-9a-fA-F]{6}", c) for c in colors),
        "palette",
    )
    states = spec.get("states", {"idle": 1})
    check(
        isinstance(states, dict)
        and states
        and all(k and number(v, 0, 4) for k, v in states.items()),
        "states",
    )
    check(isinstance(spec.get("credit", ""), str), "credit")
    layers = spec.get("layers")
    check(isinstance(layers, list) and 1 <= len(layers) <= 16, "layers")
    check(type(spec.get("seed", 0)) is int and 0 <= spec.get("seed", 0) < 2**32, "seed")


def load(source, time=0, pose=(0, 0), state=None):
    source = Path(source).resolve()
    root = source.parent
    check(math.isfinite(time) and all(number(i, -1, 1) for i in pose), "pose or time")
    if source.suffix.lower() == ".json":
        check(source.stat().st_size <= 65536, "manifest budget")
        spec = json.loads(source.read_text(encoding="utf8"))
    else:
        with Image.open(source, formats=["PNG"]) as im:
            size = list(im.size)
        spec = {
            "id": "still",
            "version": 1,
            "sourceSize": size,
            "layers": [{"rgba": source.name}],
        }
    validate(spec)
    states = spec.get("states", {"idle": 1})
    gain = states[state if state is not None else next(iter(states))]
    loop = spec.get("loop", 8)
    phase = math.sin(math.tau * ((time % loop) / loop))
    w, h = spec["sourceSize"]
    x, y, cw, ch = spec.get("crop", [0, 0, w, h])
    margin = min(x, y, w - x - cw, h - y - ch)
    canvas = np.zeros((ch, cw, 3), np.float32)
    budget = 64 << 20
    pixels = 64 << 20

    def asset(name, mode):
        nonlocal budget, pixels
        rel = Path(name)
        check(not rel.is_absolute() and ".." not in rel.parts, "relative path")
        path = (root / rel).resolve()
        check(path.is_relative_to(root) and path.is_file(), "asset")
        budget -= path.stat().st_size
        pixels -= w * h
        check(budget >= 0 and pixels >= 0, "asset budget")
        with Image.open(path, formats=["PNG"]) as im:
            check(
                im.size == (w, h) and not im.is_animated, "PNG dimensions or animation"
            )
            return np.asarray(im.convert(mode))

    for layer in spec["layers"]:
        check(isinstance(layer, dict) and "rgba" in layer, "layer")
        travel = layer.get("travel", 0)
        over = layer.get("overscan", 0)
        pivot = layer.get("pivot", [0.5, 0.5])
        check(number(over, 0, margin) and number(travel, 0, over), "overscan or travel")
        check(
            isinstance(pivot, list)
            and len(pivot) == 2
            and all(number(i, 0, 1) for i in pivot),
            "pivot",
        )
        idx = np.s_[y : y + ch, x : x + cw]
        if "depth" in layer:
            depth = asset(layer["depth"], "L")[idx].astype(np.float32) / 255
        else:
            depth = 1
        shift = pose[0] * depth
        if "displacement" in layer:
            shift = np.clip(
                shift
                + phase
                * asset(layer["displacement"], "L")[idx].astype(np.float32)
                / 255,
                -1,
                1,
            )
        if travel:
            yy, xx = np.ogrid[y : y + ch, x : x + cw]
            idx = (
                np.rint(yy - travel * pose[1] * depth).astype(int),
                np.rint(xx - travel * shift).astype(int),
            )
        rgba = asset(layer["rgba"], "RGBA")[idx]
        rgb = linear(rgba[..., :3])
        alpha = rgba[..., 3:].astype(np.float32) / 255

        def mask(key, layer=layer, idx=idx):
            return asset(layer[key], "L")[idx].astype(np.float32)[..., None] / 255

        if "alpha" in layer:
            alpha *= mask("alpha")
        if "normals" in layer:
            n = asset(layer["normals"], "RGB")[idx].astype(np.float32) / 127.5 - 1
            rgb *= np.clip(1 + 0.3 * (n[..., 0] * pose[0] + n[..., 1] * pose[1]), 0, 2)[
                ..., None
            ]
        if "emissive" in layer:
            rgb *= 1 + (0.5 + 0.5 * phase) * gain * mask("emissive")
        if "foil" in layer:
            stripe = np.exp(
                -100
                * (np.arange(cw) / cw - pivot[0] - 0.4 * pose[0] - 0.2 * phase) ** 2
            )
            rgb += mask("foil") * stripe[None, :, None] * gain
        canvas *= 1 - alpha
        canvas += rgb * alpha
    return spec, canvas


def export(a):
    spec, rgb = load(a.source, a.time, a.pose, a.state)
    palette = np.array(
        [list(bytes.fromhex(c[1:])) for c in spec.get("palette", ["#ffffff"])], np.uint8
    )
    columns = a.columns if a.columns is not None else spec.get("grids", [96])[0]
    screen = a.screen or spec.get("screen", "bayer")
    seed = spec.get("seed", 0) if a.seed is None else a.seed
    gamma = spec.get("gamma", 1) if a.gamma is None else a.gamma
    check(number(gamma, 0.05, 5), "gamma")
    check(0 <= seed < 2**32, "seed")
    mask, ink, tone = render(
        rgb,
        columns,
        spec.get("cellAspect", 0.5),
        palette,
        screen,
        seed,
        gamma,
    )
    fmt = a.format or spec.get("fallback", "braille")
    if fmt == "braille":
        lines = ["".join(chr(0x2800 + int(x)) for x in row) for row in mask]
    else:
        ramp = RAMPS[fmt]
        lines = [
            "".join(ramp[x] for x in row)
            for row in np.rint(tone * (len(ramp) - 1)).astype(int)
        ]
    a.out.write_text("\n".join(lines) + "\n", encoding="utf8")
    if a.proof:
        proof(mask, ink, palette).save(a.proof, "PNG")
    data = {
        "version": 1,
        "columns": columns,
        "rows": len(lines),
        "screen": screen,
        "seed": seed,
        "gamma": gamma,
        "format": fmt,
        "palette": palette.tolist(),
        "occupied": sum(
            not ch.isspace() and ch != "\u2800" for row in lines for ch in row
        ),
        "mask_occupied": int(np.count_nonzero(mask)),
    }
    if a.data:
        a.data.write_text(
            json.dumps(dict(data, mask=mask.tolist(), ink=ink.tolist())),
            encoding="utf8",
        )
    print(json.dumps(data))
