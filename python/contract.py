"""Compatibility entry point for source checkouts."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from silu.contract import validate as validate, descendants as descendants, schema as schema, test_contract
ROOT=Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    test_contract()
