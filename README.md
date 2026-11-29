# RoadSense

Turn any smartphone in a moving vehicle into a live road-safety sensor. One stream of accelerometer,
gyroscope and GPS data goes through an event bus (Kafka when run against a broker, designed for Condense managed Kafka; the hosted demo uses an in-memory bus) and powers:

1. a crowdsourced **road-hazard map** (candidate, then confirmed when several trips agree),
2. a per-trip **driver safety score** that does not blame drivers for potholes,
3. **crash detection** with a dashboard SOS alert and a 10 second "I'm OK" cancel.

Built for Configure 2026 (Condense x Bosch MPS), team CFG-94EE.

## Build status and disclosure (as of Nov 28, 2026)

- **Local prototype, written Nov 27 (before the Configure build window opened Nov 28 00:00).** The code in this repo is that prototype. It runs against a local Apache Kafka 3.9 broker and has local tests (`tests/test_rs.py`) on simulated rides only.
- **Condense deployment: not completed.** Workspace access arrived late on 28 Nov. The Kafka SASL login was rejected and the connector deployment (`roadsense-scorer`) is in an error state. No Kafka broker or Condense pipeline is running for this project. The hosted demo uses an in-memory event bus with the same event flow (source in `cloudflare/`). An organizer replied on Discord (28 Nov, 9:39 PM IST) that a rebuild on Condense and a fully disclosed restart were allowed; that is a Discord clarification, not a guarantee of eligibility.
- The original product requirements are in `docs/PRD.txt` (unmodified, dated Nov 27). It describes the target; this README describes what exists.
- Hosted demo (synthetic rides, free tier, no uptime promise): https://roadsense.roadsense-demo.workers.dev . It runs on an in-memory bus, not Kafka. Backup: https://roadsense-demo.onrender.com .

## Honest status

- All demo rides in this repo are **synthetic** (`rs/sim.py`) and labelled as simulated in the UI. The injected
  events are recorded as ground truth so detection is scored against what was actually put in.
- Detection is **rule-based with fixed thresholds**, not machine learning, and not certified for safety use.
- Nothing here is tuned or validated on real roads. Accuracy numbers below are on simulated rides only.
- Crash alerts appear on the dashboard only. Nothing is sent to emergency services or any outside channel, even after the 10 second window (the status then reads "raised", not "sent").
- Crash rule limits, tested and documented: a phone dropped **while stopped** looks like an impact and raises a dashboard alert (that is the demo trigger, not a real crash). A phone dropped inside a moving vehicle raises nothing. A real crash is missed if GPS never shows the vehicle stopping.
- The capture page (`/capture`) streams a real phone. It has not been field-tested by the builder.

## Pipeline

```mermaid
flowchart LR
  P[phone capture page or replayer] --> G[gateway /ingest]
  G --> R[(raw-telemetry<br/>key: device_id)]
  R --> H[hazard-detector]
  R --> D[driver-scorer]
  R --> C[crash-detector]
  H --> RH[(road-hazards<br/>key: geohash)]
  RH --> D
  D --> TS[(trip-scores<br/>key: trip_id)]
  C --> SA[(sos-alerts<br/>key: device_id)]
  RH --> W[dashboard websocket]
  TS --> W
  SA --> W
```

(The original architecture picture, `docs/architecture.png`, is not in this GitHub copy yet. The diagram above and the text diagram below show the same flow.)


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
# open http://localhost:8100 (landing page) or /dashboard and press "Run simulated trips"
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
