# RoadSense backend (Condense build)
Written new inside the Configure 2026 build window. Synthetic data only. No real-road safety claims.
Deterministic threshold logic, not AI. Crash alerts are dashboard-only (pending/cancelled), nothing is sent.
Partial vs PRD: no pothole vs speed-breaker shape classification, no gyro preprocessing, no geohash-8 (15 m distance merge), "before the hazard" is distance-only.
Kafka adapter env names (BOOTSTRAP_SERVERS, INPUT_TOPIC) are unverified against Condense.
