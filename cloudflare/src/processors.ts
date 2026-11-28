// Rule-based streaming detectors (port of rs/processors.py). No ML: fixed thresholds on short windows.
// Accelerations are in g. Phone orientation is unknown, so gravity is estimated with a slow
// low-pass filter and "vertical" is the component along it.
import { angle_diff, bearing_deg, geohash, haversine_m } from "./geo";

export const HAZARD_SWING_G = 0.6;
export const HAZARD_MIN_KMH = 10.0;
export const HAZARD_REFRACTORY_S = 1.5;
export const CLUSTER_M = 15.0;
export const CONFIRM_HITS = 3, CONFIRM_TRIPS = 2;
export const CONF_MIN_PASSES = 5;
export const BRAKE_G = 0.4, ACCEL_G = 0.35, CORNER_G = 0.4, YAW_DPS = 30.0;
export const EVENT_MIN_S = 0.3;
export const SPEED_LIMIT_KMH = 50.0, SPEEDING_S = 10.0;
export const DED_BRAKE = 5, DED_ACCEL = 3, DED_CORNER = 4, DED_SPEED10 = 2;
export const HAZARD_AHEAD_M = 40.0;
export const BRAKESPOT_TRIPS = 3;
export const CRASH_G = 3.0;
export const CRASH_CONFIRM_S = 10.0;
export const CRASH_STILL_KMH = 3.0;
export const SOS_CANCEL_S = 10.0;

type V3 = number[];
const norm = (v: V3) => Math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2);
const round = (x: number, n: number) => { const p = 10 ** n; return Math.round(x * p) / p; };
const sum = (a: number[]) => a.reduce((s, x) => s + x, 0);

export interface Sample { t: number; ax: number; ay: number; az: number; gx: number; gy: number; gz: number }
export interface Gps { lat: number; lon: number; speed_kmh: number; heading?: number }
export interface Batch {
  device_id: string; trip_id: string; gps: Gps; samples: Sample[];
  sent_at?: number; cancel?: boolean; synthetic_or_replayed?: boolean;
}
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Msg = Record<string, any>;

interface Cond { t: number; vdyn: number; h: V3; hmag: number; amag: number; yaw: number; fwd?: number | null; lat?: number | null }

export class Tracker {
  static ALPHA = 0.995;
  g: V3 | null = null;
  fwd_acc: V3 = [0, 0, 0];
  prev_speed: number | null = null;
  prev_batch_t: number | null = null;
  speed_hist: [number, number][] = [];

  forward_axis(): V3 | null {
    const n = norm(this.fwd_acc);
    return n < 0.5 ? null : this.fwd_acc.map((c) => c / n);
  }

  feed(batch: Batch): Cond[] {
    const gps = batch.gps, samples = batch.samples;
    if (this.g === null) {
      const n = samples.length;
      this.g = (["ax", "ay", "az"] as const).map((k) => sum(samples.map((s) => s[k])) / n);
    }
    const out: Cond[] = [];
    for (const s of samples) {
      const a: V3 = [s.ax, s.ay, s.az];
      const amag = norm(a);
      if (Math.abs(amag - 1.0) < 0.12) {
        this.g = this.g!.map((gi, i) => Tracker.ALPHA * gi + (1 - Tracker.ALPHA) * a[i]);
      }
      const g = this.g!;
      const gn = norm(g) || 1.0;
      const ghat = g.map((c) => c / gn);
      const dyn = [0, 1, 2].map((i) => a[i] - g[i]);
      const vdyn = sum([0, 1, 2].map((i) => dyn[i] * ghat[i]));
      const h = [0, 1, 2].map((i) => dyn[i] - vdyn * ghat[i]);
      const yaw = s.gx * ghat[0] + s.gy * ghat[1] + s.gz * ghat[2];
      out.push({ t: s.t, vdyn, h, hmag: norm(h), amag, yaw });
    }
    const t_ms = samples[samples.length - 1].t;
    const speed = gps.speed_kmh;
    if (this.prev_speed !== null && this.prev_batch_t !== null) {
      const dt = (t_ms - this.prev_batch_t) / 1000.0;
      if (dt > 0.2) {
        const acc_gps = (speed - this.prev_speed) / 3.6 / dt;
        if (Math.abs(acc_gps) > 0.3) {
          const mh = [0, 1, 2].map((i) => sum(out.map((o) => o.h[i])) / out.length);
          this.fwd_acc = this.fwd_acc.map((v, i) => v + mh[i] * acc_gps);
        }
      }
    }
    this.prev_speed = speed; this.prev_batch_t = t_ms;
    this.speed_hist.push([t_ms, speed]);
    if (this.speed_hist.length > 40) this.speed_hist.shift();
    const f = this.forward_axis();
    for (const o of out) {
      if (f === null) { o.fwd = null; o.lat = null; }
      else {
        const fw = sum([0, 1, 2].map((i) => o.h[i] * f[i]));
        o.fwd = fw;
        o.lat = norm([0, 1, 2].map((i) => o.h[i] - fw * f[i]));
      }
    }
    return out;
  }

  speed_drop_1s(t_ms: number): number {
    let best = 0.0;
    const cur = this.speed_hist[this.speed_hist.length - 1][1];
    for (const [ts, sp] of this.speed_hist) {
      if (0 < t_ms - ts && t_ms - ts <= 1100) best = Math.max(best, sp - cur);
    }
    return best;
  }
}

function meta(batch: Batch, t: number): Msg {
  return { device_id: batch.device_id, trip_id: batch.trip_id, t, sent_at: batch.sent_at ?? null };
}

interface Cluster {
  id: string; lat: number; lon: number; hits: number; trips: Set<string>; votes: Record<string, number>;
  type: string; status: string; hit_passes: number; miss_passes: number; source: string;
}

export class HazardProcessor {
  trk: Record<string, Tracker> = {};
  buf: Record<string, [number, number][]> = {};
  since_eval: Record<string, number> = {};
  last_flag: Record<string, number> = {};
  clusters: Cluster[] = [];
  open_pass = new Map<string, boolean>();
  next_id = 1;

  private find(lat: number, lon: number): Cluster | null {
    let best: Cluster | null = null, bd = 1e9;
    for (const c of this.clusters) {
      const d = haversine_m(lat, lon, c.lat, c.lon);
      if (d <= CLUSTER_M && d < bd) { best = c; bd = d; }
    }
    return best;
  }

  private msg(c: Cluster, m: Msg): Msg {
    return {
      hazard_id: c.id, type: c.type, lat: round(c.lat, 6), lon: round(c.lon, 6),
      geohash: geohash(c.lat, c.lon, 8), hits: c.hits, trips: [...c.trips].sort(),
      status: c.status, source: c.source, passes: c.hit_passes + c.miss_passes,
      confidence: HazardProcessor.confidence(c), updated_at: Date.now(), trace: m,
    };
  }

  static confidence(c: Cluster): number | null {
    const p = c.hit_passes + c.miss_passes;
    if (p < CONF_MIN_PASSES) return null;
    return round(c.hit_passes / p, 2);
  }

  add_hit(lat: number, lon: number, trip: string, htype: string, source = "vertical"): Cluster {
    let c = this.find(lat, lon);
    if (c === null) {
      c = { id: `hz-${this.next_id}`, lat, lon, hits: 0, trips: new Set(), votes: {}, type: htype,
            status: "candidate", hit_passes: 0, miss_passes: 0, source };
      this.next_id += 1;
      this.clusters.push(c);
    }
    const n = c.hits;
    c.lat = (c.lat * n + lat) / (n + 1);
    c.lon = (c.lon * n + lon) / (n + 1);
    c.hits += 1;
    c.trips.add(trip);
    c.votes[htype] = (c.votes[htype] ?? 0) + 1;
    // python max(dict, key=dict.get): first key with the max value
    let bt = c.type, bv = -1;
    for (const k of Object.keys(c.votes)) if (c.votes[k] > bv) { bt = k; bv = c.votes[k]; }
    c.type = bt;
    const key = `${trip}|${c.id}`;
    if (this.open_pass.has(key)) this.open_pass.set(key, true);
    if (c.status === "candidate" && c.hits >= CONFIRM_HITS && c.trips.size >= CONFIRM_TRIPS) c.status = "confirmed";
    return c;
  }

  private update_passes(batch: Batch): Cluster[] {
    const gps = batch.gps;
    if (gps.speed_kmh < HAZARD_MIN_KMH) return [];
    const out: Cluster[] = [];
    const trip = batch.trip_id;
    for (const c of this.clusters) {
      const d = haversine_m(gps.lat, gps.lon, c.lat, c.lon);
      const key = `${trip}|${c.id}`;
      if (d <= CLUSTER_M * 2) {
        if (!this.open_pass.has(key)) this.open_pass.set(key, false);
      } else if (this.open_pass.has(key)) {
        const hit = this.open_pass.get(key)!;
        this.open_pass.delete(key);
        if (hit) c.hit_passes += 1; else c.miss_passes += 1;
        out.push(c);
      }
    }
    return out;
  }

  on_batch(batch: Batch): Msg[] {
    if (!batch.samples || !batch.samples.length) return [];
    const dev = batch.device_id;
    const trk = (this.trk[dev] ??= new Tracker());
    const buf = (this.buf[dev] ??= []);
    const out: Msg[] = [];
    const gps = batch.gps;
    for (const s of trk.feed(batch)) {
      buf.push([s.t, s.vdyn]);
      if (buf.length > 50) buf.shift();
      this.since_eval[dev] = (this.since_eval[dev] ?? 0) + 1;
      if (buf.length < 50 || this.since_eval[dev] < 10) continue;
      this.since_eval[dev] = 0;
      const vals = buf.map((x) => x[1]);
      const swing = Math.max(...vals) - Math.min(...vals);
      if (swing <= HAZARD_SWING_G || gps.speed_kmh <= HAZARD_MIN_KMH) continue;
      if (s.t - (this.last_flag[dev] ?? -1e12) < HAZARD_REFRACTORY_S * 1000) continue;
      this.last_flag[dev] = s.t;
      let imin = 0, imax = 0;
      for (let i = 1; i < vals.length; i++) { if (vals[i] < vals[imin]) imin = i; if (vals[i] > vals[imax]) imax = i; }
      const gap_ms = Math.abs(buf[imax][0] - buf[imin][0]);
      const htype = gap_ms < 250 ? "pothole" : "speed_breaker";
      const c = this.add_hit(gps.lat, gps.lon, batch.trip_id, htype);
      out.push(this.msg(c, meta(batch, s.t)));
    }
    for (const c of this.update_passes(batch)) {
      out.push(this.msg(c, meta(batch, batch.samples[batch.samples.length - 1].t)));
    }
    return out;
  }
}

export class DriverProcessor {
  trk: Record<string, Tracker> = {};
  run: Record<string, { brake: number; accel: number; corner: number; cool: Record<string, number> }> = {};
  score: Record<string, number> = {};
  hazards: Record<string, Msg> = {};
  events: Msg[] = [];
  brake_hits: [number, number, string][] = [];
  spot_emitted = new Set<string>();
  speeding_since: Record<string, number> = {};
  speeding_paid: Record<string, number> = {};

  on_hazard(msg: Msg) { this.hazards[msg.hazard_id] = msg; }

  private near_hazard_ahead(lat: number, lon: number, heading: number): Msg | null {
    for (const h of Object.values(this.hazards)) {
      if (h.status !== "confirmed") continue;
      const d = haversine_m(lat, lon, h.lat, h.lon);
      if (d <= HAZARD_AHEAD_M && angle_diff(bearing_deg(lat, lon, h.lat, h.lon), heading) <= 70) return h;
    }
    return null;
  }

  private deduct(batch: Batch, t: number, event: string, pts: number, note: string | null = null, tag: string | null = null): Msg {
    const trip = batch.trip_id;
    this.score[trip] = Math.max(0, (this.score[trip] ?? 100) - pts);
    const g = batch.gps;
    const m = { trip_id: trip, device_id: batch.device_id, event, lat: g.lat, lon: g.lon, t, deduction: pts,
                score: this.score[trip], note, tag, sent_at: batch.sent_at ?? null };
    this.events.push(m);
    return m;
  }

  on_batch(batch: Batch): Msg[] {
    if (!batch.samples || !batch.samples.length) return [];
    const dev = batch.device_id, trip = batch.trip_id;
    const trk = (this.trk[dev] ??= new Tracker());
    const st = (this.run[dev] ??= { brake: 0, accel: 0, corner: 0, cool: {} });
    const out: Msg[] = [];
    const g = batch.gps;
    this.score[trip] ??= 100;
    const t_end = batch.samples[batch.samples.length - 1].t;
    const samples = trk.feed(batch);
    const need = Math.trunc(EVENT_MIN_S * 50);
    for (const s of samples) {
      const fw = s.fwd, lat = s.lat;
      if (fw !== null && fw !== undefined) {
        st.brake = fw < -BRAKE_G ? st.brake + 1 : 0;
        st.accel = fw > ACCEL_G ? st.accel + 1 : 0;
      }
      const corner_hit = (lat !== null && lat !== undefined && lat > CORNER_G) ||
        (Math.abs(s.yaw) > YAW_DPS && g.speed_kmh > 20);
      st.corner = corner_hit && g.speed_kmh > 5 ? st.corner + 1 : 0;
      for (const [kind, cnt] of [["brake", st.brake], ["accel", st.accel], ["corner", st.corner]] as [string, number][]) {
        if (cnt === need) {
          if (s.t - (st.cool[kind] ?? -1e12) < 2000) continue;
          st.cool[kind] = s.t;
          out.push(...this.fire(batch, s.t, kind));
        }
      }
    }
    if (trk.speed_drop_1s(t_end) > 12 && t_end - (st.cool["brake"] ?? -1e12) > 2000) {
      st.cool["brake"] = t_end;
      out.push(...this.fire(batch, t_end, "brake"));
    }
    if (g.speed_kmh > SPEED_LIMIT_KMH) {
      const since = (this.speeding_since[dev] ??= t_end);
      const paid = this.speeding_paid[dev] ?? 0;
      const blocks = Math.trunc((t_end - since) / (SPEEDING_S * 1000));
      if (blocks > paid) {
        this.speeding_paid[dev] = blocks;
        out.push(this.deduct(batch, t_end, "speeding", DED_SPEED10 * (blocks - paid),
          `over ${Math.trunc(SPEED_LIMIT_KMH)} km/h for ${SPEEDING_S.toFixed(0)}s`));
      }
    } else {
      delete this.speeding_since[dev];
      delete this.speeding_paid[dev];
    }
    return out;
  }

  private fire(batch: Batch, t: number, kind: string): Msg[] {
    const g = batch.gps;
    if (kind === "brake") {
      const hz = this.near_hazard_ahead(g.lat, g.lon, g.heading ?? 0);
      if (hz) return [this.deduct(batch, t, "harsh_brake", 0, `braked for hazard ${hz.hazard_id}`, "braked for hazard")];
      const msgs = [this.deduct(batch, t, "harsh_brake", DED_BRAKE)];
      msgs.push(...this.reverse_link(batch, t));
      return msgs;
    }
    if (kind === "accel") return [this.deduct(batch, t, "harsh_acceleration", DED_ACCEL)];
    return [this.deduct(batch, t, "sharp_corner", DED_CORNER)];
  }

  private reverse_link(batch: Batch, t: number): Msg[] {
    const g = batch.gps;
    this.brake_hits.push([g.lat, g.lon, batch.trip_id]);
    const near = this.brake_hits.filter((b) => haversine_m(g.lat, g.lon, b[0], b[1]) <= CLUSTER_M);
    const trips = new Set(near.map((b) => b[2]));
    const key = geohash(g.lat, g.lon, 7);
    if (near.length >= BRAKESPOT_TRIPS && trips.size >= BRAKESPOT_TRIPS && !this.spot_emitted.has(key)) {
      this.spot_emitted.add(key);
      const lat = sum(near.map((b) => b[0])) / near.length;
      const lon = sum(near.map((b) => b[1])) / near.length;
      return [{ _kind: "hazard_candidate", type: "brake_spot", lat, lon, trips: [...trips].sort(), hits: near.length, trace: meta(batch, t) }];
    }
    return [];
  }
}

interface Pending { t: number; peak: number; trip: string; lat: number; lon: number; still_since: number | null; speed_before: number }

export class CrashProcessor {
  trk: Record<string, Tracker> = {};
  pending: Record<string, Pending> = {};
  alerts: Record<string, Msg> = {};
  n = 1;

  cancel(device_id: string): Msg | null {
    for (const a of Object.values(this.alerts)) {
      if (a.device_id === device_id && a.status === "pending") { a.status = "cancelled"; return { ...a }; }
    }
    delete this.pending[device_id];
    return null;
  }

  on_batch(batch: Batch): Msg[] {
    if (batch.cancel) {
      const a = this.cancel(batch.device_id);
      return a ? [a] : [];
    }
    if (!batch.samples || !batch.samples.length) return [];
    const dev = batch.device_id;
    const trk = (this.trk[dev] ??= new Tracker());
    const out: Msg[] = [];
    const g = batch.gps;
    const t_end = batch.samples[batch.samples.length - 1].t;
    const samples = trk.feed(batch);
    for (const s of samples) {
      if (s.amag > CRASH_G && !(dev in this.pending)) {
        const recent = trk.speed_hist.slice(-4).map((x) => x[1]);
        this.pending[dev] = { t: s.t, peak: s.amag, trip: batch.trip_id, lat: g.lat, lon: g.lon, still_since: null,
                              speed_before: Math.max(...recent, g.speed_kmh) };
      } else if (dev in this.pending) {
        const p = this.pending[dev];
        p.peak = s.t - p.t < 500 ? Math.max(p.peak, s.amag) : p.peak;
      }
    }
    const p = this.pending[dev];
    if (p) {
      if (t_end - p.t > CRASH_CONFIRM_S * 1000) {
        delete this.pending[dev];
      } else if (g.speed_kmh < CRASH_STILL_KMH && t_end - p.t > 300) {
        const calm = samples.slice(-10).every((s) => Math.abs(s.amag - 1.0) < 0.15);
        if (calm) {
          p.still_since = p.still_since || t_end;
          if (t_end - p.still_since >= 1000) {
            const aid = `sos-${Math.floor(Date.now() / 1000)}-${this.n}`;
            this.n += 1;
            const a: Msg = { alert_id: aid, device_id: dev, trip_id: p.trip, lat: p.lat, lon: p.lon,
              peak_g: round(p.peak, 2), t: p.t, detected_at_ms: t_end, latency_ms: t_end - p.t, status: "pending",
              sent_at: batch.sent_at ?? null, speed_before_kmh: p.speed_before,
              kind: p.speed_before > 10 ? "in_vehicle_impact" : "impact_at_standstill" };
            this.alerts[aid] = a;
            delete this.pending[dev];
            out.push({ ...a });
          }
        } else {
          p.still_since = null;
        }
      }
    }
    for (const a of Object.values(this.alerts)) {
      if (a.status === "pending" && a.device_id === dev && t_end - a.detected_at_ms >= SOS_CANCEL_S * 1000) {
        a.status = "raised"; // cancel window over: dashboard only; nothing is ever sent outside
        out.push({ ...a });
      }
    }
    return out;
  }
    }
