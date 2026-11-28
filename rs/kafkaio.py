"""Kafka connection settings from env, so the same code runs on a local broker or on Condense.

RS_KAFKA_BOOTSTRAP   host:port (default localhost:9092)
RS_KAFKA_SECURITY    PLAINTEXT (default) | SASL_SSL | SSL | SASL_PLAINTEXT
RS_KAFKA_SASL_MECH   PLAIN | SCRAM-SHA-256 | SCRAM-SHA-512
RS_KAFKA_USER / RS_KAFKA_PASSWORD   read from env only, never logged
RS_TOPIC_PREFIX      optional prefix if the workspace names topics differently
RS_GROUP_PREFIX      prefix added to every consumer group id (defaults to RS_TOPIC_PREFIX)
"""
import json
import os
import queue
import threading
import time
import uuid
from collections import namedtuple

BUS = os.environ.get("RS_BUS", "kafka")  # "kafka" (default) or "memory" (labelled fallback, no broker)
if BUS == "kafka":
    from kafka import KafkaConsumer, KafkaProducer

PREFIX = os.environ.get("RS_TOPIC_PREFIX", "")
GROUP_PREFIX = os.environ.get("RS_GROUP_PREFIX", PREFIX)  # consumer groups must start with the workspace prefix on Condense (ACL)
RAW = PREFIX + "raw-telemetry"
HAZARDS = PREFIX + "road-hazards"
SCORES = PREFIX + "trip-scores"
SOS = PREFIX + "sos-alerts"
ALL_TOPICS = [RAW, HAZARDS, SCORES, SOS]


def _conf():
    c = {"bootstrap_servers": os.environ.get("RS_KAFKA_BOOTSTRAP", "localhost:9092")}
    sec = os.environ.get("RS_KAFKA_SECURITY", "PLAINTEXT")
    c["security_protocol"] = sec
    if "SASL" in sec:
        c["sasl_mechanism"] = os.environ.get("RS_KAFKA_SASL_MECH", "PLAIN")
        c["sasl_plain_username"] = os.environ.get("RS_KAFKA_USER", "")
        c["sasl_plain_password"] = os.environ.get("RS_KAFKA_PASSWORD", "")
    return c


Rec = namedtuple("Rec", "topic key value")


class _MemBus:
    """In-process stand-in for a broker, used only when RS_BUS=memory (e.g. a hosted demo without Kafka).
    Each consumer group gets its own queue, so every group sees every message, like separate Kafka groups."""

    def __init__(self):
        self.lock = threading.Lock()
        self.groups = {}  # group -> (topics, Queue)

    def join(self, group, topics):
        q = queue.Queue(maxsize=20000)
        with self.lock:
            self.groups[group] = (set(topics), q)
        return q

    def publish(self, topic, key, value):
        with self.lock:
            targets = [q for (tp, q) in self.groups.values() if topic in tp]
        for q in targets:
            try:
                q.put_nowait(Rec(topic, key, json.loads(json.dumps(value))))
            except queue.Full:
                pass


_mem = _MemBus()


class _MemProducer:
    def send(self, topic, key=None, value=None):
        _mem.publish(topic, key, value)

    def flush(self):
        pass


class _MemConsumer:
    def __init__(self, topics, group):
        self.q = _mem.join(group, topics)

    def __iter__(self):
        end = time.time() + 1.0
        while time.time() < end:
            try:
                yield self.q.get(timeout=0.2)
            except queue.Empty:
                continue


def producer():
    if BUS == "memory":
        return _MemProducer()
    return KafkaProducer(value_serializer=lambda v: json.dumps(v, separators=(",", ":")).encode(),
                         key_serializer=lambda k: k.encode() if isinstance(k, str) else k,
                         linger_ms=5, acks=1, **_conf())


def consumer(topics, group, latest=True):
    gid = GROUP_PREFIX + (group or f"anon-{uuid.uuid4().hex[:6]}")
    if BUS == "memory":
        return _MemConsumer(topics, gid)
    return KafkaConsumer(*topics, group_id=gid, enable_auto_commit=True,
                         auto_offset_reset="latest" if latest else "earliest",
                         value_deserializer=lambda b: json.loads(b.decode()),
                         consumer_timeout_ms=1000, **_conf())

