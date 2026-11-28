# RoadSense demo script (DRAFT, needs the user's approval, nothing rendered)

Structure: illustrated scenario first, then the live demo. Subtitles must not cover the app.
Every ride on screen is simulated, and the video says so.

## Part 1. Illustrated (about 35 s)
1. Illustration (drawn, labelled "illustrated scenario"): a car passes a pothole, the driver brakes hard, and later a phone in the car feels a heavy impact. Narration: "Picture a car on a rough road. A phone in it already has an accelerometer and GPS."
2. Narration: "RoadSense sends that motion and location through Kafka. Three separate services read the same stream: one maps hazards, one scores driving fairly, one watches for impacts."
3. Show docs/architecture.png.

## Part 2. Live demo, all simulated (about 90 s)
4. On screen: dashboard, "Simulated rides" badge, "Kafka bus" badge. Narration: "Everything you will see is a simulated ride with known events, replayed through a real Kafka topic."
5. Press "Run simulated trips". Narration: "Four trips pass the same road. After one trip the bump is only a candidate. When several trips agree, it becomes confirmed."
6. Point at trip scores. Narration: "One driver braked just before the confirmed pothole. The score does not punish that. Fixed rules, no machine learning."
7. Point at the pipeline card. Narration: "In this run the median time from the last sensor reading to the screen was 12 milliseconds." (Re-measure on the final take and speak only the recorded number.)
8. Press "Simulated vehicle impact". Narration: "A hard impact, then stillness, in a moving vehicle. The dashboard shows a pending alert with ten seconds to cancel."
9. Wait for "raised". Narration: "After ten seconds it reads raised. That means shown on this dashboard. Nothing is sent to anyone."
10. Press "Simulated phone drop (stopped)". Narration: "Here is a limit. A phone dropped while stopped looks the same to this rule, so it also raises an alert. That is a false positive."
11. Press "Simulated drop while driving". Narration: "A drop inside a moving car raises nothing."

## Part 3. Limits and close (about 25 s)
12. Narration: "Limits: all data here is simulated. Detection uses fixed thresholds and is not validated on real roads. A real crash would be missed if the GPS never shows the vehicle stopping. It is not a safety product."
13. Narration: "What exists today: a working local pipeline on Kafka, three independent services, a live dashboard and a phone capture page. Hosting it on Condense is planned, not done."

## Do not say
- zero false alerts, "sent" an SOS, AI or ML detection, any accuracy or safety claim about real roads.
- anything implying Condense is integrated until a Condense workspace actually exists and is recorded on camera.
- "the brief" or any reference to the competition prompt.
- if the capture page is shown, say whether the data is a real phone or an emulated one.

Approx. spoken words: 340 (about 2 min at a calm pace; recount after approval edits).
