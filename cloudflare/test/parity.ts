import { readFileSync } from "node:fs";
import { Bus, RAW } from "../src/bus";
const PLANS: Record<string,string[][]> = {hazards:[["hazards-a","hazards-c","hazards-d"],["hazards-b"]],crash:[["crash"]],cushion:[["cushion"]],vehicle_drop:[["vehicle_drop"]]};
const out: any = {};
for (const sc of Object.keys(PLANS)) {
  const bus = new Bus(); const S: any = {hazards:{},scores:{},alerts:{}}; const cnt = {hazard_msgs:0,score_msgs:0,sos_msgs:0};
  bus.out = (ev) => {
    const d: any = ev.data;
    if (ev.kind==="hazard"){cnt.hazard_msgs++;S.hazards[d.hazard_id]={type:d.type,status:d.status,hits:d.hits,trips:d.trips,passes:d.passes,confidence:d.confidence ?? null};}
    else if (ev.kind==="score"){cnt.score_msgs++;S.scores[d.trip_id]=d.score;}
    else if (ev.kind==="sos"){cnt.sos_msgs++;S.alerts[d.alert_id.split("-").pop()]={status:d.status,type:d.type ?? null};}
  };
  for (const stage of PLANS[sc]) {
    const ev: any[] = [];
    for (const n of stage) { const bs = JSON.parse(readFileSync(`public/rides/${n}.json`,"utf8")); const t0 = bs[0].samples[0].t; for (const b of bs) ev.push([b.samples.at(-1).t - t0, n, b]); }
    ev.sort((a,b)=> a[0]-b[0] || (a[1]<b[1]?-1:a[1]>b[1]?1:0));
    for (const [,,b] of ev) bus.publish(RAW, {...b, synthetic_or_replayed:true});
  }
  out[sc] = {final:S,counts:cnt};
}
const sortk = (o:any):any => Array.isArray(o)?o.map(sortk):o&&typeof o==="object"?Object.fromEntries(Object.keys(o).sort().map(k=>[k,sortk(o[k])])):o;
console.log(JSON.stringify(sortk(out),null,1));
