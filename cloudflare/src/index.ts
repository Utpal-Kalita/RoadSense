import type { Env } from "./hub";
export { Hub } from "./hub";

export default {
  async fetch(req: Request, env: Env): Promise<Response> {
    const p = new URL(req.url).pathname;
    if (p === "/ws" || p === "/ingest" || p === "/healthz" || p.startsWith("/api/")) {
      return env.HUB.get(env.HUB.idFromName("roadsense")).fetch(req);
    }
    return env.ASSETS.fetch(req);
  },
} satisfies ExportedHandler<Env>;
