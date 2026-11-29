import json,time,uuid,urllib.request
from confluent_kafka import Producer, Consumer, TopicPartition
p=open('/tmp/ksasl').read().strip(); tok=open('/tmp/bridge_tok').read().strip()
base={'bootstrap.servers':'20.219.168.118:9093','security.protocol':'SASL_PLAINTEXT','sasl.mechanism':'SCRAM-SHA-512','sasl.username':'motivationhustlers4','sasl.password':p}
P='motivationhustlers4_'; tag=uuid.uuid4().hex[:5]; OUT=['road-hazards','trip-scores','sos-alerts']
c=Consumer({**base,'group.id':P+'br-'+tag,'enable.auto.commit':False})
md=c.list_topics(timeout=15); starts={}
for t in OUT:
    for pid in md.topics[P+t].partitions:
        lo,hi=c.get_watermark_offsets(TopicPartition(P+t,pid),timeout=10); starts[(t,pid)]=hi
c.assign([TopicPartition(P+t,pid,o) for (t,pid),o in starts.items()])
pr=Producer(base); t0=int(time.time()*1000); LAT,LON=13.4,78.1; n=0
def ev(dev,trip,k,**kw):
    global n; n+=1
    d={'trip_id':trip,'device_id':dev,'t':t0+k*1000,'lat':LAT,'lon':LON,'speed_kmh':35.0,'vz':0.0,'ax':0.0,'ay':0.0,'gz':0.0,'amag':1.0,'synthetic':True}; d.update(kw)
    pr.produce(P+'raw-telemetry',key=dev,value=json.dumps(d))
k=0
for i in range(4):  # four synthetic trips over the same bump
    tr=f'br-{tag}-trip{i+1}'; dv=f'synthetic-dev-{i+1}'
    ev(dv,tr,k); ev(dv,tr,k+1,vz=1.2); ev(dv,tr,k+2,vz=1.1)
    if i==0: ev(dv,tr,k+3,ay=0.6,lat=LAT+0.001); ev(dv,tr,k+4,speed_kmh=60.0,lat=LAT+0.002); ev(dv,tr,k+5,speed_kmh=38.0,lat=LAT+0.002)
    k+=20
ev('synthetic-dev-9',f'br-{tag}-crash',k,speed_kmh=40.0,lat=LAT+0.01); ev('synthetic-dev-9',f'br-{tag}-crash',k+1,speed_kmh=30.0,amag=4.5,lat=LAT+0.01)
ev('synthetic-dev-9',f'br-{tag}-crash',k+3,speed_kmh=0.0,vz=0.05,lat=LAT+0.01); ev('synthetic-dev-9',f'br-{tag}-crash',k+5,speed_kmh=0.0,vz=0.05,lat=LAT+0.01)
pr.produce(P+'raw-telemetry',key='M',value='not json'); pr.flush(15); print('produced',n,'valid + 1 malformed')
recs={t:[] for t in OUT}; end=time.time()+25
while time.time()<end:
    m=c.poll(1)
    if m and not m.error(): recs[m.topic()[len(P):]].append(json.loads(m.value()))
counts={t:len(v) for t,v in recs.items()}; print('read back',counts)
body=json.dumps({'pulled_at':time.strftime('%Y-%m-%d %H:%M:%S UTC',time.gmtime()),'source':f'Condense topics motivationhustlers4_*, batch {tag}, synthetic input, connector roadsense-scorer 1.0.4','counts':counts,'records':recs}).encode()
open('/tmp/recs.json','wb').write(body)
r=urllib.request.Request('https://roadsense-condense-view.roadsense-demo.workers.dev/api/condense',data=body,method='POST',headers={'content-type':'application/json','x-bridge-token':tok,'user-agent':'roadsense-bridge/1'})
print('post',urllib.request.urlopen(r,timeout=20).status)
