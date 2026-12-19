"""Compatibility entry point for the installed physical device kit."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from aerospatial_tools.PhysicalEvidence import device_evidence_gate as _implementation

globals().update((name,value) for name,value in vars(_implementation).items()
                 if not name.startswith("__"))

if __name__=="__main__":
    raise SystemExit(_implementation.main())
