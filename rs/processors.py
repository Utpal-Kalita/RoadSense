"""Rule-based streaming detectors for RoadSense. No ML: fixed thresholds on short windows.

Each processor is a plain class with on_batch(batch) -> list of output messages, so it can be
unit-tested without Kafka and wrapped by a Kafka consumer in services.py.
Accelerations are in g. Phone orientation is unknown, so gravity is estimated with a slow
low-pass filter and "vertical" is the component along it.
"""
import math
import time
from collections import deque

from .geo import angle_diff, bearing_deg, geohash, haversine_m

# ---- thresholds (from the PRD; tune on recorded or replayed rides) ----
HAZARD_SWING_G = 0.6
HAZARD_MIN_KMH = 10.0
HAZARD_REFRACTORY_S = 1.5
CLUSTER_M = 15.0
CONFIRM_HITS, CONFIRM_TRIPS = 3, 2
CONF_MIN_PASSES = 5
BRAKE_G, ACCEL_G, CORNER_G, YAW_DPS = 0.4, 0.35, 0.4, 30.0
EVENT_MIN_S = 0.3
SPEED_LIMIT_KMH, SPEEDING_S = 50.0, 10.0
DED_BRAKE, DED_ACCEL, DED_CORNER, DED_SPEED10 = 5, 3, 4, 2
HAZARD_AHEAD_M = 40.0
BRAKESPOT_TRIPS = 3
CRASH_G = 3.0
CRASH_CONFIRM_S = 10.0
CRASH_STILL_KMH = 3.0
SOS_CANCEL_S = 10.0


def _norm(v):
    return math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)


class Tracker:
    """Per-device signal conditioning: gravity estimate, vertical and horizontal parts."""

    ALPHA = 0.995

    def __init__(self):
        self.g = None
        self.fwd_acc = [0.0, 0.0, 0.0]
        self.prev_speed = None
        self.prev_batch_t = None
        self.speed_hist = deque(maxlen=40)  # (t_ms, kmh)

    def forward_axis(self):
        n = _norm(self.fwd_acc)
        return None if n < 0.5 else [c / n for c in self.fwd_acc]

    def feed(self, batch):
        """Return list of dicts: t, vdyn, h(3), hmag, amag, fwd, lat, gz_yaw for each sample."""
        gps = batch["gps"]
        samples = batch["samples"]
        if self.g is None:
            n = len(samples)
            self.g = [sum(s[k] for s in samples) / n for k in ("ax", "ay", "az")]
        out = []
        for s in samples:
            a = (s["ax"], s["ay"], s["az"])
            amag = _norm(a)
            if abs(amag - 1.0) < 0.12:  # only learn gravity while the phone is quiet
                self.g = [self.ALPHA * gi + (1 - self.ALPHA) * ai for gi, ai in zip(self.g, a)]
            gn = _norm(self.g) or 1.0
            ghat = [c / gn for c in self.g]
            dyn = [a[i] - self.g[i] for i in range(3)]
            vdyn = sum(dyn[i] * ghat[i] for i in range(3))
            h = [dyn[i] - vdyn * ghat[i] for i in range(3)]
            yaw = s["gx"] * ghat[0] + s["gy"] * ghat[1] + s["gz"] * ghat[2]
            out.append({"t": s["t"], "vdyn": vdyn, "h": h, "hmag": _norm(h), "amag": amag, "yaw": yaw})
        # forward-axis calibration: horizontal accel correlates with GPS speed change
        t_ms = batch["samples"][-1]["t"]
        speed = gps["speed_kmh"]
        if self.prev_speed is not None and self.prev_batch_t is not None:
            dt = (t_ms - self.prev_batch_t) / 1000.0
            if dt > 0.2:
                acc_gps = (speed - self.prev_speed) / 3.6 / dt
                if abs(acc_gps) > 0.3:
                    mh = [sum(o["h"][i] for o in out) / len(out) for i in range(3)]
                    self.fwd_acc = [self.fwd_acc[i] + mh[i] * acc_gps for i in range(3)]
        self.prev_speed, self.prev_batch_t = speed, t_ms
        self.speed_hist.append((t_ms, speed))
        f = self.forward_axis()
        for o in out:
            if f is None:
                o["fwd"], o["lat"] = None, None
            else:
                fw = sum(o["h"][i] * f[i] for i in range(3))
                o["fwd"] = fw
                lat = [o["h"][i] - fw * f[i] for i in range(3)]
                o["lat"] = _norm(lat)
        return out

    def speed_drop_1s(self, t_ms):
        """Largest speed drop (km/h) between a fix within the last ~1.1 s and now."""
        best = 0.0
        cur = self.speed_hist[-1][1]
        for ts, sp in self.speed_hist:
            if 0 < t_ms - ts <= 1100:
                best = max(best, sp - cur)
        return best


def _meta(batch, t):
    return {"device_id": batch["device_id"], "trip_id": batch["trip_id"], "t": t,
            "sent_at": batch.get("sent_at")}


class HazardProcessor:
    """F3 candidate detection + F4 confirmation by clustering across trips."""

    def __init__(self):
        self.trk = {}
        self.buf = {}
        self.since_eval = {}
        self.last_flag = {}
        self.clusters = []   # dict: id,lat,lon,hits,trips,type_votes,status,passes,hit_passes,source
        self.open_pass = {}  # (trip, cluster_id) -> hit flag
        self.next_id = 1
        self.brake_spots = []  # reverse link from the scorer's brake reports (via road-hazards? no: local)

    # -- clustering -------------------------------------------------
    def _find(self, lat, lon):
        best, bd = None, 1e9
        for c in self.clusters:
            d = haversine_m(lat, lon, c["lat"], c["lon"])
            if d <= CLUSTER_M and d < bd:
                best, bd = c, d
        return best

    def _msg(self, c, meta):
        m = {"hazard_id": c["id"], "type": c["type"], "lat": round(c["lat"], 6), "lon": round(c["lon"], 6),
             "geohash": geohash(c["lat"], c["lon"], 8), "hits": c["hits"], "trips": sorted(c["trips"]),
             "status": c["status"], "source": c["source"], "passes": c["hit_passes"] + c["miss_passes"],
             "confidence": self.confidence(c), "updated_at": int(time.time() * 1000)}
        m["trace"] = meta
        return m

    @staticmethod
    def confidence(c):
        p = c["hit_passes"] + c["miss_passes"]
        if p < CONF_MIN_PASSES:
            return None
        return round(c["hit_passes"] / p, 2)

    def add_hit(self, lat, lon, trip, htype, meta, source="vertical"):
        c = self._find(lat, lon)
        if c is None:
            c = {"id": f"hz-{self.next_id}", "lat": lat, "lon": lon, "hits": 0, "trips": set(),
                 "votes": {}, "type": htype, "status": "candidate", "hit_passes": 0,
                 "miss_passes": 0, "source": source}
            self.next_id += 1
            self.clusters.append(c)
        n = c["hits"]
        c["lat"] = (c["lat"] * n + lat) / (n + 1)
        c["lon"] = (c["lon"] * n + lon) / (n + 1)
        c["hits"] += 1
        c["trips"].add(trip)
        c["votes"][htype] = c["votes"].get(htype, 0) + 1
        c["type"] = max(c["votes"], key=c["votes"].get)
        if (trip, c["id"]) in self.open_pass:
            self.open_pass[(trip, c["id"])] = True
        if c["status"] == "candidate" and c["hits"] >= CONFIRM_HITS and len(c["trips"]) >= CONFIRM_TRIPS:
            c["status"] = "confirmed"
        return c

    def _update_passes(self, batch):
        gps = batch["gps"]
        if gps["speed_kmh"] < HAZARD_MIN_KMH:
            return []
        out = []
        trip = batch["trip_id"]
        for c in self.clusters:
            d = haversine_m(gps["lat"], gps["lon"], c["lat"], c["lon"])
            key = (trip, c["id"])
            if d <= CLUSTER_M * 2:
                self.open_pass.setdefault(key, False)
            elif key in self.open_pass:
                hit = self.open_pass.pop(key)
                c["hit_passes" if hit else "miss_passes"] += 1
                out.append(c)
        return out

    # -- main -------------------------------------------------------
    def on_batch(self, batch):
        if not batch.get("samples"):
            return []
        dev = batch["device_id"]
        trk = self.trk.setdefault(dev, Tracker())
        buf = self.buf.setdefault(dev, deque(maxlen=50))
        out = []
        gps = batch["gps"]
        for s in trk.feed(batch):
            buf.append((s["t"], s["vdyn"]))
            self.since_eval[dev] = self.since_eval.get(dev, 0) + 1
            if len(buf) < 50 or self.since_eval[dev] < 10:
                continue
            self.since_eval[dev] = 0
            vals = [v for _, v in buf]
            swing = max(vals) - min(vals)
            if swing <= HAZARD_SWING_G or gps["speed_kmh"] <= HAZARD_MIN_KMH:
                continue
            if s["t"] - self.last_flag.get(dev, -1e12) < HAZARD_REFRACTORY_S * 1000:
                continue
            self.last_flag[dev] = s["t"]
            imin = min(range(len(vals)), key=vals.__getitem__)
            imax = max(range(len(vals)), key=vals.__getitem__)
            gap_ms = abs(buf[imax][0] - buf[imin][0])
            htype = "pothole" if gap_ms < 250 else "speed_breaker"
            c = self.add_hit(gps["lat"], gps["lon"], batch["trip_id"], htype, _meta(batch, s["t"]))
            out.append(self._msg(c, _meta(batch, s["t"])))
        for c in self._update_passes(batch):
            out.append(self._msg(c, _meta(batch, batch["samples"][-1]["t"])))
        return out


class DriverProcessor:
    """F6 driver events + F7 trip score, using confirmed hazards from road-hazards."""

    def __init__(self):
        self.trk = {}
        self.run = {}        # (dev) -> counters for sustained windows
        self.score = {}      # trip -> running score
        self.hazards = {}    # id -> hazard msg (confirmed only used)
        self.events = []     # for tests/stats
        self.brake_hits = []  # (lat, lon, trip) harsh brakes not near a hazard
        self.spot_emitted = set()
        self.speeding_since = {}
        self.speeding_paid = {}

    def on_hazard(self, msg):
        self.hazards[msg["hazard_id"]] = msg

    def _near_hazard_ahead(self, lat, lon, heading):
        for h in self.hazards.values():
            if h["status"] != "confirmed":
                continue
            d = haversine_m(lat, lon, h["lat"], h["lon"])
            if d <= HAZARD_AHEAD_M and angle_diff(bearing_deg(lat, lon, h["lat"], h["lon"]), heading) <= 70:
                return h
        return None

    def _deduct(self, batch, t, event, pts, note=None, tag=None):
        trip = batch["trip_id"]
        self.score[trip] = max(0, self.score.get(trip, 100) - pts)
        g = batch["gps"]
        m = {"trip_id": trip, "device_id": batch["device_id"], "event": event, "lat": g["lat"], "lon": g["lon"],
             "t": t, "deduction": pts, "score": self.score[trip], "note": note, "tag": tag,
             "sent_at": batch.get("sent_at")}
        self.events.append(m)
        return m

    def on_batch(self, batch):
        if not batch.get("samples"):
            return []
        dev, trip = batch["device_id"], batch["trip_id"]
        trk = self.trk.setdefault(dev, Tracker())
        st = self.run.setdefault(dev, {"brake": 0, "accel": 0, "corner": 0, "cool": {}})
        out = []
        g = batch["gps"]
        self.score.setdefault(trip, 100)
        t_end = batch["samples"][-1]["t"]
        samples = trk.feed(batch)
        need = int(EVENT_MIN_S * 50)
        for s in samples:
            fw, lat = s["fwd"], s["lat"]
            if fw is not None:
                st["brake"] = st["brake"] + 1 if fw < -BRAKE_G else 0
                st["accel"] = st["accel"] + 1 if fw > ACCEL_G else 0
            corner_hit = (lat is not None and lat > CORNER_G) or \
                (abs(s["yaw"]) > YAW_DPS and g["speed_kmh"] > 20)
            st["corner"] = st["corner"] + 1 if corner_hit and g["speed_kmh"] > 5 else 0
            for kind, cnt in (("brake", st["brake"]), ("accel", st["accel"]), ("corner", st["corner"])):
                if cnt == need or (kind == "brake" and False):
                    if s["t"] - st["cool"].get(kind, -1e12) < 2000:
                        continue
                    st["cool"][kind] = s["t"]
                    out.extend(self._fire(batch, s["t"], kind))
        # GPS rule for harsh braking: speed drop >12 km/h within 1 s
        if trk.speed_drop_1s(t_end) > 12 and t_end - st["cool"].get("brake", -1e12) > 2000:
            st["cool"]["brake"] = t_end
            out.extend(self._fire(batch, t_end, "brake"))
        # speeding: over limit for more than 10 s, 2 points per 10 s
        if g["speed_kmh"] > SPEED_LIMIT_KMH:
            since = self.speeding_since.setdefault(dev, t_end)
            paid = self.speeding_paid.get(dev, 0)
            blocks = int((t_end - since) / (SPEEDING_S * 1000))
            if blocks > paid:
                self.speeding_paid[dev] = blocks
                out.append(self._deduct(batch, t_end, "speeding", DED_SPEED10 * (blocks - paid),
                                        note=f"over {int(SPEED_LIMIT_KMH)} km/h for {SPEEDING_S:.0f}s"))
        else:
            self.speeding_since.pop(dev, None)
            self.speeding_paid.pop(dev, None)
        return out

    def _fire(self, batch, t, kind):
        g = batch["gps"]
        if kind == "brake":
            hz = self._near_hazard_ahead(g["lat"], g["lon"], g.get("heading", 0))
            if hz:
                m = self._deduct(batch, t, "harsh_brake", 0, note=f"braked for hazard {hz['hazard_id']}",
                                 tag="braked for hazard")
                return [m]
            msgs = [self._deduct(batch, t, "harsh_brake", DED_BRAKE)]
            msgs.extend(self._reverse_link(batch, t))
            return msgs
        if kind == "accel":
            return [self._deduct(batch, t, "harsh_acceleration", DED_ACCEL)]
        return [self._deduct(batch, t, "sharp_corner", DED_CORNER)]

    def _reverse_link(self, batch, t):
        """3+ harsh brakes at one spot from different trips, no known hazard -> new candidate."""
        g = batch["gps"]
        self.brake_hits.append((g["lat"], g["lon"], batch["trip_id"]))
        near = [b for b in self.brake_hits if haversine_m(g["lat"], g["lon"], b[0], b[1]) <= CLUSTER_M]
        trips = {b[2] for b in near}
        key = geohash(g["lat"], g["lon"], 7)
        if len(near) >= BRAKESPOT_TRIPS and len(trips) >= BRAKESPOT_TRIPS and key not in self.spot_emitted:
            self.spot_emitted.add(key)
            lat = sum(b[0] for b in near) / len(near)
            lon = sum(b[1] for b in near) / len(near)
            return [{"_kind": "hazard_candidate", "type": "brake_spot", "lat": lat, "lon": lon,
                     "trips": sorted(trips), "hits": len(near), "trace": _meta(batch, t)}]
        return []


class CrashProcessor:
    """F8: >3 g impact, then within 10 s GPS speed <3 km/h and little motion -> SOS (pending),
    which becomes 'raised' (dashboard only, nothing is sent to anyone) after a 10 s cancel window unless cancelled."""

    def __init__(self):
        self.trk = {}
        self.pending = {}   # dev -> impact dict
        self.alerts = {}    # alert_id -> alert dict
        self.quiet = {}
        self.n = 1

    def cancel(self, device_id):
        for a in self.alerts.values():
            if a["device_id"] == device_id and a["status"] == "pending":
                a["status"] = "cancelled"
                return dict(a)
        self.pending.pop(device_id, None)
        return None

    def on_batch(self, batch):
        if batch.get("cancel"):
            a = self.cancel(batch["device_id"])
            return [a] if a else []
        if not batch.get("samples"):
            return []
        dev = batch["device_id"]
        trk = self.trk.setdefault(dev, Tracker())
        out = []
        g = batch["gps"]
        t_end = batch["samples"][-1]["t"]
        samples = trk.feed(batch)
        for s in samples:
            if s["amag"] > CRASH_G and dev not in self.pending:
                self.pending[dev] = {"t": s["t"], "peak": s["amag"], "trip": batch["trip_id"],
                                     "lat": g["lat"], "lon": g["lon"], "still_since": None,
                                     "speed_before": max([sp for ts, sp in list(trk.speed_hist)[-4:]] + [g["speed_kmh"]])}
            elif dev in self.pending:
                p = self.pending[dev]
                p["peak"] = max(p["peak"], s["amag"]) if s["t"] - p["t"] < 500 else p["peak"]
        p = self.pending.get(dev)
        if p:
            if t_end - p["t"] > CRASH_CONFIRM_S * 1000:
                del self.pending[dev]  # never settled: not a crash (e.g. dropped while walking)
            elif g["speed_kmh"] < CRASH_STILL_KMH and t_end - p["t"] > 300:
                # little motion over this batch (dynamic magnitude near 1 g)
                calm = all(abs(s["amag"] - 1.0) < 0.15 for s in samples[-10:])
                if calm:
                    p["still_since"] = p["still_since"] or t_end
                    if t_end - p["still_since"] >= 1000:
                        aid = f"sos-{int(time.time())}-{self.n}"
                        self.n += 1
                        a = {"alert_id": aid, "device_id": dev, "trip_id": p["trip"], "lat": p["lat"],
                             "lon": p["lon"], "peak_g": round(p["peak"], 2), "t": p["t"],
                             "detected_at_ms": t_end, "latency_ms": t_end - p["t"],
                             "status": "pending", "sent_at": batch.get("sent_at"),
                             "speed_before_kmh": p["speed_before"],
                             "kind": "in_vehicle_impact" if p["speed_before"] > 10 else "impact_at_standstill"}
                        self.alerts[aid] = a
                        del self.pending[dev]
                        out.append(dict(a))
                else:
                    p["still_since"] = None
        for a in self.alerts.values():
            if a["status"] == "pending" and a["device_id"] == dev and t_end - a["detected_at_ms"] >= SOS_CANCEL_S * 1000:
                a["status"] = "raised"   # cancel window over: shown on the dashboard only; nothing is ever sent outside
                out.append(dict(a))
        return out
