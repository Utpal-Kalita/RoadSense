#!/usr/bin/env python3
"""Build cloudflare/public from the repo itself (Python 3 standard library only; no pip packages needed).
Run from anywhere:  python3 cloudflare/scripts/build_assets.py
- copies the frontend from <repo>/web
- generates the SYNTHETIC rides with rs/sim.py (same seeds/params as the demo scenarios in rs/app.py)."""
import json
import shutil
import sys
from pathlib import Path

CF = Path(__file__).resolve().parent.parent
ROOT = CF.parent
sys.path.insert(0, str(ROOT))
from rs import sim  # noqa: E402

PUB = CF / "public"
if PUB.exists():
    shutil.rmtree(PUB)
shutil.copytree(ROOT / "web", PUB)
(PUB / "rides").mkdir()

PLANS = {
    "hazards-a": ("sim-a", "sim-trip-A", dict(seed=1, brake_open_s=420, speeding=True, sharp_corner=True)),
    "hazards-c": ("sim-c", "sim-trip-C", dict(seed=3, cruise_kmh=38)),
    "hazards-d": ("sim-d", "sim-trip-D", dict(seed=4, cruise_kmh=42)),
    "hazards-b": ("sim-b", "sim-trip-B", dict(seed=2, brake_hazard=True)),
    "crash": ("sim-crash", "sim-trip-crash", dict(seed=5, crash=True)),
    "vehicle_drop": ("sim-dropcar", "sim-trip-dropcar", dict(seed=6, drop_in_vehicle=True)),
}
for name, (dev, trip, kw) in PLANS.items():
    batches, _ = sim.make_ride(dev, trip, **kw)
    (PUB / "rides" / f"{name}.json").write_text(json.dumps(batches, separators=(",", ":")))
(PUB / "rides" / "cushion.json").write_text(json.dumps(sim.cushion_drop("sim-drop", "sim-trip-drop"), separators=(",", ":")))
print("built", PUB)
