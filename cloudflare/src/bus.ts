// In-process message bus replacing Kafka. Same topology as rs/services.py + rs/app.py:
//   raw-telemetry -> hazard / driver / crash processors; road-hazards -> driver (on_hazard); every topic -> dashboard state.
import { geohash } from "./geo";
import { CrashProcessor, DriverProcessor, HazardProcessor, Msg } from "./processors";

export const RAW = "raw-telemetry", HAZARDS = "road-hazards", SCORES = "trip-scores", SOS = "sos-alerts";

export interface DemoState { running: boolean; started: number; scenario?: string }
export interface Snapshot {
  hazards: Record<string, Msg>; vehicles: Record<string, Msg>; scores: Record<string, Msg>; alerts: Record<string, Msg>;
  latency: number[]; events: Msg[]; demo: DemoState;
}
export type Event = { kind: string; data?: Msg; latency_ms?: number };

export function emptySnapshot(): Snapshot {
  return { hazards: {}, vehicles: {}, scores: {}, alerts: {}, latency: [], events: [], demo: { running: false, started: 0 } };
}

export class Bus {
  state: Snapshot = emptySnapshot();
  hazard = new HazardProcessor();
  driver = new DriverProcessor();
  crash = new CrashProcessor();
  out: (ev: Event) => void = () => {};
  now: () => number = () => Date.now();

  private latMs(m: Msg, topic: string): number | null {
    const now = this.now();
    if (topic === RAW && m.samples && m.samples.length) return now - m.samples[m.samples.length - 1].t;
    const src = m.sent_at || (m.trace || {}).sent_at;
    return src ? now - src : null;
  }

  private apply(topic: string, m: Msg): Event | null {
    const s = this.state;
    let ev: Event;
    if (topic === RAW) {
      if (m.cancel) return null;
      const g = m.gps;
      s.vehicles[m.device_id] = { device_id: m.device_id, trip_id: m.trip_id, lat: g.lat, lon: g.lon, speed_kmh: g.speed_kmh,
        heading: g.heading ?? null, seen: this.now(), simulated: !!m.synthetic_or_replayed };
      ev = { kind: "vehicle", data: s.vehicles[m.device_id] };
    } else if (topic === HAZARDS) {
      s.hazards[m.hazard_id] = m; ev = { kind: "hazard", data: m };
    } else if (topic === SCORES) {
      s.scores[m.trip_id] = { trip_id: m.trip_id, device_id: m.device_id, score: m.score };
      s.events.unshift(m); if (s.events.length > 60) s.events.length = 60;
      ev = { kind: "score", data: m };
    } else {
      s.alerts[m.alert_id] = m; ev = { kind: "sos", data: m };
    }
    let lat = this.latMs(m, topic);
    if (topic === SOS && m.status !== "pending") lat = null;
    if (lat !== null && lat > -2000 && lat < 60000) {
      s.latency.push(Math.round(lat)); if (s.latency.length > 200) s.latency.shift();
      ev.latency_ms = Math.round(lat);
    }
    return ev;
  }

  publish(topic: string, m: Msg): void {
    const ev = this.apply(topic, m);
    if (ev) this.out(ev);
    if (topic === RAW) {
      if (!m.cancel) {
        for (const h of this.hazard.on_batch(m as never)) this.publish(HAZARDS, h);
        for (const r of this.driver.on_batch(m as never)) {
          if (r._kind === "hazard_candidate") {
            const gh = geohash(r.lat, r.lon, 8);
            this.publish(HAZARDS, { hazard_id: "bs-" + gh, type: "brake_spot", lat: Math.round(r.lat * 1e6) / 1e6,
              lon: Math.round(r.lon * 1e6) / 1e6, geohash: gh, hits: r.hits, trips: r.trips, status: "candidate",
              source: "repeated-harsh-braking", passes: 0, confidence: null, updated_at: this.now(), trace: r.trace,
              sent_at: r.trace.sent_at });
          } else this.publish(SCORES, r);
        }
      }
      for (const a of this.crash.on_batch(m as never)) this.publish(SOS, a);
    } else if (topic === HAZARDS && m.hazard_id) {
      this.driver.on_hazard(m);
    }
  }

  reset(): void {
    const demo = this.state.demo;
    this.state = emptySnapshot(); this.state.demo = demo;
    // Reset view also clears detector history so a fresh demo run starts clean (the Python app only cleared the view).
    this.hazard = new HazardProcessor(); this.driver = new DriverProcessor(); this.crash = new CrashProcessor();
    this.out({ kind: "reset" });
  }

  stats() {
    const lat = [...this.state.latency].sort((a, b) => a - b);
    if (!lat.length) return null;
    return { n: lat.length, p50: lat[Math.floor(lat.length / 2)], p95: lat[Math.min(lat.length - 1, Math.floor(lat.length * 0.95))], max: lat[lat.length - 1] };
  }
}
