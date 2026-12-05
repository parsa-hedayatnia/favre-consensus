"""Randomized check of the quorum lemma and of the selection rule with UNEQUAL voting power (P may be larger than F).
Every trial draws powers, F, P with N >= 3F+2P+1, a Byzantine set of power <= F, a decision (fast or slow)
in round 1, the worst reports we can think of (also from validators that moved on to round 2 or 3), and a random
round-change set M of power >= N-F.  The selection rule must return the decided block B.
"""
import random

rng = random.Random(11)


def select(M, v, F, P):
    vm = sum(v[j] for j in M)
    a, A = -1, None
    for j, (vr, lk) in M.items():
        if lk and lk[0] > a:
            a, A = lk
    c = {}
    for j, (vr, lk) in M.items():
        if vr and vr[0] > a:
            c[vr[1]] = c.get(vr[1], 0) + v[j]
    forced = [x for x, k in c.items() if k >= vm - F - P]
    assert len(forced) <= 1, "two blocks reach the threshold"
    return forced[0] if forced else A


def subset(power, limit, items):
    """random subset of total power <= limit"""
    out, s = set(), 0
    for i in rng.sample(items, len(items)):
        if s + power[i] <= limit and rng.random() < 0.8:
            out.add(i); s += power[i]
    return out


fast = slow = larger = 0
for _ in range(200000):
    n = rng.randint(4, 14)
    v = [rng.choice([1, 1, 2, 3, 5, 8, 13]) if rng.random() < 0.7 else rng.randint(1, 40) for _ in range(n)]
    N = sum(v)
    F = rng.randint(0, (N - 1) // 3)
    P = rng.randint(0, (N - 1 - 3 * F) // 2)
    larger += P > F
    Q, Qf, Qr = -((-(N + F + 1)) // 2), N - P, N - F
    assert 2 * Q - N > F and Q + Qr - N > F and Q - P > F and Qr - F - P > F and Qr > 2 * (F + P) and Q <= min(Qr, Qf)
    everyone = list(range(n))
    byz = subset(v, F, everyone)
    honest = [i for i in everyone if i not in byz]
    is_fast = rng.random() < 0.5
    rep = {}
    later = [(2, "B"), (3, "B")]                             # votes after the decision are for B (main invariant)
    if is_fast:
        fast += 1
        missing = subset(v, P, everyone)                     # validators whose vote is not in the fast certificate
        voters = [i for i in honest if i not in missing]
        old_lock = (0, "X") if rng.random() < 0.7 else None  # an older lock for another block may exist
        for i in honest:
            vr = rng.choice([(1, "B"), (1, "B")] + later) if i in voters else rng.choice([None, (0, "X"), (1, "X"), (0, "B")] + later)
            rep[i] = (vr, old_lock if rng.random() < 0.5 else None)
        locks = [None, old_lock, (1, "B"), (2, "B")]         # lock certificates that can exist
    else:
        slow += 1
        late = subset(v, N - Q, everyone)                    # not among the confirmers
        conf = [i for i in honest if i not in late]
        for i in honest:
            vr = rng.choice([None, (0, "X"), (1, "X"), (1, "B")] + later)
            rep[i] = (vr, rng.choice([(1, "B"), (1, "B"), (2, "B")]) if i in conf else rng.choice([None, (0, "X")]))
        locks = [None, (0, "X"), (1, "B"), (2, "B")]
    for i in byz:
        rep[i] = (rng.choice([None, (0, "X"), (1, "X"), (2, "X"), (3, "X"), (1, "B")]), rng.choice(locks))
    left = subset(v, F, everyone)                            # who is not in M
    M = {i: rep[i] for i in everyone if i not in left}
    assert sum(v[i] for i in M) >= Qr
    got = select(M, v, F, P)
    assert got == "B", ("WRONG BLOCK", is_fast, v, F, P, byz, M, got)
print("unequal voting power: 200000 trials (%d fast, %d slow, %d with P larger than F), selection always returned the decided block" % (fast, slow, larger))
