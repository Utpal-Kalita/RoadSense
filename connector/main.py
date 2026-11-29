import os, json
from rscore import Core
def cfg():
    k = {"bootstrap_servers": os.environ["BOOTSTRAP_SERVERS"]}
    u = os.environ.get("KAFKA_USERNAME")
    if u:
        k.update(security_protocol=os.environ.get("KAFKA_SECURITY", "SASL_PLAINTEXT"), sasl_mechanism=os.environ.get("KAFKA_MECHANISM", "PLAIN"), sasl_plain_username=u, sasl_plain_password=os.environ.get("KAFKA_PASSWORD", ""))
    return k
def run():
    from kafka import KafkaConsumer, KafkaProducer
    k = cfg()
    c = KafkaConsumer(os.environ.get("INPUT_TOPIC", "raw-telemetry"), value_deserializer=lambda v: json.loads(v), **k)
    p = KafkaProducer(value_serializer=lambda v: json.dumps(v).encode(), **k)
    core = Core()
    for m in c:
        for out in core.process(m.value):
            p.send(out["topic"], out)
if __name__ == "__main__":
    run()
