"""Bounded model checker for the agreement core (one height, unit voting power), ROUND BY ROUND.

It explores every choice of an asynchronous Byzantine adversary:
  * which justified block each honest validator votes for (an equivocating leader
    may show different blocks and different justifications to different validators),
  * which honest validators learn a lock certificate and confirm it,
  * which NEW-VIEW messages (honest and forged) a leader puts in its justification.
A run violates safety if two different blocks become decided.

Scope: a round certificate for round r consists of NEW-VIEW messages for exactly round r here. Then all actions of
round r can be put before all actions of round r+1, so going round by round loses nothing, and more rounds fit
into memory. The rule of the paper also accepts NEW-VIEW messages for higher rounds. That rule, with free message
order, is checked by async_modelcheck.py (all runs) and async_random.py (random runs, larger settings).

usage: python safety_modelcheck.py            (full report)
"""
import itertools, sys, time
from functools import lru_cache


class Cfg:
    def __init__(s, n, f, p, rounds, blocks=2, q=None, qf=None, qc=None, rule="v11", raise_locks=True, name=""):
        s.n, s.f, s.p, s.R, s.blocks = n, f, p, rounds, blocks
        s.q = q if q is not None else -((-(n + f + 1)) // 2)      # ceil((N+F+1)/2)
        s.qf = qf if qf is not None else n - p                    # fast quorum
        s.qc = qc if qc is not None else n - f                    # round-change quorum
        s.rule, s.raise_locks, s.name = rule, raise_locks, name
        s.h = n - f


def select(cfg, msgs):
    """msgs: list of (vr, lk). Returns the forced block or None (= free choice)."""
    size = len(msgs)
    if cfg.rule == "no-justification":
        return None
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
    if len(forced) > 1 and cfg.rule == "v11":
        raise AssertionError("selection rule is ambiguous: %r" % (msgs,))
    if forced:
        return forced[0] if len(forced) == 1 else tuple(forced)
    return A


def justifiable(cfg, r, honest, lcs):
    """All blocks some (possibly Byzantine) leader of round r can justify."""
    B = range(cfg.blocks)
    if r == 0 or cfg.rule == "no-justification":
        return frozenset(B)
    res = set()
    uniq = sorted(set(honest), key=repr)
    cnt = [honest.count(u) for u in uniq]
    lk_opts = [None] + sorted(lcs)
    # what a Byzantine NEW-VIEW may claim: any vote (latest round is the strongest claim) and any existing certificate
    vr_opts = [None] + [(rho, x) for rho in range(r) for x in B]
    byz_msgs = [(v, l) for v in vr_opts for l in lk_opts]
    for take in itertools.product(*[range(c + 1) for c in cnt]):
        sh = sum(take)
        base = [u for u, t in zip(uniq, take) for _ in range(t)]
        for sb in range(0, cfg.f + 1):
            if sh + sb < cfg.qc:
                continue
            for combo in itertools.combinations_with_replacement(byz_msgs, sb):
                s = select(cfg, base + list(combo))
                if s is None:
                    return frozenset(B)
                if isinstance(s, tuple):
                    res.update(s)
                else:
                    res.add(s)
                if len(res) == cfg.blocks:
                    return frozenset(B)
    return frozenset(res)


def canon(honest, lcs, dec, blocks):
    best = None
    for perm in itertools.permutations(range(blocks)):
        m = lambda t: None if t is None else (t[0], perm[t[1]])
        key = (tuple(sorted(((m(v), m(l)) for v, l in honest), key=repr)),
               tuple(sorted((r, perm[x]) for r, x in lcs)), tuple(sorted(perm[x] for x in dec)))
        if best is None or repr(key) < repr(best):
            best = key
    return best


def step(cfg, r, state):
    honest, lcs, dec = state
    J = justifiable(cfg, r, list(honest), set(lcs))
    uniq = sorted(set(honest), key=repr)
    cnt = [honest.count(u) for u in uniq]
    votes_opts = [None] + sorted(J)
    per = [list(itertools.combinations_with_replacement(votes_opts, c)) for c in cnt]
    seen = set()
    for ch in itertools.product(*per):
        tally = {}
        flat = []
        for u, vs in zip(uniq, ch):
            for v in vs:
                flat.append((u, v))
                if v is not None:
                    tally[v] = tally.get(v, 0) + 1
        new_lc = [x for x, c in tally.items() if c + cfg.f >= cfg.q]
        ndec = set(dec) | {x for x, c in tally.items() if c + cfg.f >= cfg.qf}
        all_lc = set(lcs) | {(r, x) for x in new_lc}
        # group honest validators by (old state, vote) and choose confirm / late certificate delivery
        groups = {}
        for u, v in flat:
            vr, lk = u
            k = ((r, v) if v is not None else vr, lk)
            groups[k] = groups.get(k, 0) + 1
        opt_lists = []
        for (vr, lk), c in groups.items():
            opts = [("no", lk)]
            for x in new_lc:
                opts.append(("conf", (r, x)))
            if cfg.raise_locks:
                for l in all_lc:
                    if lk is None or l[0] > lk[0]:
                        opts.append(("no", l))
            opts = list(dict.fromkeys(opts))
            opt_lists.append([((vr, lk), combo) for combo in itertools.combinations_with_replacement(opts, c)])
        for sel in itertools.product(*opt_lists):
            conf = {}
            nh = []
            for (vr, lk), combo in sel:
                for kind, l in combo:
                    nh.append((vr, l))
                    if kind == "conf":
                        conf[l[1]] = conf.get(l[1], 0) + 1
            d2 = ndec | {x for x, c in conf.items() if c + cfg.f >= cfg.q}
            key = canon(nh, all_lc, d2, cfg.blocks)
            if key not in seen:
                seen.add(key)
                yield key


def check(cfg, limit=None):
    t0 = time.time()
    frontier = {canon([(None, None)] * cfg.h, set(), set(), cfg.blocks)}
    total = 1
    for r in range(cfg.R):
        nxt = set()
        for st in frontier:
            for k in step(cfg, r, st):
                if len(k[2]) > 1:
                    return dict(ok=False, round=r, states=total + len(nxt), sec=time.time() - t0)
                nxt.add(k)
            if limit and time.time() - t0 > limit:
                return dict(ok=None, round=r, states=total + len(nxt), sec=time.time() - t0)
        frontier = nxt
        total += len(nxt)
    return dict(ok=True, round=cfg.R - 1, states=total, sec=time.time() - t0)


if __name__ == "__main__":
    lim = float(sys.argv[1]) if len(sys.argv) > 1 else 600
    runs = [
        ("PROTOCOL  n=4  f=1 p=0", Cfg(4, 1, 0, 4, 2), True),
        ("PROTOCOL  n=4  f=1 p=0, three blocks", Cfg(4, 1, 0, 3, 3), True),
        ("PROTOCOL  n=7  f=2 p=0", Cfg(7, 2, 0, 3, 2, raise_locks=False), True),
        ("PROTOCOL  n=5  f=1 p=0 (slack)", Cfg(5, 1, 0, 3, 2), True),
        ("PROTOCOL  n=8  f=1 p=2 (P larger than F)", Cfg(8, 1, 2, 2, 2, raise_locks=False), True),
        ("MUTANT    fast quorum one vote too small (n=4)", Cfg(4, 1, 0, 3, 2, qf=3), False),
        ("MUTANT    selection threshold one too large (n=6, p=1)", Cfg(6, 1, 1, 3, 2, rule="threshold+1"), False),
        ("MUTANT    selection ignores vote rounds (n=4)", Cfg(4, 1, 0, 4, 2, rule="ignore-rounds"), False),
        ("MUTANT    selection looks at locks only (n=4)", Cfg(4, 1, 0, 3, 2, rule="locks-only"), False),
        ("MUTANT    one validator too few: n=3f+2p=5 (f=1,p=1)", Cfg(5, 1, 1, 3, 2, rule="v11x"), False),
        ("STRAWMAN  one vote per round, quorum 2f+1 decides (n=4)", Cfg(4, 1, 0, 2, 2, qf=3, rule="no-justification"), False),
    ]
    bad = 0
    for name, cfg, expect in runs:
        res = check(cfg, lim)
        verdict = {True: "SAFE", False: "VIOLATION in round %d" % res["round"], None: "time limit"}[res["ok"]]
        good = (res["ok"] is expect)
        bad += (not good)
        print("%-58s q=%d qf=%d qc=%d R=%d  ->  %-22s states=%-8d %.1fs  %s" % (
            name, cfg.q, cfg.qf, cfg.qc, cfg.R, verdict, res["states"], res["sec"], "as expected" if good else "*** UNEXPECTED ***"), flush=True)
    print("unexpected results:", bad)
