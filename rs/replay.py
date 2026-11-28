"""F2: record + replay. Replays a rides/*.jsonl file into raw-telemetry at real speed.
python -m rs.replay rides/x.jsonl [--speed 1] [--device phone-x] [--trip trip-x]
The replayer re-stamps time to 'now' so latency is measured against live wall-clock."""
import argparse
import time

from . import kafkaio as K
from .sim import read_jsonl


def replay(batches, device=None, trip=None, speed=1.0, producer=None, on_send=None):
    P = producer or K.producer()
    if not batches:
        return 0
    t_first = batches[0]["samples"][0]["t"]
    wall0 = time.time() * 1000
    shift = wall0 - t_first
    n = 0
    for b in batches:
        last_t = b["samples"][-1]["t"]
        due = wall0 + (last_t - t_first) / speed
        wait = (due - time.time() * 1000) / 1000
        if wait > 0:
            time.sleep(wait)
        m = dict(b)
        if device:
            m["device_id"] = device
        if trip:
            m["trip_id"] = trip
        m["samples"] = [dict(s, t=int(s["t"] + shift))
                        for s in b["samples"]]
        m["sent_at"] = int(time.time() * 1000)
        m["synthetic_or_replayed"] = True
        P.send(K.RAW, key=m["device_id"], value=m)
        if on_send:
            on_send(m)
        n += 1
    P.flush()
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--device")
    ap.add_argument("--trip")
    a = ap.parse_args()
    print("sent", replay(read_jsonl(a.file), a.device, a.trip, a.speed), "batches")
