// Read-only view of REAL Condense topic outputs (synthetic data). Writes need a bridge token kept server-side.
// No Kafka credentials live here: a separate bridge script reads the Condense topics and posts the records.
import { DurableObject } from "cloudflare:workers";
export interface Env { ASSETS: Fetcher; STORE: DurableObjectNamespace<Store>; BRIDGE_TOKEN: string }
const TOPICS = ["road-hazards", "trip-scores", "sos-alerts"];
export class Store extends DurableObject {
  async fetch(req: Request): Promise<Response> {
    if (req.method === "POST") {
      const b: any = await req.json();
      const rec = { pulled_at: String(b.pulled_at || ""), source: String(b.source || ""), counts: b.counts || {}, records: {} as any };
      for (const t of TOPICS) rec.records[t] = Array.isArray(b.records?.[t]) ? b.records[t].slice(-50) : [];
      await this.ctx.storage.put("snap", rec);
      return Response.json({ ok: true });
    }
    return Response.json((await this.ctx.storage.get("snap")) || { empty: true });
  }
}
export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    const u = new URL(req.url);
    if (u.pathname === "/api/condense") {
      const stub = env.STORE.get(env.STORE.idFromName("s"));
      if (req.method === "POST") {
        if (!env.BRIDGE_TOKEN || req.headers.get("x-bridge-token") !== env.BRIDGE_TOKEN) return new Response("forbidden", { status: 403 });
        return stub.fetch(req);
      }
      return stub.fetch(new Request(req.url, { method: "GET" }));
    }
    return env.ASSETS.fetch(req);
  },
};
