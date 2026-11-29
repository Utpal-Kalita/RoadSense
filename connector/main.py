import os, json, logging, sys
from rscore import Core
logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(message)s")
log = logging.getLogger("roadsense")
PREFIX = os.environ.get("TOPIC_PREFIX", "motivationhustlers4_")

def cfg():
    k = {"bootstrap_servers": os.environ["BOOTSTRAP_SERVERS"]}
    u = os.environ.get("KAFKA_USERNAME")
    if u:
        k.update(security_protocol=os.environ.get("KAFKA_SECURITY", "SASL_PLAINTEXT"),
                 sasl_mechanism=os.environ.get("KAFKA_MECHANISM", "SCRAM-SHA-512"),
                 sasl_plain_username=u, sasl_plain_password=os.environ.get("KAFKA_PASSWORD", ""))
    return k

REQUIRED = ("trip_id", "device_id", "t", "lat", "lon", "speed_kmh")

def parse(raw):
    ev = json.loads(raw)
    if not isinstance(ev, dict) or any(f not in ev for f in REQUIRED):
        raise ValueError("missing required fields")
    return ev

def run():
    from kafka import KafkaConsumer, KafkaProducer
    k = cfg()
    topic = os.environ.get("INPUT_TOPIC", PREFIX + "raw-telemetry")
    c = KafkaConsumer(topic, group_id=os.environ.get("GROUP_ID", PREFIX + "roadsense"),
                      auto_offset_reset="earliest", enable_auto_commit=True, **k)
    p = KafkaProducer(value_serializer=lambda v: json.dumps(v).encode(), **k)
    core = Core()
    ok = bad = 0
    log.info("started: input=%s", topic)
    for m in c:
        try:
            outs = core.process(parse(m.value))
        except Exception as e:
            bad += 1
            log.info("skipped malformed record offset=%s reason=%s total_skipped=%d", m.offset, type(e).__name__, bad)
            continue
        ok += 1
        for out in outs:
            p.send(PREFIX + out["topic"], out)
        if ok % 50 == 0:
            p.flush()
            log.info("processed=%d skipped=%d", ok, bad)
        elif outs:
            p.flush()

if __name__ == "__main__":
    run()
