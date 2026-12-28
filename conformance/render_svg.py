"""Optional independent raster comparison for the two exported Costa layers."""
from io import BytesIO
from pathlib import Path

import resvg_py
from PIL import Image, ImageChops

examples = Path(__file__).resolve().parents[1] / "examples"

def render(name,width=1080):
    data=resvg_py.svg_to_bytes(svg_path=str(examples/(name+".svg")),width=width)
    return Image.open(BytesIO(data)).convert("RGBA")

original=render("costa")
combined=Image.alpha_composite(render("costa-art"),render("costa-type"))
delta=ImageChops.difference(original,combined)
print("Maximum channel differences",delta.getextrema())
assert max(high for low,high in delta.getextrema())<=1
assert render("marea").tobytes()!=original.tobytes()
render("marea",540).save(examples/"marea.png")
