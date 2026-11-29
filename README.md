# RoadSense

Road-hazard telemetry, trip scoring and crash-candidate alerts from simulated phone motion data. Built for Configure 2026 (Condense x Bosch MPS), team CFG-94EE, solo. All data is synthetic. Detection uses fixed thresholds, not machine learning, and has not been validated on real roads. This is not a safety product.

## What runs where

| Part | Where | Status |
| --- | --- | --- |
| `connector/` roadsense-scorer: Python transform connector reading a raw telemetry topic and writing three output topics (road-hazards, trip-scores, sos-alerts) | Condense workspace `motivationhustlers4`, pipeline connector version 1.0.4, managed Kafka | Running. Judges: the workspace is the organizers' own (created by an organizer account, organizer accounts are Environment Admins) |
| `viewer/` read-only page of records copied from the Condense output topics | Cloudflare Worker | A snapshot, not a live stream. Banner shows when it was pulled |
| `rs/`, `web/` simulated-ride dashboard (hazards, scores, crash and SOS) | Cloudflare Worker demo | Separate from Condense. Runs simulated rides on an in-memory bus, no Kafka. Not connected to Condense |

![architecture](docs/architecture.png)

## Disclosure

- On November 27, before the build window opened, I wrote a local prototype of the backend and dashboard on a local Kafka broker, using an AI coding assistant. The commits keep their real timestamps in this repository (`rs/`, `web/`, `tests/`).
- On November 28 the organizers replied on Discord that a fully disclosed restart was allowed. Inside the window I rebuilt the pipeline on Condense as a new Python scoring connector (`connector/`).
- The dashboard frontend was designed with Claude, an AI coding tool, and is reused. The backend and the connector were written with an AI coding assistant. I worked solo.
- The simulated-ride dashboard is not wired to Condense. The viewer page is a copy of topic records.
- Alerts are dashboard-only. Nothing is sent to anyone. Crash alerts read "raised", never "sent".

## Connector

`connector/rscore.py` holds the fixed-threshold rules. `connector/main.py` reads `INPUT_TOPIC` and writes the three output topics. A record that is not valid JSON is skipped and logged and the connector keeps running. Run the rule tests with `python3 connector/test_rs.py`.

Limits against the PRD: no pothole vs speed-breaker shape classification, no gyro preprocessing, no geohash-8 merge (distance merge instead), "before the hazard" is distance-only.

## Honest status

- All demo rides in this repo are **synthetic** (`rs/sim.py`) and labelled as simulated in the UI. The injected
  events are recorded as ground truth so detection is scored against what was actually put in.
- Detection is **rule-based with fixed thresholds**, not machine learning, and not certified for safety use.
- Nothing here is tuned or validated on real roads. Accuracy numbers below are on simulated rides only.
- Crash alerts appear on the dashboard only. Nothing is sent to emergency services or any outside channel, even after the 10 second window (the status then reads "raised", not "sent").
- Crash rule limits, tested and documented: a phone dropped **while stopped** looks like an impact and raises a dashboard alert (that is the demo trigger, not a real crash). A phone dropped inside a moving vehicle raises nothing. A real crash is missed if GPS never shows the vehicle stopping.
- The capture page (`/capture`) streams a real phone. It has not been field-tested by the builder.

## Pipeline


```
phone (capture page) or replayer ---> gateway /ingest ---> raw-telemetry  (key: device_id)
                                                              |
        +-----------------------------+------------------------+
        v                             v                        v
  hazard-detector              driver-scorer             crash-detector       (3 independent consumer groups)
        |                             |   ^                    |
        v                             v   | confirmed hazards  v
   road-hazards  ------------>  trip-scores                sos-alerts
 (key: geohash)  (also read by the scorer)  (key: trip_id)  (key: device_id)
        \______________________ dashboard (websocket) ______________________/
```

Topics: `raw-telemetry`, `road-hazards`, `trip-scores`, `sos-alerts`. Every message carries device id, trip id and
timestamp so an alert traces back to raw data. Only an anonymous device id is stored.

Message in `raw-telemetry` (one batch per message, 25 samples at 50 Hz = 500 ms):

```json
{"device_id":"phone-a1","trip_id":"trip-1","sent_at":1764316800500,
 "gps":{"lat":28.6139,"lon":77.2090,"speed_kmh":32.4,"heading":118},
 "samples":[{"t":1764316800000,"ax":0.02,"ay":-0.11,"az":0.98,"gx":1.2,"gy":0.4,"gz":-3.1}]}
```

## Detection rules (all in `rs/processors.py`)

| Feature | Rule |
| --- | --- |
| Gravity | Slow low-pass estimate (updated only while the phone is quiet); "vertical" is the component along it, so phone orientation does not matter |
| Hazard candidate | 1 s window, evaluated every 200 ms: vertical swing above 0.6 g and GPS speed above 10 km/h. Dip then spike within 250 ms is a pothole, slower rise and fall is a speed breaker |
| Hazard confirmed | Hits within 15 m merge; confirmed at 3+ hits from 2+ distinct trips. Confidence = passes with a hit / all passes, shown after 5 passes |
| Forward axis | Learned from correlation between horizontal acceleration and GPS speed change |
| Harsh braking | Forward deceleration above 0.4 g for 300 ms, or GPS speed drop above 12 km/h in 1 s |
| Harsh acceleration | Forward acceleration above 0.35 g for 300 ms |
| Sharp cornering | Lateral acceleration above 0.4 g, or yaw rate above 30 deg/s when faster than 20 km/h |
| Speeding | Above 50 km/h (configurable) for more than 10 s |
| Score | Start 100. -5 brake, -3 acceleration, -4 corner, -2 per 10 s of speeding, floor 0 |
| Context rule | A harsh brake within 40 m before a confirmed hazard ahead costs nothing and is tagged "braked for hazard" |
| Reverse link | 3+ harsh brakes at one spot from different trips with no known hazard publish a new `brake_spot` candidate |
| Crash | Magnitude above 3 g, then within 10 s GPS speed under 3 km/h and about 1 s of stillness: the alert goes `pending` and is tagged `in_vehicle_impact` or `impact_at_standstill`. If the rider does not cancel in 10 s it becomes `raised` (dashboard only, nothing is sent) |

## Run it

```bash
pip install -r requirements.txt
# Kafka: any broker. Locally, Apache Kafka 3.9 in KRaft mode works. For Condense set:
#   RS_KAFKA_BOOTSTRAP, RS_KAFKA_SECURITY (e.g. SASL_SSL), RS_KAFKA_SASL_MECH, RS_KAFKA_USER, RS_KAFKA_PASSWORD
#   (and RS_TOPIC_PREFIX if topic names differ). Credentials come from the environment only.
uvicorn rs.app:app --host 0.0.0.0 --port 8100     # gateway + dashboard + the three consumers
# open http://localhost:8100 and press "Run simulated trips"
python -m rs.replay rides/sample.jsonl             # replay a recorded or synthetic ride at real speed
python -m rs.services hazard|driver|crash          # or run each consumer as its own process
pytest tests                                       # RS_SKIP_KAFKA=1 skips the live-broker test
```

The capture page needs HTTPS on a phone (browser sensor APIs). On iPhone Safari a tap grants motion access.
A passenger should hold the phone, never the driver.

## Tests

`tests/test_rs.py` runs the detectors on simulated rides with known injected events: orientation independence,
confirmation rules, the braked-for-hazard rule, repeated-braking reverse link, crash and phone-drop alerts under
5 s, no alert for a walking phone drop, handling shakes, a drop inside a moving car, hard braking or normal rides,
the alert kind (vehicle impact vs standstill drop), the two known limits above, and an end-to-end run through a real Kafka
broker with latency measured at the dashboard.
