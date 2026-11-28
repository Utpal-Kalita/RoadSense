import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
from rs import sim
from rs.geo import geohash, haversine_m
from rs.processors import CrashProcessor, DriverProcessor, HazardProcessor

TRIPS = [("phone-a", "tA", dict(seed=1, brake_open_s=420, speeding=True, sharp_corner=True)),
         ("phone-c", "tC", dict(seed=3, cruise_kmh=38)),
         ("phone-d", "tD", dict(seed=4, cruise_kmh=42)),
         ("phone-b", "tB", dict(seed=2, brake_hazard=True))]


def run_trips(trips, H=None, D=None):
    H, D = H or HazardProcessor(), D or DriverProcessor()
    truths, cands = {}, []
    for dev, trip, kw in trips:
        bs, truth = sim.make_ride(dev, trip, **kw)
        truths[trip] = truth
        for b in bs:
            for m in H.on_batch(b):
                D.on_hazard(m)
            for m in D.on_batch(b):
                if m.get("_kind") == "hazard_candidate":
                    cands.append(m)
    return H, D, truths, cands


def run_crash(batches, C=None):
    C = C or CrashProcessor()
    out = []
    for b in batches:
        out += C.on_batch(b)
    return C, out


def test_geohash_known_vector():
    assert geohash(57.64911, 10.40744, 11) == "u4pruydqqvj"
    assert 10 < haversine_m(28.6139, 77.2090, 28.6140, 77.2090) < 12


def test_single_trip_gives_candidates_only():
    H, D, _, _ = run_trips(TRIPS[:1])
    assert len(H.clusters) == 2
    assert all(c["status"] == "candidate" for c in H.clusters)


def test_confirmation_needs_three_hits_from_two_trips():
    H, D, _, _ = run_trips(TRIPS[:3])
    assert [c["status"] for c in H.clusters] == ["confirmed", "confirmed"]
    assert all(c["hits"] >= 3 and len(c["trips"]) >= 2 for c in H.clusters)
    # one phone riding the road three times is NOT enough
    H2 = HazardProcessor()
    run_trips([("phone-x", f"t{i}", dict(seed=10 + i)) for i in range(3)], H=H2)
    assert all(c["status"] == "candidate" for c in H2.clusters)


def test_hazard_types_and_positions():
    H, *_ = run_trips(TRIPS[:3])
    assert sorted(c["type"] for c in H.clusters) == ["pothole", "speed_breaker"]
    # the two hazards are ~350 m apart along the route
    a, b = H.clusters
    assert 300 < haversine_m(a["lat"], a["lon"], b["lat"], b["lon"]) < 400


def test_orientation_independent_detection():
    """Random phone orientation per seed; bumps must be found for every orientation."""
    for seed in range(20, 26):
        H, *_ = run_trips([("p", "t", dict(seed=seed))])
        assert len(H.clusters) == 2, seed


def test_no_hazard_from_handling_at_standstill():
    H = HazardProcessor()
    for b in sim.handling_shakes():
        H.on_batch(b)
    assert H.clusters == []


def test_detection_rate_at_least_80_percent_on_simulated_rides():
    H, D, truths, _ = run_trips(TRIPS)
    inj_bumps = sum(len(t["bumps"]) for t in truths.values())
    found = sum(c["hits"] for c in H.clusters if c["source"] == "vertical")
    inj_brakes = sum(len(t["brakes"]) for t in truths.values())
    brakes = [e for e in D.events if e["event"] == "harsh_brake"]
    assert found / inj_bumps >= 0.8, (found, inj_bumps)
    assert len(brakes) / inj_brakes >= 0.8, (len(brakes), inj_brakes)
    # no extra clusters (false hazards) beyond the two injected
    assert len(H.clusters) == 2


def test_braking_before_confirmed_hazard_costs_no_points():
    H, D, _, _ = run_trips(TRIPS)
    b_events = [e for e in D.events if e["trip_id"] == "tB" and e["event"] == "harsh_brake"]
    tagged = [e for e in b_events if e["tag"] == "braked for hazard"]
    assert len(tagged) == 1 and tagged[0]["deduction"] == 0
    # same braking with the hazard NOT yet confirmed is deducted
    H2, D2, _, _ = run_trips([TRIPS[3]])
    ded = [e for e in D2.events if e["event"] == "harsh_brake" and e["deduction"] == 5]
    assert len(ded) >= 2


def test_score_rules():
    H, D, _, _ = run_trips(TRIPS)
    assert D.score["tC"] == 95 and D.score["tD"] == 95       # one harsh brake at the repeat-braking spot
    ev = {e["event"] for e in D.events if e["trip_id"] == "tA"}
    assert {"harsh_brake", "sharp_corner", "speeding"} <= ev
    assert D.score["tA"] == 100 - 5 - 5 - 4 - 2
    assert D.score["tB"] == 95                                # hazard brake free, spot brake costs 5
    assert all(0 <= s <= 100 for s in D.score.values())


def test_gentle_corner_is_not_sharp():
    _, D, *_ = run_trips([TRIPS[1]])
    assert not [e for e in D.events if e["event"] == "sharp_corner"]


def test_repeated_braking_spot_becomes_hazard_candidate_once():
    _, D, _, cands = run_trips(TRIPS[:3])
    assert len(cands) == 1
    assert cands[0]["type"] == "brake_spot" and len(cands[0]["trips"]) == 3


def test_crash_and_cushion_drop_fire_within_5_seconds():
    bs, truth = sim.make_ride("p", "c", seed=5, crash=True)
    _, out = run_crash(bs)
    pend = [a for a in out if a["status"] == "pending"]
    assert len(pend) == 1 and pend[0]["latency_ms"] < 5000 and pend[0]["peak_g"] > 3
    _, out2 = run_crash(sim.cushion_drop())
    assert [a for a in out2 if a["status"] == "pending"][0]["latency_ms"] < 5000


def test_alert_kind_separates_vehicle_impact_from_standstill_drop():
    bs, _ = sim.make_ride("p", "c", seed=5, crash=True)
    a = [x for x in run_crash(bs)[1] if x["status"] == "pending"][0]
    assert a["kind"] == "in_vehicle_impact" and a["speed_before_kmh"] > 10
    d = [x for x in run_crash(sim.cushion_drop())[1] if x["status"] == "pending"][0]
    assert d["kind"] == "impact_at_standstill" and d["speed_before_kmh"] < 3


def test_phone_drop_inside_a_moving_vehicle_raises_nothing():
    bs, truth = sim.make_ride("p", "dropcar", seed=6, drop_in_vehicle=True)
    assert truth["phone_drop"] is not None
    assert run_crash(bs)[1] == []


def test_known_limit_phone_drop_while_stopped_cannot_be_told_from_a_low_speed_impact():
    """By design (PRD demo trigger) a >3 g impact at a standstill raises a dashboard alert.
    This documents the false-positive case instead of hiding it."""
    out = run_crash(sim.cushion_drop())[1]
    assert out and out[0]["kind"] == "impact_at_standstill"


def test_known_limit_crash_is_missed_if_gps_keeps_reporting_motion():
    """False-negative case: if GPS never shows the vehicle stopping, no alert is raised."""
    bs, truth = sim.make_ride("p", "c", seed=5, crash=True)
    t_imp = sim.T0 + truth["crash"]["t_s"] * 1000
    for b in bs:
        if b["samples"][-1]["t"] > t_imp:
            b["gps"]["speed_kmh"] = 25.0
    assert run_crash(bs)[1] == []


def test_hard_braking_alone_does_not_raise_a_crash_alert():
    bs, _ = sim.make_ride("p", "hb", seed=7, brake_open_s=420)
    assert run_crash(bs)[1] == []


def test_no_false_crash_alerts_on_all_other_scenarios():
    scen = [sim.walking_drop(), sim.handling_shakes()]
    for _, trip, kw in TRIPS:
        scen.append(sim.make_ride("p", trip, **kw)[0])
    scen.append(sim.make_ride("p", "pothole-heavy", seed=8, cruise_kmh=60, speeding=True)[0])
    for bs in scen:
        assert run_crash(bs)[1] == []


def test_alert_cancel_and_raised_after_window():
    C = CrashProcessor()
    bs = sim.cushion_drop()
    out, cancelled = [], None
    for b in bs:
        out += C.on_batch(b)
        if out and cancelled is None:
            cancelled = C.cancel(b["device_id"])
    assert cancelled["status"] == "cancelled"
    assert [a["status"] for a in out] == ["pending"]          # never becomes 'raised'
    _, out2 = run_crash(sim.cushion_drop())
    assert [a["status"] for a in out2] == ["pending", "raised"]


def test_message_schema_and_traceability():
    bs, _ = sim.make_ride("phone-z", "trip-z", seed=1)
    b = bs[0]
    assert set(b) >= {"device_id", "trip_id", "sent_at", "gps", "samples"} and len(b["samples"]) == 25
    H, *_ = run_trips(TRIPS[:1])
    D = DriverProcessor()
    bs2 = sim.make_ride("phone-z", "trip-z", seed=1)[0]
    out = [m for b in bs2 for m in HazardProcessor().on_batch(b)]
    H = HazardProcessor()
    msgs = [m for b in bs2 for m in H.on_batch(b)]
    assert msgs and all(m["trace"]["device_id"] == "phone-z" and m["trace"]["trip_id"] == "trip-z" for m in msgs)


@pytest.mark.skipif(os.environ.get("RS_SKIP_KAFKA") == "1", reason="no broker")
def test_end_to_end_through_kafka_latency_and_sos():
    """Needs a Kafka broker on RS_KAFKA_BOOTSTRAP. Replays the synthetic phone-drop into Kafka, through
    the real consumers and the dashboard server, and checks SOS time and latency."""
    from fastapi.testclient import TestClient
    from rs.app import app
    with TestClient(app) as c:
        time.sleep(4)  # consumers join their groups
        c.post("/api/reset")
        assert c.post("/api/demo/run?scenario=cushion").status_code == 200
        deadline = time.time() + 40
        st = {}
        while time.time() < deadline:
            time.sleep(2)
            st = c.get("/api/state").json()
            if st["alerts"]:
                break
        assert st["alerts"], "no SOS alert came through Kafka"
        a = st["alerts"][0]
        assert a["latency_ms"] < 5000
        assert st["latency"]["p95"] < 2000, st["latency"]



def test_scram_conf_and_group_prefix(monkeypatch):
    import importlib
    monkeypatch.setenv("RS_BUS", "memory")
    monkeypatch.setenv("RS_TOPIC_PREFIX", "ws_")
    monkeypatch.setenv("RS_KAFKA_SECURITY", "SASL_PLAINTEXT")
    monkeypatch.setenv("RS_KAFKA_SASL_MECH", "SCRAM-SHA-512")
    monkeypatch.setenv("RS_KAFKA_USER", "u")
    monkeypatch.setenv("RS_KAFKA_PASSWORD", "p")
    from rs import kafkaio as K
    K = importlib.reload(K)
    c = K._conf()
    assert c["sasl_mechanism"] == "SCRAM-SHA-512" and c["security_protocol"] == "SASL_PLAINTEXT"
    assert K.RAW == "ws_raw-telemetry" and K.GROUP_PREFIX == "ws_"
    K.consumer([K.RAW], "svc-a")
    assert "ws_svc-a" in K._mem.groups
