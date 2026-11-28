# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Primary: hackathon judges (Configure 2026, Condense × Bosch MPS) who watch a roughly two-minute demo and then poke at the live app. They should judge it as real fleet software: the interface is designed for a fleet operator monitoring vehicles, tuned so a judge sees the cause-and-effect within ten seconds: a vehicle moves, a hazard appears, more trips confirm it, the driver score responds, a crash alert counts down.
Secondary: a passenger in a moving vehicle using the phone capture page, set up before the ride and not touched while driving.

## Product Purpose
Turn any smartphone in a moving vehicle into a live road-safety sensor. One stream of accelerometer, gyroscope and GPS data goes through Kafka and powers three services: a crowdsourced road-hazard map, a per-trip driver safety score, and crash detection with a dashboard alert and a 10 second cancel. Success: a judge understands where vehicles are, where hazards are, and whether anyone is at risk, at a glance.

## Positioning
Hazards are confirmed only when several distinct trips agree (candidate → confirmed), and the driver score is context-aware: a hard brake just before a confirmed hazard costs nothing ("braked for hazard"). Bad roads are not counted as bad driving.

## Operating Context
Live demo on a laptop or projector; simulated rides are replayed through Kafka from the dashboard's scenario buttons; a phone may stream real data through the capture page over HTTPS. Pages: landing (/), dashboard (/dashboard), capture (/capture). Backend: FastAPI gateway, Kafka topics raw-telemetry, road-hazards, trip-scores, sos-alerts; dashboard reads /api/state and a WebSocket /ws.

## Capabilities and Constraints
- Detection is rule-based with fixed thresholds (README table), not machine learning, not validated on real roads.
- Hazard confirmed at 3+ hits from 2+ distinct trips within 15 m; confidence shown after 5 passes.
- Score starts at 100: −5 harsh brake, −3 harsh acceleration, −4 sharp corner, −2 per 10 s speeding; 0 when braking for a confirmed hazard.
- Crash: >3 g then stillness → pending; 10 s cancel window; then "raised" on the dashboard only.
- Stack: plain HTML/CSS/JS served by FastAPI, Leaflet + OpenStreetMap tiles, no build step.
- Condense managed Kafka hosting is planned, not done.

## Brand Commitments
Name: RoadSense. Event: Configure 2026, Condense × Bosch MPS, team CFG-94EE.

## Evidence on Hand
Working local prototype, tests on simulated rides (tests/test_rs.py), live dashboard with simulated scenarios, phone capture page. No real-road data, no customers, no testimonials, no accuracy figures: never fabricate any.

## Product Principles
1. Show the cause and effect live; the map is the centrepiece.
2. Honest by default: simulated data is labelled, alerts are never described as sent, limits are stated.
3. Context before blame: road conditions explain driver events.
4. Glanceable for an operator: status, risk and location first, detail on demand.

## Accessibility & Inclusion
Status must never rely on colour alone (labels with every coloured state). Capture page must be usable with large touch targets before a ride starts.
