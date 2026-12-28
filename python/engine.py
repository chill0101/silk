"""Compatibility entry point for source checkouts."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from silu.engine import Fault as Fault, ROUTES as ROUTES, execute as execute, check as check, valid as valid
