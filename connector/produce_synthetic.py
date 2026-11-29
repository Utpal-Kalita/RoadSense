"""Synthetic telemetry generator for the roadsense-scorer connector.
All records are synthetic and carry "synthetic": true.
  python3 produce_synthetic.py --dry-run     print the records, send nothing
  python3 produce_synthetic.py               send to the raw telemetry topic (needs the env vars in the README)
Scenario: four trips pass the same bump (becomes a confirmed hazard), then the same hard
speed drop happens at the hazard (deduction 0) and about 5 km away (deduction 5),
then one record that is not JSON (the connector must skip it and keep running).
"""
import json, os, sys, time, uuid

def scenario(tag=None, t0=None):
    tag = tag or uuid.uuid4().hex[:5]
    t0 = t0 or int(time.time() * 1000)
    LAT, LON = 13.4, 78.1
    out = []
    def ev(trip, dev, k, **kw):
        d = {"trip_id": trip, "device_id": dev, "t": t0 + k * 1000, "lat": LAT, "lon": LON, "speed_kmh": 35.0,
             "vz": 0.0, "ax": 0.0, "ay": 0.0, "gz": 0.0, "amag": 1.0, "synthetic": True}
        d.update(kw); out.append((dev, json.dumps(d)))
    k = 0
    for i in range(4):
        tr, dv = f"syn-{tag}-trip{i+1}", f"synthetic-dev-{i+1}"
        ev(tr, dv, k); ev(tr, dv, k + 1, vz=1.2); ev(tr, dv, k + 2, vz=1.1)
        k += 20
    a, b = f"syn-{tag}-atHazard", f"syn-{tag}-farAway"
    dv = "synthetic-brake-" + tag
    ev(a, dv, k, speed_kmh=50.0); ev(a, dv, k + 1, speed_kmh=30.0)
    ev(b, dv, k + 5, lat=LAT + 0.045, speed_kmh=50.0); ev(b, dv, k + 6, lat=LAT + 0.045, speed_kmh=30.0)
    out.append(("bad", "not json"))
    return out

if __name__ == "__main__":
    recs = scenario()
    if "--dry-run" in sys.argv:
        for _, v in recs: print(v)
        sys.exit(0)
    from kafka import KafkaProducer
    from main import cfg, PREFIX
    p = KafkaProducer(**cfg())
    topic = os.environ.get("INPUT_TOPIC", PREFIX + "raw-telemetry")
    for key, v in recs: p.send(topic, key=key.encode(), value=v.encode())
    p.flush(15); print("sent", len(recs), "records to", topic)
