"""Exhaustive safety check with FREE message order (one height, unit voting power).

safety_modelcheck.py goes round by round.  This program does not: every honest validator moves on its own,
so a leader of round r may use NEW-VIEW messages that were sent for later rounds (rule of the paper: a round
certificate for r consists of NEW-VIEW messages for rounds >= r).  All interleavings are explored:
  * a validator may ask for any higher round at any moment,
  * its report contains its last vote and any lock certificate it may have seen,
  * it may vote once in its round for any block that some (possibly Byzantine) leader can justify,
  * it may confirm once in its round as soon as a lock certificate can exist.
Byzantine validators vote for everything, confirm everything and report anything that they can back up.
A run violates safety if two different blocks become decided.
"""
import itertools, sys, time


class Cfg:
    def __init__(s, n, f, p, R, q=None, qf=None, qc=None, rule="paper", exact=False, blocks=2):
        s.n, s.f, s.p, s.R, s.blocks = n, f, p, R, blocks
        s.q = q if q is not None else -((-(n + f + 1)) // 2)
        s.qf = qf if qf is not None else n - p
        s.qc = qc if qc is not None else n - f
        s.rule, s.exact, s.h = rule, exact, n - f


def select(cfg, msgs):
    size = len(msgs)
    a, A = -1, None
    for _, lk in msgs:
        if lk is not None and lk[0] > a:
            a, A = lk
    if cfg.rule == "locks-only":
        return A
    cnt = {}
    for vr, _ in msgs:
        if vr is not None and (cfg.rule == "ignore-rounds" or vr[0] > a):
            cnt[vr[1]] = cnt.get(vr[1], 0) + 1
    thr = size - cfg.f - cfg.p + (1 if cfg.rule == "threshold+1" else 0)
    forced = [x for x, c in cnt.items() if c >= thr]
    if len(forced) > 1:
        if cfg.rule == "paper":
            raise AssertionError("selection rule is ambiguous %r" % (msgs,))
        return tuple(forced)
    return forced[0] if forced else A


def lcs_of(cfg, st):
    out = set()
    for r in range(cfg.R):
        for x in range(cfg.blocks):
            if sum(1 for hs in st if hs[1][r] == x) + cfg.f >= cfg.q:
                # at least one honest vote is needed, q > f
                out.add((r, x))
    return out


def decided(cfg, st):
    out = set()
    for r in range(cfg.R):
        for x in range(cfg.blocks):
            if sum(1 for hs in st if hs[1][r] == x) + cfg.f >= cfg.qf or sum(1 for hs in st if hs[2][r] == x) + cfg.f >= cfg.q:
                out.add(x)
    return out


JC = {}


def justifiable(cfg, r, st, lcs):
    if r == 0:
        return frozenset(range(cfg.blocks))
    per = []
    for hs in st:
        per.append(tuple(sorted({(vr, lk) for (rho, vr, lk) in hs[3] if (rho == r if cfg.exact else rho >= r)}, key=repr)))
    key = (r, tuple(sorted(per, key=repr)), tuple(sorted(lcs)))
    if key in JC:
        return JC[key]
    res = set()
    opts = [(None,) + o for o in key[1]]                          # None = this validator's message is not used
    byz = [(v, l) for v in [None] + [(rho, x) for rho in range(cfg.R) for x in range(cfg.blocks)] for l in [None] + sorted(lcs)]
    seen = set()
    for combo in itertools.product(*opts):
        base = tuple(sorted((c for c in combo if c is not None), key=repr))
        if base in seen or len(base) + cfg.f < cfg.qc:
            continue
        seen.add(base)
        for sb in range(cfg.f + 1):
            if len(base) + sb < cfg.qc:
                continue
            for bz in itertools.combinations_with_replacement(byz, sb):
                s = select(cfg, list(base) + list(bz))
                if s is None:
                    res = set(range(cfg.blocks))
                elif isinstance(s, tuple):
                    res.update(s)
                else:
                    res.add(s)
                if len(res) == cfg.blocks:
                    JC[key] = frozenset(res)
                    return JC[key]
    JC[key] = frozenset(res)
    return JC[key]


def last_vote(votes):
    for r in range(len(votes) - 1, -1, -1):
        if votes[r] is not None:
            return (r, votes[r])
    return None


def canon(cfg, st):
    best = None
    for perm in itertools.permutations(range(cfg.blocks)):
        m = lambda t: None if t is None else (t[0], perm[t[1]])
        mv = lambda vs: tuple(None if v is None else perm[v] for v in vs)
        k = tuple(sorted(((tau, mv(vo), mv(co), tuple((rho, m(vr), m(lk)) for rho, vr, lk in nv)) for tau, vo, co, nv in st), key=repr))
        kr = repr(k)
        if best is None or kr < best[0]:
            best = (kr, k)
    return best[1]


def successors(cfg, st):
    lcs = lcs_of(cfg, st)
    J = {}
    for j, (tau, votes, confs, nvs) in enumerate(st):
        if j and st[j] == st[j - 1]:
            continue                                               # symmetric to the previous validator
        rest = st[:j] + st[j + 1:]
        if tau < cfg.R:
            if votes[tau] is None:
                if tau not in J:
                    J[tau] = justifiable(cfg, tau, st, lcs)
                for x in J[tau]:
                    yield rest + ((tau, votes[:tau] + (x,) + votes[tau + 1:], confs, nvs),)
            if confs[tau] is None:
                for x in range(cfg.blocks):
                    if (tau, x) in lcs:
                        yield rest + ((tau, votes, confs[:tau] + (x,) + confs[tau + 1:], nvs),)
        low = max([r for r in range(cfg.R) if confs[r] is not None] + [lk[0] for _, _, lk in nvs if lk is not None] + [-1])
        opts = [l for l in lcs if l[0] >= low]
        if low == -1:
            opts.append(None)
        vr = last_vote(votes)
        for rho in range(tau + 1, cfg.R + 1):
            for lk in opts:
                yield rest + ((rho, votes, confs, nvs + ((rho, vr, lk),)),)


def check(cfg, limit):
    JC.clear()
    t0 = time.time()
    start = canon(cfg, tuple((0, (None,) * cfg.R, (None,) * cfg.R, ()) for _ in range(cfg.h)))
    seen, stack = {start}, [start]
    while stack:
        st = stack.pop()
        for nx in successors(cfg, st):
            c = canon(cfg, nx)
            if c in seen:
                continue
            if len(decided(cfg, c)) > 1:
                return "two decisions", len(seen), time.time() - t0
            seen.add(c)
            stack.append(c)
        if time.time() - t0 > limit:
            return "time limit", len(seen), time.time() - t0
    return "safe", len(seen), time.time() - t0


if __name__ == "__main__":
    lim = float(sys.argv[1]) if len(sys.argv) > 1 else 3000
    runs = [
        ("protocol", Cfg(4, 1, 0, 2), "safe"),
        ("protocol, three blocks", Cfg(4, 1, 0, 2, blocks=3), "safe"),
        ("protocol, one spare validator", Cfg(5, 1, 0, 2), "safe"),
        ("MUTANT fast quorum one vote too small", Cfg(4, 1, 0, 2, qf=3), "two decisions"),
        ("MUTANT selection looks at locks only", Cfg(4, 1, 0, 2, rule="locks-only"), "two decisions"),
        ("MUTANT one validator too few, n=3f+2p", Cfg(5, 1, 1, 2, rule="paper-n"), "two decisions"),
        ("MUTANT selection threshold one too large", Cfg(6, 1, 1, 2, rule="threshold+1"), "two decisions"),
    ]
    bad = 0
    for name, cfg, expect in runs:
        res, states, sec = check(cfg, lim)
        ok = res == expect
        bad += not ok
        print("%-46s n=%d f=%d p=%d rounds 0..%d  q=%d qf=%d qc=%d -> %-14s states=%-8d %.1fs %s" % (
            name, cfg.n, cfg.f, cfg.p, cfg.R - 1, cfg.q, cfg.qf, cfg.qc, res, states, sec, "" if ok else "*** UNEXPECTED ***"), flush=True)
    print("unexpected results:", bad)
