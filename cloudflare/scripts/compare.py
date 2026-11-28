import json, sys
a, b = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
bad = [k for k in a if a[k] != b.get(k)]
print("PARITY OK (%s)" % ", ".join(sorted(a)) if not bad else "PARITY DIFF: %s" % bad)
sys.exit(1 if bad else 0)
