"""Run with Python and an installed silu wheel, from any directory."""
import sys
from pathlib import Path
from silu import Design, Session, Fault

root=Path(sys.argv[1])
card=Design.open(root/"docs/planning/tarjeta/front.svg",strict=True)
assert card.render().data.count(b'rx="')==3
design=Design.open(root/"fixtures/advanced.ai",ai_source="native")
assert design.layers and design.components and design.inspection["nativeRead"]
op={"type":"setText","target":"text1","value":"Viernes"}
assert b"Viernes" in design.preview([op]).render().data
assert b"Viernes" not in design.render().data
session=Session(design)
out=session.apply([op],base_revision=0)
assert out.revision==1
assert b"Viernes" in out.export("demo-python.svg").data
assert session.undo().revision==2
try:
    session.apply([op],base_revision=0)
except Fault as e:
    assert e.data["code"]=="REVISION"
else:
    raise AssertionError("obsolete revision accepted")
assert session.redo().revision==3
assert Design.from_bytes(out.render("json").data,"json").document==out.document
print("Python SDK OK")
