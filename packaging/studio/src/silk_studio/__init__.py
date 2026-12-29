"""Serve the bundled editor and WASM runtime on the host application's origin."""

from pathlib import Path

from starlette.staticfiles import StaticFiles


def mount_studio(app, path: str = "/silk", *, name: str = "silk-studio") -> None:
    """Mount the sample editor at path/ and the embeddable module at path/editor.js."""
    assets = Path(__file__).with_name("dist")
    if not (assets / "wasm/silu_bg.wasm").is_file():
        raise RuntimeError("Install the built silk-studio wheel with bundled assets")
    app.mount(path, StaticFiles(directory=assets, html=True), name=name)
