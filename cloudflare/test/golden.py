import json, sys, os
os.environ["RS_BUS"]="memory"; HERE=os.path.dirname(os.path.abspath(__file__)); CF=os.path.dirname(HERE); sys.path.insert(0,os.path.dirname(CF))
from rs.processors import *
from rs.geo import geohash
PLANS={"hazards":[["hazards-a","hazards-c","hazards-d"],["hazards-b"]],"crash":[["crash"]],"cushion":[["cushion"]],"vehicle_drop":[["vehicle_drop"]]}
def run(sc):
    hz,dr,cr=HazardProcessor(),DriverProcessor(),CrashProcessor()
    S={"hazards":{},"scores":{},"alerts":{}}
    cnt={"hazard_msgs":0,"score_msgs":0,"sos_msgs":0}
    def pub(topic,m):
        if topic=="raw":
            for h in hz.on_batch(m): pub("hz",h)
            for r in dr.on_batch(m):
                if r.get("_kind")=="hazard_candidate":
                    gh=geohash(r["lat"],r["lon"],8)
                    pub("hz",{"hazard_id":"bs-"+gh,"type":"brake_spot","hits":r["hits"],"trips":r["trips"],"status":"candidate","passes":0,"confidence":None})
                else: pub("score",r)
            for a in cr.on_batch(m): pub("sos",a)
        elif topic=="hz":
            cnt["hazard_msgs"]+=1; S["hazards"][m["hazard_id"]]={k:m.get(k) for k in("type","status","hits","trips","passes","confidence")}
            if m.get("hazard_id"): dr.on_hazard(m)
        elif topic=="score":
            cnt["score_msgs"]+=1; S["scores"][m["trip_id"]]=m["score"]
        else:
            cnt["sos_msgs"]+=1; S["alerts"][m["alert_id"].split("-")[-1]]={"status":m["status"],"type":m.get("type")}
    for stage in PLANS[sc]:
        ev=[]
        for n in stage:
            bs=json.load(open(f"{CF}/public/rides/{n}.json")); t0=bs[0]["samples"][0]["t"]
            for b in bs: ev.append((b["samples"][-1]["t"]-t0,n,b))
        ev.sort(key=lambda x:(x[0],x[1]))
        for _,_,b in ev: pub("raw",dict(b,synthetic_or_replayed=True))
    return {"final":S,"counts":cnt}
print(json.dumps({sc:run(sc) for sc in PLANS},sort_keys=True,indent=1))
