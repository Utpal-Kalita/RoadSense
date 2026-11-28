"""SYNTHETIC ride generator. Every ride produced here is simulated data, with the injected
events recorded as ground truth, so detection can be scored honestly. Not real driving data."""
import json
import math
import random

from .geo import offset

ORIGIN = (28.6139, 77.2090)
T0 = 1764316800000  # fixed epoch ms so rides are reproducible
HZ = 50
BATCH = 25
G = 9.81

# Road-fixed hazards, by distance along the route (m)
HAZARDS = [("speed_breaker", 250.0), ("pothole", 600.0)]
BRAKE_SPOT_S = 1000.0
CORNER_S, CORNER_ARC, CORNER_DEG = 1200.0, 60.0, 90.0


def _rot(rng):
    """Random phone orientation: rotation matrix (vehicle frame -> phone frame)."""
    ax = [rng.uniform(-1, 1) for _ in range(3)]
    n = math.sqrt(sum(c * c for c in ax)) or 1
    ax = [c / n for c in ax]
    ang = rng.uniform(0, 2 * math.pi)
    c, s = math.cos(ang), math.sin(ang)
    x, y, z = ax
    return [[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
            [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
            [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]]


def _mv(R, v):
    return [sum(R[i][j] * v[j] for j in range(3)) for i in range(3)]


def _bump(kind, tau):
    """Vertical accel (g) added by a hazard, tau seconds after the wheel reaches it."""
    if kind == "pothole":
        if 0 <= tau < 0.06:
            return -0.9 * math.sin(math.pi * tau / 0.06)
        if 0.06 <= tau < 0.14:
            return 1.0 * math.sin(math.pi * (tau - 0.06) / 0.08)
    else:  # speed_breaker: slower rise then fall
        if 0 <= tau < 0.4:
            return 0.55 * math.sin(math.pi * tau / 0.4)
        if 0.4 <= tau < 0.8:
            return -0.55 * math.sin(math.pi * (tau - 0.4) / 0.4)
    return 0.0


def make_ride(device_id, trip_id, *, seed=1, cruise_kmh=40.0, brake_open_s=None,
              brake_hazard=False, brake_spot=True, sharp_corner=False, speeding=False,
              hazards=True, crash=False, drop_in_vehicle=False, length_m=1500.0):
    """Return (batches, truth). truth lists the injected events with time and distance."""
    rng = random.Random(seed)
    R = _rot(rng)
    dt = 1.0 / HZ
    t = 0.0
    s = 0.0
    v = 0.0  # m/s
    heading = 90.0  # degrees, east
    north = east = 0.0
    target = 0.0
    rate = 1.5
    start_after = 2.0
    done_dirs = set()
    turn_left = 0.0  # remaining arc m
    turn_kappa = 0.0
    hz = list(HAZARDS) if hazards else []
    hit_at = {}
    truth = {"bumps": [], "brakes": [], "corner": None, "speeding": None, "crash": None, "phone_drop": None}
    batches, samples = [], []
    impact_t = None
    drop_t = None
    stopped_after_crash = False
    directives = [(0.0, "go")]
    if brake_open_s is not None:
        directives.append((brake_open_s, "brake_open"))
    if brake_hazard:
        directives.append((575.0, "brake_hazard"))
    if brake_spot:
        directives.append((BRAKE_SPOT_S, "brake_spot"))
    directives.append((CORNER_S, "corner"))
    if speeding:
        directives.append((700.0, "speed_up"))
        directives.append((700.0 + 230.0, "speed_down"))
    directives.append((length_m - 120.0, "stop"))
    if crash:
        directives.append((400.0, "crash"))
    if drop_in_vehicle:
        directives.append((400.0, "phone_drop"))
    directives.sort()
    resume_s = None  # distance where to resume cruise after a brake
    brake_log = []
    n_samples = 0
    while True:
        a_long = 0.0
        # directives
        for (ds, name) in directives:
            if name in done_dirs_names(done_dirs) or s < ds:
                continue
            done_dirs.add((ds, name))
            if name == "go":
                target = cruise_kmh / 3.6
            elif name in ("brake_open", "brake_hazard", "brake_spot"):
                target = max(cruise_kmh - 20, 15) / 3.6
                rate = 5.0
                resume_s = s + 12.0
                brake_log.append((name, t, s))
                truth["brakes"].append({"kind": name, "t_s": round(t, 2), "s_m": round(s, 1)})
            elif name == "corner":
                turn_left, turn_kappa = CORNER_ARC, math.radians(CORNER_DEG) / CORNER_ARC
                target = (50.0 if sharp_corner else 30.0) / 3.6
                rate = 3.0
                truth["corner"] = {"t_s": round(t, 2), "s_m": s, "sharp": sharp_corner}
            elif name == "speed_up":
                target = 62.0 / 3.6
                rate = 1.5
                truth["speeding"] = {"t_s": round(t, 2), "s_m": s}
            elif name == "speed_down":
                target = cruise_kmh / 3.6
            elif name == "stop":
                target = 0.0
                rate = 1.8
            elif name == "phone_drop":
                drop_t = t
                truth["phone_drop"] = {"t_s": round(t, 2), "s_m": round(s, 1)}
            elif name == "crash":
                impact_t = t
                truth["crash"] = {"t_s": round(t, 2), "s_m": round(s, 1)}
        if resume_s is not None and s >= resume_s and target < cruise_kmh / 3.6 - 0.1 and turn_left <= 0 and s < CORNER_S - 100:
            target, rate, resume_s = cruise_kmh / 3.6, 1.5, None
        if turn_left <= 0 and s > CORNER_S + CORNER_ARC and abs(target - cruise_kmh / 3.6) > 0.1 and \
           s < length_m - 130:
            target, rate = cruise_kmh / 3.6, 1.5
        # kinematics
        if t >= start_after and not stopped_after_crash:
            if v < target:
                a_long = min(rate, (target - v) / dt)
            elif v > target:
                a_long = -min(rate, (v - target) / dt)
            v = max(0.0, v + a_long * dt)
        ds_step = v * dt
        s += ds_step
        yaw_rate = 0.0
        if turn_left > 0 and v > 0:
            yaw_rate = v * turn_kappa
            heading = (heading + math.degrees(yaw_rate) * dt) % 360
            turn_left -= ds_step
        north += ds_step * math.cos(math.radians(heading))
        east += ds_step * math.sin(math.radians(heading))
        # accelerations in vehicle frame (g)
        ax = a_long / G + rng.gauss(0, 0.02)
        ay = v * yaw_rate / G + rng.gauss(0, 0.02)
        az = rng.gauss(0, 0.02) + 0.03 * math.sin(2 * math.pi * 14 * t) * min(1.0, v / 8.0)
        for kind, hs in hz:
            if hs not in hit_at and s >= hs:
                hit_at[hs] = t
                truth["bumps"].append({"kind": kind, "t_s": round(t, 2), "s_m": hs})
            if hs in hit_at:
                az += _bump(kind, t - hit_at[hs])
        if drop_t is not None and 0 <= t - drop_t < 0.06:
            az += 2.8  # phone dropped inside a moving vehicle; the vehicle keeps driving
        if impact_t is not None and 0 <= t - impact_t < 0.04:
            ax += -5.5
            az += 1.5
        if impact_t is not None and t - impact_t >= 0.04 and not stopped_after_crash:
            v = 0.0
            stopped_after_crash = True
        acc = _mv(R, [ax, ay, 1.0 + az])
        gyr = _mv(R, [rng.gauss(0, 0.6), rng.gauss(0, 0.6), math.degrees(yaw_rate) + rng.gauss(0, 0.6)])
        samples.append({"t": int(T0 + t * 1000), "ax": round(acc[0], 4), "ay": round(acc[1], 4),
                        "az": round(acc[2], 4), "gx": round(gyr[0], 3), "gy": round(gyr[1], 3),
                        "gz": round(gyr[2], 3)})
        n_samples += 1
        if len(samples) == BATCH:
            la, lo = offset(ORIGIN[0], ORIGIN[1], north + rng.gauss(0, 1.2), east + rng.gauss(0, 1.2))
            batches.append({"device_id": device_id, "trip_id": trip_id, "sent_at": samples[-1]["t"],
                            "gps": {"lat": round(la, 7), "lon": round(lo, 7),
                                    "speed_kmh": round(max(0.0, v * 3.6 + rng.gauss(0, 0.4)), 2),
                                    "heading": round(heading, 1)}, "samples": samples})
            samples = []
        t += dt
        end = (stopped_after_crash and t - impact_t > 12) or (not crash and s >= length_m - 100 and v == 0.0 and t > 20)
        if end or t > 400:
            break
    truth["synthetic"] = True
    return batches, truth


def done_dirs_names(done):
    return {n for (_, n) in done}


def _flat_batches(device_id, trip_id, seconds, accel_fn, speed_kmh_fn, seed=3, start_ms=None, loc=None):
    """Generic stationary/walking scenario builder: accel_fn(t)->(ax,ay,az) phone frame in g."""
    rng = random.Random(seed)
    batches, samples = [], []
    base = start_ms if start_ms is not None else T0
    la0, lo0 = loc or ORIGIN
    n = int(seconds * HZ)
    for i in range(n):
        tt = i / HZ
        ax, ay, az = accel_fn(tt, rng)
        samples.append({"t": int(base + tt * 1000), "ax": round(ax, 4), "ay": round(ay, 4), "az": round(az, 4),
                        "gx": round(rng.gauss(0, 0.5), 3), "gy": round(rng.gauss(0, 0.5), 3),
                        "gz": round(rng.gauss(0, 0.5), 3)})
        if len(samples) == BATCH:
            sp = speed_kmh_fn(tt)
            batches.append({"device_id": device_id, "trip_id": trip_id, "sent_at": samples[-1]["t"],
                            "gps": {"lat": la0, "lon": lo0, "speed_kmh": round(max(0, sp + rng.gauss(0, 0.3)), 2),
                                    "heading": 90.0}, "samples": samples})
            samples = []
    return batches


def cushion_drop(device_id="phone-demo", trip_id="drop-1"):
    """Phone lying still, then dropped on a cushion (3.8 g for ~60 ms), then still. SIMULATED."""
    def acc(t, rng):
        z = 1.0 + rng.gauss(0, 0.01)
        if 6.0 <= t < 6.06:
            z += 2.8
        return rng.gauss(0, 0.01), rng.gauss(0, 0.01), z
    return _flat_batches(device_id, trip_id, 20, acc, lambda t: 0.0, seed=11)


def walking_drop(device_id="phone-walk", trip_id="walk-1"):
    """Walking (4.5 km/h, step bounces) and the phone is dropped once (3.8 g), then walking resumes."""
    def acc(t, rng):
        z = 1.0 + 0.25 * math.sin(2 * math.pi * 1.8 * t) + rng.gauss(0, 0.03)
        if 6.0 <= t < 6.06:
            z += 2.8
        return rng.gauss(0, 0.05), rng.gauss(0, 0.05), z
    return _flat_batches(device_id, trip_id, 20, acc, lambda t: 4.5, seed=12)


def handling_shakes(device_id="phone-hand", trip_id="hand-1"):
    """Phone picked up, shaken and tossed lightly at a standstill: peaks up to ~2 g, never >3 g."""
    def acc(t, rng):
        z = 1.0 + rng.gauss(0, 0.01)
        if 4.0 <= t < 5.5:
            z += 0.9 * math.sin(2 * math.pi * 3 * t)
        return rng.gauss(0, 0.01) + (0.5 * math.sin(2 * math.pi * 2 * t) if 4 <= t < 5.5 else 0), rng.gauss(0, 0.01), z
    return _flat_batches(device_id, trip_id, 15, acc, lambda t: 0.0, seed=13)


def write_jsonl(batches, path):
    with open(path, "w") as f:
        for b in batches:
            f.write(json.dumps(b, separators=(",", ":")) + "\n")


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(l) for l in f if l.strip()]
