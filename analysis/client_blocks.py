"""How many blocks did a node of the Ethereum client see in a run?

Every node writes one line after each block, and the saved file holds the mean of these lines.  The peak memory
of a line is a whole number of kilobytes.  So (saved mean) * (number of lines) is a whole number, up to rounding.
For every run we look for the number of lines that fits most nodes, in a window of about one percent, and compare
this with chance.   python client_blocks.py"""
import collections, csv, io, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
g = collections.OrderedDict()
for r in csv.DictReader(io.open(os.path.join(HERE, "data", "client_nodes.csv"), encoding="utf-8")):
    g.setdefault((r["series"], r["protocol"]), []).append(r["memory_kb"])


def fits(m, n):
    digits = len(m.split(".")[1]) if "." in m else 0
    x = float(m) * n
    return abs(x - round(x)) <= 0.5 * 10 ** -digits * n + 1e-6


print("series protocol   blocks        nodes that fit   by chance")
for (series, protocol), mem in g.items():
    found = []
    for n in range(30, 800):
        w = max(1, int(round(0.012 * n)))
        hits = sum(any(fits(m, i) for i in range(n - w, n + w + 1)) for m in mem)
        one = 1 - (1 - min(1.0, 1e-4 * n)) ** (2 * w + 1)                # chance that one node fits
        p = sum(math.comb(len(mem), j) * one ** j * (1 - one) ** (len(mem) - j) for j in range(hits, len(mem) + 1))
        found.append((p, n, w, hits))
    p, n, w, hits = min(found)
    inside = [[i for i in range(n - w, n + w + 1) if fits(m, i)] for m in mem]
    one_value = sorted(x[-1] for x in inside if x)
    text = "%d to %d" % (one_value[0], one_value[-1]) if hits >= 7 and p < 1e-4 else "not clear"
    print("%-6s %-10s %-13s %2d of %d           %.0e" % (series, protocol, text, hits, len(mem), p))
