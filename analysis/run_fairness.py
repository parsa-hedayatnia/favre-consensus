"""Q4: how often does every validator win the lottery?  Real score -ln(u)/w and linear score u/w of the prototypes.
The VRF output is replaced by SHA-256 of (seed, round, validator).   python run_fairness.py [rounds]"""
import csv, hashlib, io, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 200000
val = [(int(r["validator"]), float(r["stake"])) for r in csv.DictReader(io.open(os.path.join(D, "stakes.csv")))]
W = sum(w for _, w in val)
wins = {"exact": [0] * len(val), "linear": [0] * len(val), "exact3": [0] * len(val), "linear3": [0] * len(val)}
empty = {"exact3": 0, "linear3": 0}
for r in range(ROUNDS):
    u = []
    for i, _ in val:
        y = int.from_bytes(hashlib.sha256(b"fair|%d|%d" % (r, i)).digest()[:8], "big")
        u.append((1 + y) / 2.0 ** 64)
    ex = min((-math.log(u[k]) / val[k][1], k) for k in range(len(val)))
    li = min((u[k] / val[k][1], k) for k in range(len(val)))
    wins["exact"][ex[1]] += 1
    wins["linear"][li[1]] += 1
    for name, best in (("exact3", ex), ("linear3", li)):
        if W * best[0] < 3.0:
            wins[name][best[1]] += 1
        else:
            empty[name] += 1
with io.open(os.path.join(D, "model_fairness.csv"), "w", newline="\n") as f:
    f.write("validator,stake,share,win_exact,win_linear,win_exact3,win_linear3\n")
    for k, (i, w) in enumerate(val):
        f.write("%d,%g,%.6f,%.6f,%.6f,%.6f,%.6f\n" % (i, w, w / W, wins["exact"][k] / ROUNDS, wins["linear"][k] / ROUNDS,
                wins["exact3"][k] / (ROUNDS - empty["exact3"]), wins["linear3"][k] / (ROUNDS - empty["linear3"])))
with io.open(os.path.join(D, "model_fairness_summary.csv"), "w", newline="\n") as f:
    f.write("variant,rounds,empty_share,chi2,max_abs_difference,total_variation\n")
    for name in wins:
        n = ROUNDS - empty.get(name, 0)
        chi = sum((wins[name][k] - n * w / W) ** 2 / (n * w / W) for k, (_, w) in enumerate(val))
        dif = [wins[name][k] / n - w / W for k, (_, w) in enumerate(val)]
        f.write("%s,%d,%.5f,%.2f,%.5f,%.5f\n" % (name, ROUNDS, empty.get(name, 0) / ROUNDS, chi, max(abs(x) for x in dif), sum(abs(x) for x in dif) / 2))
print(io.open(os.path.join(D, "model_fairness_summary.csv")).read())
