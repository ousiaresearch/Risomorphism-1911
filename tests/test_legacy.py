import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from ascii_pipeline.cli import main
from ascii_pipeline.diagnostics import diagnose_path, parse_eikon_text

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "tests/legacy.json"


def record(path):
    d = diagnose_path(path)
    return {k: d[k] for k in ("dimensions", "verdict", "frames")}


def collect(tmp_path):
    owl = ROOT / "examples/animated-eikon/owl-animated.eikon"
    result = {
        "owl": dict(
            record(owl),
            rows_sha256=[
                hashlib.sha256("\n".join(f.lines).encode()).hexdigest()
                for f in parse_eikon_text(owl.read_text(encoding="utf8"))
            ],
        )
    }
    gradient = Image.frombytes("L", (256, 128), bytes(range(256)) * 128)
    contour = Image.new("L", gradient.size)
    ImageDraw.Draw(contour).ellipse((7, 8, 245, 109), outline=255)
    for name, img, preset in [
        ("gradient", gradient, "braille-detail"),
        ("contour", contour, "stroke-clarity"),
        (
            "portrait",
            Image.open(
                ROOT / "examples/portrait/preset-renders/fullsize-braille-detail.png"
            ),
            "d30-dense",
        ),
        ("blank", Image.new("L", gradient.size), "braille-detail"),
    ]:
        src = tmp_path / "in.png"
        img.save(src)
        out = tmp_path / "out.txt"
        with patch.object(
            sys,
            "argv",
            [
                "ascii-pipeline",
                "render-image",
                "--input",
                str(src),
                "--out",
                str(out),
                "--preset",
                preset,
            ],
        ):
            main()
        result[name] = dict(
            record(out), rows=out.read_text(encoding="utf8").splitlines()
        )
    return result


def test_legacy(tmp_path):
    assert collect(tmp_path) == json.loads(GOLD.read_text(encoding="utf8"))
