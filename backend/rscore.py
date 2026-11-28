"""RoadSense core v2: deterministic threshold rules on SYNTHETIC telemetry (not AI).
Event: device_id, trip_id, t (ms), lat, lon, speed_kmh, vz, ax, ay, gz, amag (g units).
Crash alerts are dashboard records only (pending/cancelled); nothing is ever sent."""
import json, math, sys

def dist_m(a, b, c, d):
    k = 111320.0
    return math.hypot((c - a) * k, (d - b) * k * math.cos(math.radians((a + c) / 2)))

class Core:
    def __init__(self, limit=50.0):
        self.limit = limit
        self.clusters = []      # road hazards: lat, lon, hits, trips, passes{trip:n}, status
        self.brake_spots = []   # lat, lon, trips (harsh brakes with no known hazard)
        self.trips = {}         # per-trip state
        self.crash = {}         # per-device pending impact

    def _t(self, tid):
        return self.trips.setdefault(tid, {"score": 100, "ax_neg": None, "ax_pos": None,
            "speed_prev": None, "over_since": None, "over_paid": 0})

    def _cluster(self, lat, lon, make):
        for c in self.clusters:
            if dist_m(lat, lon, c["lat"], c["lon"]) <= 15:
                return c
        if not make:
            return None
        c = {"lat": lat, "lon": lon, "hits": 0, "trips": set(), "passes": {}, "status": "candidate"}
        self.clusters.append(c)
        return c

    def _hazard_out(self, c, ev, kind):
        passes = sum(c["passes"].values())
        conf = round(c["hits"] / (c["hits"] + passes), 2) if c["hits"] + passes >= 5 else None
        return {"topic": "road-hazards", "kind": kind, "lat": c["lat"], "lon": c["lon"],
                "hits": c["hits"], "trips": len(c["trips"]), "status": c["status"],
                "confidence": conf, "t": ev["t"], "synthetic": True}

    def process(self, ev):
        out = []
        tid, dev, t = ev["trip_id"], ev["device_id"], ev["t"]
        lat, lon, sp = ev["lat"], ev["lon"], ev["speed_kmh"]
        s = self._t(tid)
        # --- hazard hits and passes
        c = self._cluster(lat, lon, make=False)
        if abs(ev.get("vz", 0)) > 0.6 and sp > 10:
            c = self._cluster(lat, lon, make=True)
            c["hits"] += 1
            c["trips"].add(tid)
            was = c["status"]
            if c["hits"] >= 3 and len(c["trips"]) >= 2:
                c["status"] = "confirmed"
            out.append(self._hazard_out(c, ev, "hazard_hit" if was == c["status"] else "hazard_confirmed"))
        elif c is not None and sp > 10:
            c["passes"][tid] = c["passes"].get(tid, 0) + 1
        # --- driver events
        def deduct(kind, pts):
            near = [h for h in self.clusters if h["status"] == "confirmed"
                    and dist_m(lat, lon, h["lat"], h["lon"]) <= 40]
            if kind == "harsh_brake" and near:
                out.append({"topic": "trip-scores", "trip_id": tid, "kind": kind, "t": t,
                            "tag": "braked_for_hazard", "deduction": 0, "score": s["score"], "synthetic": True})
                return
            s["score"] = max(0, s["score"] - pts)
            out.append({"topic": "trip-scores", "trip_id": tid, "kind": kind, "t": t, "lat": lat,
                        "lon": lon, "deduction": pts, "score": s["score"], "synthetic": True})
            if kind == "harsh_brake":
                self._brake_spot(lat, lon, tid, t, out)
        ax = ev.get("ax", 0)
        s["ax_neg"] = (s["ax_neg"] if s["ax_neg"] is not None else t) if ax < -0.4 else None
        s["ax_pos"] = (s["ax_pos"] if s["ax_pos"] is not None else t) if ax > 0.35 else None
        drop = s["speed_prev"] is not None and (s["speed_prev"][1] - sp) > 12 and 0 < t - s["speed_prev"][0] <= 1000
        if (s["ax_neg"] is not None and t - s["ax_neg"] >= 300) or drop:
            s["ax_neg"] = None
            s["speed_prev"] = None
            deduct("harsh_brake", 5)
        if s["ax_pos"] is not None and t - s["ax_pos"] >= 300:
            s["ax_pos"] = None
            deduct("harsh_acceleration", 3)
        if abs(ev.get("ay", 0)) > 0.4 or (abs(ev.get("gz", 0)) > 30 and sp > 20):
            deduct("sharp_corner", 4)
        if sp > self.limit:
            s["over_since"] = s["over_since"] if s["over_since"] is not None else t
            blocks = (t - s["over_since"]) // 10000
            while s["over_paid"] < blocks:
                s["over_paid"] += 1
                deduct("speeding_10s", 2)
        else:
            s["over_since"], s["over_paid"] = None, 0
        s["speed_prev"] = (t, sp)
        # --- crash: >3 g impact, then within 10 s speed <3 km/h and little motion
        p = self.crash.get(dev)
        if p and t - p["t0"] <= 10000:
            p["peak"] = max(p["peak"], ev.get("amag", 0))
            if sp < 3 and abs(ev.get("vz", 0)) < 0.2 and not p["raised"]:
                p["raised"] = True
                out.append({"topic": "sos-alerts", "device_id": dev, "kind": "crash_candidate",
                            "status": "pending", "delivery": "dashboard_only", "lat": lat, "lon": lon,
                            "peak_g": round(p["peak"], 2), "t": t, "synthetic": True})
        elif p:
            del self.crash[dev]
        if ev.get("amag", 0) > 3 and dev not in self.crash:
            self.crash[dev] = {"t0": t, "peak": ev["amag"], "raised": False}
        return out

    def cancel(self, dev, t):
        if dev in self.crash and self.crash[dev]["raised"]:
            del self.crash[dev]
            return [{"topic": "sos-alerts", "device_id": dev, "kind": "crash_candidate",
                     "status": "cancelled", "t": t, "synthetic": True}]
        return []

    def _brake_spot(self, lat, lon, tid, t, out):
        for b in self.brake_spots:
            if dist_m(lat, lon, b["lat"], b["lon"]) <= 15:
                b["trips"].add(tid)
                if len(b["trips"]) >= 3 and not b["made"]:
                    b["made"] = True
                    c = self._cluster(lat, lon, make=True)
                    c["hits"] += len(b["trips"]); c["trips"] |= b["trips"]
                    out.append(self._hazard_out(c, {"t": t}, "hazard_from_braking"))
                return
        self.brake_spots.append({"lat": lat, "lon": lon, "trips": {tid}, "made": False})

if __name__ == "__main__":
    core = Core()
    for line in sys.stdin:
        for o in core.process(json.loads(line)):
            print(json.dumps(o))
