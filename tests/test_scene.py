import json
import sys

import numpy as np
import pytest
from PIL import Image

from ascii_pipeline.cli import main


@pytest.mark.parametrize("screen", ["blue", "bayer", "fixed"])
@pytest.mark.parametrize("fmt", ["braille", "ascii", "d30"])
def test_occupied(tmp_path, monkeypatch, capsys, screen, fmt):
    src = tmp_path / "gradient.png"
    Image.fromarray(np.tile(np.arange(256, dtype="uint8"), (32, 1))).save(src)
    out = tmp_path / "frame.txt"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "ascii-pipeline",
            "scene",
            str(src),
            "--screen",
            screen,
            "--format",
            fmt,
            "--out",
            str(out),
        ],
    )
    main()
    assert json.loads(capsys.readouterr().out)["occupied"] == sum(
        not ch.isspace() and ch != "\u2800" for ch in out.read_text(encoding="utf8")
    )


def test_masks(tmp_path, monkeypatch):
    a = np.arange(256)[:, None, None] & np.array([[1, 8], [2, 16], [4, 32], [64, 128]])
    src = tmp_path / "a.png"
    Image.fromarray((a > 0).astype("uint8").reshape(1024, 2) * 255).save(src)
    out = tmp_path / "a.txt"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "ascii-pipeline",
            "scene",
            str(src),
            "--columns",
            "1",
            "--out",
            str(out),
            "--screen",
            "fixed",
            "--proof",
            str(tmp_path / "p.png"),
            "--data",
            str(tmp_path / "d.json"),
        ],
    )
    main()
    assert out.read_text(encoding="utf8").splitlines() == [
        chr(0x2800 + i) for i in range(256)
    ]
    assert Image.open(tmp_path / "p.png").size == (8, 4096)
    assert json.loads((tmp_path / "d.json").read_text())["mask"] == [
        [i] for i in range(256)
    ]


def test_screens():
    from ascii_pipeline.scene import threshold

    a = threshold("blue", 3, (64, 64))
    assert not np.array_equal(a, threshold("blue", 4, (64, 64)))
    assert np.array_equal(a, threshold("blue", 3, (64, 64)))
    assert len(np.unique(threshold("bayer", 3, (4, 4)))) == 16


def test_alpha(tmp_path):
    from ascii_pipeline.scene import load

    p = tmp_path / "a.png"
    Image.new("RGBA", (4, 4), (255, 255, 255, 0)).save(p)
    assert not load(p)[1].any()


def test_plate(tmp_path):
    from ascii_pipeline.scene import load

    p = tmp_path / "plate.json"
    Image.new("RGB", (12, 12), "gray").save(tmp_path / "a.png")
    m = np.zeros((12, 12), np.uint8)
    m[4:8, 4:8] = 255
    Image.fromarray(m).save(tmp_path / "m.png")
    spec = {
        "version": 1,
        "id": "test",
        "sourceSize": [12, 12],
        "crop": [2, 2, 8, 8],
        "layers": [{"rgba": "a.png", "emissive": "m.png", "travel": 2, "overscan": 2}],
    }
    p.write_text(json.dumps(spec))
    a = load(p)[1]
    b = load(p, 2)[1]
    assert np.array_equal(a, load(p, 8)[1])
    assert (a != b).any(2).sum() == 16
    for x in [-1, 1]:
        for y in [-1, 1]:
            assert load(p, 0, (x, y))[1].min() > 0
    for change in [
        {"version": 2},
        {"gamma": float("nan")},
        {"sourceSize": [15, 15]},
        {"crop": [-1, 0, 2, 2]},
        {"layers": [{"rgba": "../a.png"}]},
    ]:
        p.write_text(json.dumps(dict(spec, **change)))
        with pytest.raises(ValueError):
            load(p)


@pytest.mark.parametrize(
    "fmt,expected", [("ascii", "@"), ("d30", "$"), ("braille", "⣿")]
)
def test_gamma(tmp_path, monkeypatch, fmt, expected):
    src = tmp_path / "x.png"
    out = tmp_path / "x.txt"
    Image.new("L", (2, 4), 240).save(src)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "ascii-pipeline",
            "scene",
            str(src),
            "--columns",
            "1",
            "--gamma",
            "0.05",
            "--format",
            fmt,
            "--screen",
            "fixed",
            "--out",
            str(out),
        ],
    )
    main()
    assert out.read_text(encoding="utf8") == expected + "\n"
