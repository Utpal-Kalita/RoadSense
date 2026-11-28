import os, json
from rscore import Core
def run():
    from kafka import KafkaConsumer, KafkaProducer
    b = os.environ["BOOTSTRAP_SERVERS"]
    c = KafkaConsumer(os.environ.get("INPUT_TOPIC", "raw-telemetry"), bootstrap_servers=b, value_deserializer=lambda v: json.loads(v))
    p = KafkaProducer(bootstrap_servers=b, value_serializer=lambda v: json.dumps(v).encode())
    core = Core()
    for m in c:
        for out in core.process(m.value):
            p.send(out["topic"], out)
if __name__ == "__main__":
    run()
