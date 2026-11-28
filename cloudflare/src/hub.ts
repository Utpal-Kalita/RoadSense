import { DurableObject } from "cloudflare:workers";
import { Bus, DemoState, Event, RAW, Snapshot } from "./bus";
import type { Msg } from "./processors";

export interface Env { ASSETS: Fetcher; HUB: DurableObjectNamespace }

export const SCENARIOS: Record<string, string> = {
  hazards: "4 synthetic trips over the same road: hazards go candidate then confirmed, scores, braking context",
  crash: "synthetic in-vehicle impact then stillness: dashboard alert (nothing is sent outside)",
  cushion: "synthetic phone drop onto a cushion while stopped (the PRD demo trigger): dashboard alert, which is not a real crash",
  vehicle_drop: "synthetic phone drop inside a moving vehicle that keeps driving: no alert expected",
};
// stages run one after another; rides inside a stage run together (same as the Python demo)
const PLANS: Record<string, string[][]> = {
  hazards: [["hazards-a", "hazards-c", "hazards-d"], ["hazards-b"]],
  crash: [["crash"]], cushion: [["cushion"]], vehicle_drop: [["vehicle_drop"]],
};

interface Lane { name: string; batches: Msg[]; i: number; shift: number; t0: number }
const TICK_MIN_MS = 100;

export class Hub extends DurableObject<Env> {
  bus = new Bus();
  rides = new Map<string, Msg[]>();
  stage = -1;
  lanes: Lane[] = [];
  lastSave = 0;

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    this.bus.out = (ev) => this.broadcast(ev);
    ctx.blockConcurrencyWhile(async () => {
      const s = await ctx.storage.get<Snapshot>("snapshot");
      if (s) {
        this.bus.state = s;
        // a run cannot survive eviction (processor state is in memory), so never report one as running
        this.bus.state.demo.running = false;
      }
    });
  }

  private broadcast(ev: Event) {
    const txt = JSON.stringify(ev);
    for (const ws of this.ctx.getWebSockets()) { try { ws.send(txt); } catch { /* closed */ } }
  }

  private async save(force = false) {
    const now = Date.now();
    if (!force && now - this.lastSave < 2000) return;
    this.lastSave = now;
    await this.ctx.storage.put("snapshot", this.bus.state);
  }

  private json(o: unknown, status = 200) {
    return new Response(JSON.stringify(o), { status, headers: { "content-type": "application/json", "cache-control": "no-store" } });
  }

  async fetch(req: Request): Promise<Response> {
    const url = new URL(req.url), p = url.pathname;
    if (p === "/ws") {
      if (req.headers.get("Upgrade") !== "websocket") return new Response("expected websocket", { status: 426 });
      const pair = new WebSocketPair();
      this.ctx.acceptWebSocket(pair[1]);
      return new Response(null, { status: 101, webSocket: pair[0] });
    }
    if (p === "/healthz") return this.json({ ok: true });
    if (p === "/api/state") {
      const s = this.bus.state;
      return this.json({ hazards: Object.values(s.hazards), vehicles: Object.values(s.vehicles), scores: Object.values(s.scores),
        alerts: Object.values(s.alerts), events: s.events, latency: this.bus.stats(), bus: "memory", demo: s.demo, scenarios: SCENARIOS });
    }
    if (p === "/api/reset" && req.method === "POST") {
      this.bus.reset(); await this.save(true);
      return this.json({ ok: true });
    }
    if (p.startsWith("/api/cancel/") && req.method === "POST") {
      const dev = decodeURIComponent(p.slice("/api/cancel/".length)).slice(0, 40);
      this.bus.publish(RAW, { device_id: dev, trip_id: "control", cancel: true, sent_at: Date.now() });
      await this.save();
      return this.json({ ok: true });
    }
    if (p === "/ingest" && req.method === "POST") {
      const raw = await req.text();
      if (raw.length > 60_000) return this.json({ detail: "batch too large" }, 413);
      let b: Msg;
      try { b = JSON.parse(raw); if (!valid(b)) throw 0; } catch { return this.json({ detail: "invalid batch" }, 400); }
      b.sent_at = Date.now();
      this.bus.publish(RAW, b);
      await this.save();
      return this.json({ ok: true });
    }
    if (p === "/api/demo/run" && req.method === "POST") {
      const sc = url.searchParams.get("scenario") || "hazards";
      if (!(sc in SCENARIOS)) return this.json({ detail: "unknown scenario" }, 400);
      if (this.bus.state.demo.running) return this.json({ detail: "a simulated run is already in progress" }, 409);
      this.bus.state.demo = { running: true, started: Date.now() / 1000, scenario: sc } as DemoState;
      this.stage = -1; this.lanes = [];
      await this.ctx.storage.setAlarm(Date.now() + 10);
      return this.json({ started: sc, note: "SYNTHETIC rides replayed through an in-memory bus (no Kafka)", about: SCENARIOS[sc] });
    }
    return new Response("not found", { status: 404 });
  }

  webSocketMessage() { /* dashboard feed is server push only */ }
  webSocketClose(ws: WebSocket) { try { ws.close(); } catch { /* already closed */ } }

  // Every tick is its own invocation (own CPU budget): load one ride, or play whatever batches are due.
  async alarm() {
    const demo = this.bus.state.demo;
    if (!demo.running) return;
    const plan = PLANS[demo.scenario || "hazards"];
    if (this.stage < 0 || (this.stage < plan.length && this.lanes.length > 0 && this.lanes.every((l) => l.i >= l.batches.length))) {
      this.stage++;
      this.lanes = [];
      if (this.stage >= plan.length) return this.finish();
    }
    const names = plan[this.stage];
    const missing = names.find((n) => !this.rides.has(n));
    if (missing) {
      const r = await this.env.ASSETS.fetch(new Request(`https://assets.local/rides/${missing}.json`));
      this.rides.set(missing, (await r.json()) as Msg[]);
      return this.next(TICK_MIN_MS);
    }
    if (!this.lanes.length) {
      const wall0 = Date.now();
      this.lanes = names.map((name) => {
        const batches = this.rides.get(name)!;
        const t0 = batches[0].samples[0].t;
        return { name, batches, i: 0, shift: wall0 - t0, t0 };
      });
      this.lanes.forEach((l) => (l as Lane & { wall0: number }).wall0 = wall0);
    }
    const now = Date.now();
    const due: { at: number; lane: Lane }[] = [];
    for (const l of this.lanes) {
      const wall0 = (l as Lane & { wall0: number }).wall0;
      while (l.i < l.batches.length) {
        const b = l.batches[l.i];
        const at = wall0 + (b.samples[b.samples.length - 1].t - l.t0);
        if (at > now) break;
        due.push({ at, lane: l });
        l.i++;
        due[due.length - 1].at = at;
        (due[due.length - 1] as { b?: Msg }).b = b;
      }
    }
    due.sort((x, y) => x.at - y.at);
    for (const d of due) {
      const b = (d as unknown as { b: Msg }).b;
      const m = { ...b, samples: b.samples.map((s: Msg) => ({ ...s, t: Math.trunc(s.t + d.lane.shift) })), sent_at: Date.now(), synthetic_or_replayed: true };
      this.bus.publish(RAW, m);
    }
    await this.save();
    // next wake: earliest pending batch, or move on once every lane is drained
    let nextAt = Infinity;
    for (const l of this.lanes) {
      if (l.i < l.batches.length) {
        const b = l.batches[l.i];
        nextAt = Math.min(nextAt, (l as Lane & { wall0: number }).wall0 + (b.samples[b.samples.length - 1].t - l.t0));
      }
    }
    return this.next(nextAt === Infinity ? TICK_MIN_MS : Math.max(TICK_MIN_MS, nextAt - Date.now()));
  }

  private async next(ms: number) { await this.ctx.storage.setAlarm(Date.now() + ms); }

  private async finish() {
    this.bus.state.demo.running = false;
    this.lanes = [];
    await this.save(true);
  }
}

function valid(b: Msg): boolean {
  if (typeof b.device_id !== "string" || !b.device_id || b.device_id.length > 40) return false;
  if (typeof b.trip_id !== "string" || !b.trip_id || b.trip_id.length > 60) return false;
  const g = b.gps;
  if (!g || !(g.lat >= -90 && g.lat <= 90) || !(g.lon >= -180 && g.lon <= 180) || !(g.speed_kmh >= 0 && g.speed_kmh < 400)) return false;
  const sm = b.samples;
  if (!Array.isArray(sm) || sm.length < 1 || sm.length > 100) return false;
  for (const s of sm) for (const k of ["t", "ax", "ay", "az", "gx", "gy", "gz"]) if (typeof s[k] !== "number") return false;
  return true;
}
