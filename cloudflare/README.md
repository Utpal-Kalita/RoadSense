# RoadSense on Cloudflare (Workers + one Durable Object)

Free-plan port of the RoadSense demo. SYNTHETIC rides only. Rule-based detectors, not ML. Alerts are shown on the dashboard only; nothing is sent to anyone.

- `src/processors.ts`, `src/geo.ts`: TypeScript port of rs/processors.py and rs/geo.py.
- `src/bus.ts`: in-memory bus replacing Kafka (labelled "In-memory bus (no Kafka)").
- `src/hub.ts`: Durable Object (SQLite): dashboard state snapshot, WebSocket feed, scenario player driven by alarms.
- `public/rides/*.json`: synthetic rides produced by the Python generator (static data, not re-implemented).
- `test/parity.ts` + a Python golden script: processors give identical hazards, scores and alerts.

Limits: no uptime guarantee. The Durable Object can be evicted when idle; dashboard state reloads from storage but detector history and a running scenario do not survive. Free caps: 10 ms CPU per invocation, Durable Objects 100k requests/day.

Build and deploy from a fresh checkout (this folder lives in the RoadSense repo, next to rs/ and web/):

    cd cloudflare
    npm install                 # Node 20+ ; installs wrangler, typescript, tsx
    npm run build               # python3 scripts/build_assets.py (stdlib only) copies ../web to public/ and generates the synthetic rides from rs/sim.py, then type-checks
    npm run parity              # Python processors vs the TS port: hazards, scores, alerts must match
    export CLOUDFLARE_API_TOKEN=...  CLOUDFLARE_ACCOUNT_ID=...   # never commit these
    npx wrangler deploy

`public/` is generated, not committed. Needs Python 3.9+ (no pip packages for the build) and Node 20+.
