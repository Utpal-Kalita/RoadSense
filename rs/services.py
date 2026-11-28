"""The three independent consumers (separate consumer groups on raw-telemetry).
Run one:  python -m rs.services hazard|driver|crash    or all in one process:  ... all
Each publishes to its own output topic. Where Condense transforms are not available they run
as plain services reading the same Kafka topics (the PRD's stated fallback)."""
import sys
import threading
import time

from . import kafkaio as K
from .geo import geohash
from .processors import CrashProcessor, DriverProcessor, HazardProcessor

_stop = threading.Event()
START_MS = int(time.time() * 1000)


def _stale(v):
    """Consumers resume from committed offsets after a restart; ignore backlog older than this process so old
    rides are never re-announced as new alerts. The detectors work on live data only."""
    return (v.get("sent_at") or 0) < START_MS - 3000



def run_hazard():
    P, proc, cons = K.producer(), HazardProcessor(), K.consumer([K.RAW], "hazard-detector")
    while not _stop.is_set():
        for rec in cons:
            if _stale(rec.value):
                continue
            for m in proc.on_batch(rec.value):
                P.send(K.HAZARDS, key=m["geohash"], value=m)
            if _stop.is_set():
                break
    P.flush()


def run_driver():
    P, proc = K.producer(), DriverProcessor()
    cons = K.consumer([K.RAW, K.HAZARDS], "driver-scorer")
    while not _stop.is_set():
        for rec in cons:
            if rec.topic == K.HAZARDS:
                if rec.value.get("hazard_id"):
                    proc.on_hazard(rec.value)
                continue
            if _stale(rec.value):
                continue
            for m in proc.on_batch(rec.value):
                if m.get("_kind") == "hazard_candidate":
                    gh = geohash(m["lat"], m["lon"], 8)
                    hz = {"hazard_id": "bs-" + gh, "type": "brake_spot", "lat": round(m["lat"], 6),
                          "lon": round(m["lon"], 6), "geohash": gh, "hits": m["hits"], "trips": m["trips"],
                          "status": "candidate", "source": "repeated-harsh-braking", "passes": 0,
                          "confidence": None, "updated_at": int(time.time() * 1000), "trace": m["trace"],
                          "sent_at": m["trace"].get("sent_at")}
                    P.send(K.HAZARDS, key=gh, value=hz)
                else:
                    P.send(K.SCORES, key=m["trip_id"], value=m)
            if _stop.is_set():
                break
    P.flush()


def run_crash():
    P, proc, cons = K.producer(), CrashProcessor(), K.consumer([K.RAW], "crash-detector")
    while not _stop.is_set():
        for rec in cons:
            if _stale(rec.value):
                continue
            for m in proc.on_batch(rec.value):
                P.send(K.SOS, key=m["device_id"], value=m)
            if _stop.is_set():
                break
    P.flush()


RUNNERS = {"hazard": run_hazard, "driver": run_driver, "crash": run_crash}


def start_all_threads():
    ts = [threading.Thread(target=f, daemon=True, name=n) for n, f in RUNNERS.items()]
    for t in ts:
        t.start()
    return ts


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which == "all":
        start_all_threads()
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            _stop.set()
    else:
        RUNNERS[which]()
