"""Compatibility entry point for source checkouts."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from silu.api import app as app
