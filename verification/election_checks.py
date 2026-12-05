"""Numerical checks for the election section (private lottery).
 1. exponential score  -ln(u)/w  with limit lambda: win probability equals the stake share, empty rounds exp(-lambda)
 2. linear score  u/w : closed form for two validators, exact integrals for n validators, bounds of the proposition
 3. splitting a stake into several identities under both scores
 4. table of failed rounds per stable height, 1/g - 1 with g = (1-alpha)(1-exp(-lambda))
"""
import csv, math, os, random
random.seed(7)
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "node_status.csv")


def stakes():
    s = {}
    for r in csv.DictReader(open(DATA)):
        if r["Round"] == "1":
            s[r["Node_ID"]] = float(r["Stake"])
    return list(s.values())


def simpson(f, a, b, m=20000):
    h = (b - a) / m
    return h / 3 * (f(a) + f(b) + 4 * sum(f(a + (2 * k - 1) * h) for k in range(1, m // 2 + 1)) + 2 * sum(f(a + 2 * k * h) for k in range(1, m // 2)))


def linear_win(p, i, lam=math.inf):
    """P[i wins] under u/w (p = stake shares): integral of p_i * prod_{j!=i} (1 - p_j t) on [0, min(lambda, 1/p_max)]."""
    top = min(lam, 1 / max(p))
    return simpson(lambda t: p[i] * math.prod(max(0.0, 1 - p[j] * t) for j in range(len(p)) if j != i), 0, top, 4000)


def lottery_mc(p, lam, trials):
    win, empty, cand = [0] * len(p), 0, 0
    for _ in range(trials):
        best, arg = None, None
        for i, x in enumerate(p):
            s = -math.log(1 - random.random()) / x                # this is W * score, exponential with rate p_i
            if s < lam:
                cand += 1
                if best is None or s < best:
                    best, arg = s, i
        if arg is None:
            empty += 1
        else:
            win[arg] += 1
    return win, empty, cand / trials


w = stakes(); W = sum(w); p = [x / W for x in w]; n = len(p)
tv = lambda a, b: 0.5 * sum(abs(x - y) for x, y in zip(a, b))

print("== 1. exponential score, 25 stakes of the data set, 200000 rounds each")
for lam in (math.inf, 3.0):
    T = 200000
    win, empty, cand = lottery_mc(p, lam, T)
    ok = T - empty
    chi = sum((win[k] - ok * p[k]) ** 2 / (ok * p[k]) for k in range(n))
    print("   lambda=%-4s empty rounds %.4f (theory %.4f)  candidates per round %.2f (theory %.2f, at most lambda)  chi-square against the stake shares %.1f (24 degrees of freedom, 95%% limit 36.4)" % (
        lam, empty / T, math.exp(-lam), cand, sum(1 - math.exp(-lam * x) if lam < math.inf else 1 for x in p), chi))

print("== 2. linear score u/w")
imax = max(range(n), key=lambda k: p[k])
for lam in (math.inf, 3.0):
    lin = [linear_win(p, i, lam) for i in range(n)]
    ne = sum(lin); cond = [x / ne for x in lin]
    lo, hi = min(c / q for c, q in zip(cond, p)), max(c / q for c, q in zip(cond, p))
    print("   lambda=%-4s empty %.4f (exp(-lambda)=%.4f)  largest share %.4f wins %.4f  moved probability (total variation) %.4f  ratio to the share between %.3f and %.3f" % (
        lam, 1 - ne, math.exp(-lam), p[imax], cond[imax], tv(cond, p), lo, hi))
    if lam < math.inf and lam * max(p) < 1:
        b = 1 - lam * max(p)
        print("      bounds of the proposition: between %.3f and %.3f" % (b, 1 / b))
        assert b <= lo and hi <= 1 / b and 1 - ne <= math.exp(-lam)
eq = [0.1] * 10
for lam in (math.inf, 3.0):
    print("   ten equal stakes, lambda=%-4s every validator wins %.4f of the non-empty rounds, empty %.4f" % (lam, linear_win(eq, 0, lam) / sum(linear_win(eq, i, lam) for i in range(10)), 1 - sum(linear_win(eq, i, lam) for i in range(10))))
print("   two validators, closed form 1 - a/(2b) for the larger one")
for a, b in ((1, 1), (1, 2), (1, 4), (1, 10)):
    print("   stakes %d:%d  share %.4f | linear exact %.4f | closed form %.4f | excess a(b-a)/(2b(a+b)) = %.4f" % (
        a, b, b / (a + b), linear_win([a / (a + b), b / (a + b)], 1), 1 - a / (2 * b), a * (b - a) / (2 * b * (a + b))))

print("== 3. splitting stake 4 (against one validator with stake 4) into k equal identities")
for k in (1, 2, 4, 8):
    wl = [4 / k] * k + [4]; q = [x / 8 for x in wl]
    print("   k=%d  linear: %.4f   exponential: 0.5000 (exact)" % (k, sum(linear_win(q, t) for t in range(k))))

print("== 4. failed rounds per stable height, at most 1/g - 1")
A = (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 1 / 3)
for lam in (math.inf, 3.0):
    print("   lambda=%-4s " % lam + "  ".join("%.3f" % (1 / ((1 - a) * (1 - math.exp(-lam))) - 1) for a in A))
