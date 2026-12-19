# Living Eikons · CPU reference · scene schema v1

Use the sample scene at `examples/living/0/plate.json` or provide your own PNG.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
python -m pytest -q
ascii-pipeline scene examples/portrait/preset-renders/fullsize-braille-detail.png --columns 80 --screen blue --gamma 0.5 --out study.txt --proof study.png --data study.json
ascii-pipeline scene plate.json --state idle --time 2 --pose -1 1 --out frame.txt
```

Use distinct output filenames in existing directories; files are overwritten. `--columns`, `--screen fixed|bayer|blue`, `--gamma`, `--seed`, `--format braille|ascii|d30` override the manifest. A plain static PNG needs no sidecar. Use lower gamma to lift dark sources: the shipped portrait preview can disappear under fixed 0.5 with linear tone. For matched crops change only the screen. Time is absolute seconds, not frame count; seek each frame independently. No video encoder or browser runtime here.

## plate.json schema

```json
{
  "version": 1, "id": "study", "sourceSize": [840,1040],
  "crop": [20,20,800,1000], "safe": [40,40,760,960],
  "seed": 1911, "cellAspect": 0.5, "grids": [96,64],
  "palette": ["#F1EBDD","#F0C578","#B4A5FF"],
  "screen": "blue", "gamma": 0.6, "loop": 8,
  "states": {"idle": 1, "quiet": 0}, "credit": "Author / source rights",
  "fallback": "braille",
  "layers": [
    {"rgba":"base.png"},
    {"rgba":"object.png","alpha":"coverage.png","depth":"depth.png",
     "normals":"normal.png","foil":"foil.png","emissive":"glow.png",
     "displacement":"bend.png","pivot":[0.5,0.5],"travel":12,"overscan":20}
  ]
}
```

Required: integer version 1, id (1–80 ASCII letters, digits, `_` or `-`), sourceSize `[width,height]`, 1–16 back-to-front layers each with `rgba`. All images are static PNGs of this exact size under the manifest directory, no absolute paths, parent segments or symlink escapes. Maximum 8192 per edge, 8 Mi pixels per source, 64 KiB JSON, 64 MiB aggregate PNG bytes and 64 Mi pixels counting repeated references. Optional fields:

* Crop and safe are integer `[left,top,width,height]` in source pixels, nested and defaulting to the enclosing rectangle. Safe and credit are metadata; hosts own labels and borders. Use a final unlit, unshifted layer for fixed artwork.
* `cellAspect` width/height 0.1–4 (default 0.5); first grid width used, default `[96]`, up to 16 widths. Rows rounded from crop aspect. Maximum 1024 each axis and 131072 cells. Palette 1–64 sRGB hex inks, default white. Seed unsigned 32-bit default 0, screen default Bayer, gamma exponent 0.05–5 default 1, fallback default Braille.
* Loop 0.01–3600 seconds default 8. First state default; values scale foil and emission 0–4, default `{"idle":1}`. A repeating sine drives masked changes. Pose axes normalized −1 through 1, positive right/down. Travel defaults to zero, cannot exceed declared overscan (default zero), bounded by smallest crop margin. Nearest inverse sampling uses 8-bit depth (black far, white near; absent near); displacement adds horizontal travel. Occlusion uses layer order, not a 3D mesh. Paint hidden background explicitly.
* Scalar maps use grayscale intensity, not alpha. Alpha multiplies RGBA coverage. RGB normals encode components from −1 to +1; XY modulate light. Foil stripe centers on normalized pivot X (pivot defaults to center; Y reserved). Emission multiplies source light. Composite linear sRGB over black, box sample 2×4, apply Rec.709 luminance then gamma. Screen fixed at 0.5, 4×4 Bayer or seeded toroidal 32×32 void-and-cluster ranks. No temporal noise or history.

UTF-8 rows end with LF; empty Braille is U+2800. ASCII and D30 use mean tone. `--proof` always draws a font-independent 8×16 Braille atlas on black. `--data` includes row-major byte masks (left bits 0,1,2,6; right 3,4,5,7) and separate zero-based ink indices into RGB triples, nearest to mean lit linear RGB. Ignore ink on empty cells. Stdout reports grid, screen settings and counts. `occupied` counts nonblank output characters, excluding blank Braille. `mask_occupied` counts cells with at least one dot in the underlying screen, regardless of text format. Proof does not test terminal font metrics.

Legacy fixtures captured before CLI edits with Pillow 13.0.0 and NumPy 2.5.5: exact rows, dimensions and verdicts for gradient, fine contour, shipped portrait raster re-render and blank; per-frame UTF-8 row hashes plus diagnostics for the shipped 144-frame owl Eikon. This is not a new video transcode. Baseline suite skips an unavailable external reference video. Run `pytest tests/test_legacy.py` to compare without updating goldens.
