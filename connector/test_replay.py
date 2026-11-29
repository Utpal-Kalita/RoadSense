"""Offline check: generator output through the connector's parse + Core, no Kafka needed."""
import json
from main import parse
from rscore import Core
from produce_synthetic import scenario
core, outs, bad = Core(), [], 0
for _, raw in scenario(tag="t", t0=0):
    try: outs += core.process(parse(raw))
    except Exception: bad += 1
assert bad == 1, bad
assert any(o["topic"] == "road-hazards" and o["status"] == "confirmed" for o in outs), outs
sc = {o["trip_id"]: o for o in outs if o["topic"] == "trip-scores"}
print({k: (v.get("deduction"), v.get("score")) for k, v in sc.items()})
assert sc["syn-t-atHazard"]["deduction"] == 0 and sc["syn-t-farAway"]["deduction"] == 5, sc
print("REPLAY OK")
