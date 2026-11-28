const base = process.argv[2], sc = process.argv[3], maxs = +process.argv[4] || 100;
const ws = new WebSocket(base.replace("http","ws") + "/ws"); const kinds = {};
ws.onmessage = (e) => { const k = JSON.parse(e.data).kind; kinds[k] = (kinds[k]||0)+1; };
await new Promise(r => ws.onopen = r);
const r = await fetch(base + "/api/demo/run?scenario=" + sc, {method:"POST"}); console.log("start", r.status);
const r2 = await fetch(base + "/api/demo/run?scenario=" + sc, {method:"POST"}); console.log("second start (expect 409)", r2.status);
const t0 = Date.now(); let s;
while (Date.now()-t0 < maxs*1000) { await new Promise(r=>setTimeout(r,2000)); s = await (await fetch(base+"/api/state")).json(); if (!s.demo.running) break; }
console.log("elapsed s", Math.round((Date.now()-t0)/1000), "running", s.demo.running);
console.log(JSON.stringify({ws:kinds, hazards:s.hazards.map(h=>[h.hazard_id,h.type,h.status,h.hits,h.passes]), scores:s.scores.map(x=>[x.trip_id,x.score]), alerts:s.alerts.map(a=>[a.alert_id,a.status]), latency:s.latency, bus:s.bus}));
ws.close();
