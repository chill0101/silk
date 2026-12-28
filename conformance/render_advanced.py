from pathlib import Path
from io import BytesIO
import resvg_py
from PIL import Image, ImageChops

root = Path(__file__).resolve().parents[1]


def render(path, width=900):
    raw = resvg_py.svg_to_bytes(svg_path=str(root / path), width=width)
    return Image.open(BytesIO(raw)).convert("RGBA")


src = render("fixtures/orbita.svg")
out = render("examples/orbita.svg")
delta = ImageChops.difference(src, out)
print(delta.getextrema(), sum(bool(max(px)) for px in delta.get_flattened_data()))
for name in ("orbita", "orbita-edit", "orbita-planet"):
    render("examples/" + name + ".svg", 450).save(root / "examples" / (name + ".png"))
assert max(hi for lo, hi in delta.getextrema()) <= 1
assert render("examples/orbita-edit.svg").tobytes() != out.tobytes()
