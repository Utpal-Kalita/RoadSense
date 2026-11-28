"""Gateway + live dashboard server (FastAPI).
- POST /ingest        F1: phone capture page posts batches here; produced to raw-telemetry
- POST /api/cancel/{device_id}   the rider's "I'm OK" button (published as a keyed control message)
- WS   /ws            live feed of the four topics to the dashboard (F5)
- GET  /, /dashboard, /capture   landing page, live dashboard, mobile sensor capture page
- POST /api/demo/run  replays SYNTHETIC rides into Kafka (clearly labelled as simulated)
"""
import asyncio
import json
import os
import threading
import time
from collections import deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import kafkaio as K
from . import sim
from .replay import replay

ROOT = Path(__file__).resolve().parent.parent
RECORD = os.environ.get("RS_RECORD", "1") == "1"
(ROOT / "rides").mkdir(exist_ok=True)

app = FastAPI(title="RoadSense")
state = {"hazards": {}, "vehicles": {}, "scores": {}, "alerts": {}, "latency": deque(maxlen=200),
         "events": deque(maxlen=60), "demo": {"running": False, "started": 0}}
clients = set()
loop_ref = {}
prod = {}


def _lat_ms(msg, topic):
    """Milliseconds from the last sensor reading in the triggering batch to now (dashboard receipt)."""
    now = time.time() * 1000
    if topic == K.RAW and msg.get("samples"):
        return now - msg["samples"][-1]["t"]
    src = msg.get("sent_at") or (msg.get("trace") or {}).get("sent_at")
    return (now - src) if src else None


def _apply(topic, m):
    """Update snapshot state and return the event to push."""
    if topic == K.RAW:
        if m.get("cancel"):
            return None
        g = m["gps"]
        state["vehicles"][m["device_id"]] = {"device_id": m["device_id"], "trip_id": m["trip_id"],
                                             "lat": g["lat"], "lon": g["lon"], "speed_kmh": g["speed_kmh"],
                                             "heading": g.get("heading"), "seen": time.time() * 1000,
                                             "simulated": bool(m.get("synthetic_or_replayed"))}
        ev = {"kind": "vehicle", "data": state["vehicles"][m["device_id"]]}
    elif topic == K.HAZARDS:
        state["hazards"][m["hazard_id"]] = m
        ev = {"kind": "hazard", "data": m}
    elif topic == K.SCORES:
        state["scores"][m["trip_id"]] = {"trip_id": m["trip_id"], "device_id": m["device_id"], "score": m["score"]}
        state["events"].appendleft(m)
        ev = {"kind": "score", "data": m}
    else:
        state["alerts"][m["alert_id"]] = m
        ev = {"kind": "sos", "data": m}
    lat = _lat_ms(m, topic)
    if topic == K.SOS and m.get("status") != "pending":
        lat = None  # status changes after the cancel window are not detection latency
    if lat is not None and -2000 < lat < 60000:
        state["latency"].append(round(lat))
        ev["latency_ms"] = round(lat)
    return ev


def _consume_thread():
    cons = K.consumer(K.ALL_TOPICS, None)  # anonymous group: every dashboard sees every message
    while True:
        try:
            for rec in cons:
                ev = _apply(rec.topic, rec.value)
                if ev and loop_ref.get("loop"):
                    asyncio.run_coroutine_threadsafe(_broadcast(ev), loop_ref["loop"])
        except Exception as e:  # keep the feed alive across broker hiccups
            print("dashboard consumer error", type(e).__name__)
            time.sleep(1)


async def _broadcast(ev):
    dead = []
    txt = json.dumps(ev)
    for ws in list(clients):
        try:
            await ws.send_text(txt)
        except Exception:
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)


@app.on_event("startup")
async def _startup():
    loop_ref["loop"] = asyncio.get_running_loop()
    prod["p"] = K.producer()
    threading.Thread(target=_consume_thread, daemon=True).start()
    if os.environ.get("RS_RUN_SERVICES", "1") == "1":
        from .services import start_all_threads
        start_all_threads()


def _validate(b):
    try:
        assert isinstance(b["device_id"], str) and 0 < len(b["device_id"]) <= 40
        assert isinstance(b["trip_id"], str) and 0 < len(b["trip_id"]) <= 60
        g = b["gps"]
        assert -90 <= g["lat"] <= 90 and -180 <= g["lon"] <= 180 and 0 <= g["speed_kmh"] < 400
        sm = b["samples"]
        assert 1 <= len(sm) <= 100
        for s in sm:
            for k in ("t", "ax", "ay", "az", "gx", "gy", "gz"):
                assert isinstance(s[k], (int, float))
    except Exception:
        raise HTTPException(400, "invalid batch")


@app.post("/ingest")
async def ingest(req: Request):
    raw = await req.body()
    if len(raw) > 60_000:
        raise HTTPException(413, "batch too large")
    b = json.loads(raw)
    _validate(b)
    b["sent_at"] = int(time.time() * 1000)
    prod["p"].send(K.RAW, key=b["device_id"], value=b)
    if RECORD:
        with open(ROOT / "rides" / f"live-{b['trip_id'][:40].replace('/', '_')}.jsonl", "a") as f:
            f.write(json.dumps(b, separators=(",", ":")) + "\n")
    return {"ok": True}


@app.post("/api/cancel/{device_id}")
async def cancel(device_id: str):
    msg = {"device_id": device_id[:40], "trip_id": "control", "cancel": True, "sent_at": int(time.time() * 1000)}
    prod["p"].send(K.RAW, key=msg["device_id"], value=msg)
    return {"ok": True}


SCENARIOS = {
    "hazards": "4 synthetic trips over the same road: hazards go candidate then confirmed, scores, braking context",
    "crash": "synthetic in-vehicle impact then stillness: dashboard alert (nothing is sent outside)",
    "cushion": "synthetic phone drop onto a cushion while stopped (the PRD demo trigger): dashboard alert, which is not a real crash",
    "vehicle_drop": "synthetic phone drop inside a moving vehicle that keeps driving: no alert expected",
}


def _demo_thread(name):
    try:
        state["demo"].update(running=True, started=time.time(), scenario=name)
        if name == "hazards":
            plans = [("sim-a", "sim-trip-A", dict(seed=1, brake_open_s=420, speeding=True, sharp_corner=True)),
                     ("sim-c", "sim-trip-C", dict(seed=3, cruise_kmh=38)),
                     ("sim-d", "sim-trip-D", dict(seed=4, cruise_kmh=42)),
                     ("sim-b", "sim-trip-B", dict(seed=2, brake_hazard=True))]
            ths = []
            # trips A, C, D run together (three phones at once); B follows and brakes for the confirmed hazard
            for dev, trip, kw in plans[:3]:
                bs, _ = sim.make_ride(dev, trip, **kw)
                th = threading.Thread(target=replay, args=(bs,), kwargs={"producer": prod["p"]})
                th.start()
                ths.append(th)
            for th in ths:
                th.join()
            dev, trip, kw = plans[3]
            bs, _ = sim.make_ride(dev, trip, **kw)
            replay(bs, producer=prod["p"])
        elif name == "crash":
            bs, _ = sim.make_ride("sim-crash", "sim-trip-crash", seed=5, crash=True)
            replay(bs, producer=prod["p"])
        elif name == "vehicle_drop":
            bs, _ = sim.make_ride("sim-dropcar", "sim-trip-dropcar", seed=6, drop_in_vehicle=True)
            replay(bs, producer=prod["p"])
        elif name == "cushion":
            replay(sim.cushion_drop("sim-drop", "sim-trip-drop"), producer=prod["p"])
    finally:
        state["demo"]["running"] = False


@app.post("/api/demo/run")
async def demo_run(scenario: str = "hazards"):
    if scenario not in SCENARIOS:
        raise HTTPException(400, "unknown scenario")
    if state["demo"]["running"]:
        raise HTTPException(409, "a simulated run is already in progress")
    threading.Thread(target=_demo_thread, args=(scenario,), daemon=True).start()
    return {"started": scenario, "note": "SYNTHETIC rides replayed through Kafka", "about": SCENARIOS[scenario]}


@app.post("/api/reset")
async def reset():
    for k in ("hazards", "vehicles", "scores", "alerts"):
        state[k].clear()
    state["events"].clear()
    state["latency"].clear()
    await _broadcast({"kind": "reset"})
    return {"ok": True}


@app.get("/api/state")
async def get_state():
    lat = sorted(state["latency"])
    stats = None
    if lat:
        stats = {"n": len(lat), "p50": lat[len(lat) // 2], "p95": lat[min(len(lat) - 1, int(len(lat) * 0.95))],
                 "max": lat[-1]}
    return {"hazards": list(state["hazards"].values()), "vehicles": list(state["vehicles"].values()),
            "scores": list(state["scores"].values()), "alerts": list(state["alerts"].values()),
            "events": list(state["events"]), "latency": stats, "bus": K.BUS, "demo": state["demo"],
            "scenarios": SCENARIOS}


@app.websocket("/ws")
async def ws(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        clients.discard(ws)


@app.get("/capture")
@app.get("/capture.html")
async def capture():
    return FileResponse(ROOT / "web" / "capture.html")


@app.get("/dashboard")
@app.get("/dashboard.html")
async def dashboard():
    return FileResponse(ROOT / "web" / "dashboard.html")


@app.get("/")
async def index():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/favicon.svg")
async def favicon():
    return FileResponse(ROOT / "web" / "favicon.svg")


@app.get("/share.jpg")
async def share():
    return FileResponse(ROOT / "web" / "share.jpg")


app.mount("/assets", StaticFiles(directory=ROOT / "web" / "assets"), name="assets")


@app.get("/healthz")
async def health():
    return JSONResponse({"ok": True})
