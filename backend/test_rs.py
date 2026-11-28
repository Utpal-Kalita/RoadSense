from rscore import Core
def ev(trip, t, lat=26.1, lon=91.7, sp=40, **k):
    d = dict(device_id="d"+trip, trip_id=trip, t=t, lat=lat, lon=lon, speed_kmh=sp, vz=0, ax=0, ay=0, gz=0, amag=1)
    d.update(k); return d
c = Core(); o = []
for trip in ("A", "B", "C"):
    o += c.process(ev(trip, 0, vz=0.8))
st = [x["status"] for x in o]
assert st == ["candidate", "candidate", "confirmed"], st
b = c.process(ev("D", 1000, lat=26.10015, ax=-0.5)) + c.process(ev("D", 1400, lat=26.10015, ax=-0.5))
assert b and b[0]["tag"] == "braked_for_hazard" and b[0]["deduction"] == 0, b
c2 = Core(); r = []
for t in (0, 400): r += c2.process(ev("E", t, lat=26.2, ax=-0.5))
assert r[0]["deduction"] == 5 and r[0]["score"] == 95, r
r = []
for t in range(0, 22000, 1000): r += c2.process(ev("F", t, sp=60))
assert sum(x["deduction"] for x in r) == 4, r
k = Core(); k.process(ev("G", 0, amag=4.5))
s = k.process(ev("G", 3000, sp=1))
assert s and s[0]["status"] == "pending" and s[0]["delivery"] == "dashboard_only", s
assert k.cancel("dG", 4000)[0]["status"] == "cancelled"
k2 = Core(); k2.process(ev("H", 0, amag=4.5))
assert k2.process(ev("H", 12000, sp=1)) == []
print("ALL TESTS PASS")
