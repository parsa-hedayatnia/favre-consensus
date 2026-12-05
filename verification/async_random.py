"""Random safety check with FREE message order for larger settings (unit voting power).

Same model as async_modelcheck.py, but random runs instead of all runs: more validators, more rounds, P > F,
and the settings of the two prototypes (17 or 22 of 25 votes; 6 of 10 votes, twice).
In every step a random honest validator does one thing that the rules allow: vote for a block that a round
certificate justifies, confirm, or ask for a higher round.  Byzantine validators support everything.
The adversary draws a new plan for every run (how many validators see which block first, which lock certificates
it hides, how fast validators give up) and uses the reports that help it most.
A run violates safety if two blocks become decided.  Weakened variants must fail, otherwise the check is useless.

python async_random.py [runs per setting, default 500000] [processes, default 4]
"""
import random, sys, time
from multiprocessing import Pool
from async_modelcheck import select, Cfg


def run(cfg, rng, steps):
    R, B, h = cfg.R, cfg.blocks, cfg.h
    tau = [0] * h
    votes = [[None] * R for _ in range(h)]
    confs = [[None] * R for _ in range(h)]
    nvs = [[] for _ in range(h)]
    low = [-1] * h                                                # round of the highest lock this validator must report
    nv_count = [[0] * B for _ in range(R)]
    cf_count = [[0] * B for _ in range(R)]
    lcs, dec = [], set()
    # the plan of the adversary for this run
    first = rng.choice((0.5, 0.6, 0.7, 0.8, 0.9, 1.0))            # share of the validators that get block 0 in round 0
    hide = rng.choice((0.3, 0.8, 1.0))                            # how often a lock certificate is kept from a validator that may miss it
    p_vote = rng.choice((0.3, 0.6, 0.95))                         # how eager validators are to vote, confirm, move on, skip rounds
    p_conf = rng.choice((0.0, 0.3, 0.9))
    p_move = rng.choice((0.05, 0.2, 0.6))
    jump = rng.choice((0.0, 0.1, 0.4))
    sharp = rng.choice((0.8, 1.0))                                # how often the adversary plays its best reports
    stop_first = rng.random() < 0.7                               # once a block is decided, no more votes for it are shown
    for _ in range(steps):
        j = rng.randrange(h)
        t = tau[j]
        if t >= R:
            continue
        acted = False
        if votes[j][t] is None and rng.random() < p_vote:
            x = None
            if t == 0:
                x = 0 if rng.random() < first else rng.randrange(1, B)
                if stop_first and x in dec:
                    x = None
            else:
                avail = []                                        # greedy adversary: collect the reports that help the block it wants
                pool = [b for b in range(B) if b not in dec] or list(range(B))
                want = rng.choice(pool) if rng.random() < 0.9 else rng.randrange(B)
                harm = lambda m: (0 if m[2] is None else (1 if m[2][1] == want else 2 + m[2][0]), 0 if m[1] is not None and m[1][1] == want else (1 if m[1] is None else 2 + m[1][0]), rng.random())
                for i in range(h):
                    c = [m for m in nvs[i] if (m[0] == t if cfg.exact else m[0] >= t)]
                    if c:
                        avail.append(min(c, key=harm) if rng.random() < sharp else rng.choice(c))
                k = len(avail)
                if k + cfg.f >= cfg.qc:
                    nb = cfg.f if rng.random() < 0.8 else rng.randint(max(0, cfg.qc - k), cfg.f)
                    keep = max(0, cfg.qc - nb) if rng.random() < 0.9 else rng.randint(max(0, cfg.qc - nb), k)
                    if keep <= k:
                        avail.sort(key=harm)
                        M = [(vr, lk) for _, vr, lk in (avail[:keep] if rng.random() < sharp else rng.sample(avail, keep))]
                        mine = [l for l in lcs if l[1] == want]
                        for _ in range(nb):
                            vr = (R - 1, want) if rng.random() < 0.8 else rng.choice([None, (rng.randrange(R), want), (max(t - 1, 0), want)])
                            lk = rng.choice([None] + mine)
                            M.append((vr, lk))
                        s = select(cfg, M)
                        x = want if s is None else (rng.choice(s) if isinstance(s, tuple) else s)
                        if stop_first and x in dec and rng.random() < 0.7:
                            x = None
            if x is not None:
                acted = True
                votes[j][t] = x
                nv_count[t][x] += 1
                if nv_count[t][x] + cfg.f >= cfg.q and (t, x) not in lcs:
                    lcs.append((t, x))
                if nv_count[t][x] + cfg.f >= cfg.qf:
                    dec.add(x)
        if not acted and confs[j][t] is None and rng.random() < (p_conf if not dec else 0.9):
            c = [x for x in range(B) if (t, x) in lcs and not (stop_first and x in dec)]
            if c:
                acted = True
                x = rng.choice(c)
                confs[j][t] = x
                low[j] = max(low[j], t)
                cf_count[t][x] += 1
                if cf_count[t][x] + cfg.f >= cfg.q:
                    dec.add(x)
        if not acted and rng.random() < p_move:
            rho = t + 1 if rng.random() >= jump else rng.randint(t + 1, R)
            opts = [l for l in lcs if l[0] >= low[j]]
            if low[j] == -1 and (not opts or rng.random() < hide):
                lk = None
            else:
                if low[j] >= 0 and rng.random() < hide:
                    m = min(l[0] for l in opts)
                    opts = [l for l in opts if l[0] == m]
                lk = rng.choice(opts)
            if lk is not None:
                low[j] = max(low[j], lk[0])
            vr = None
            for r in range(R - 1, -1, -1):
                if votes[j][r] is not None:
                    vr = (r, votes[j][r]); break
            nvs[j].append((rho, vr, lk))
            tau[j] = rho
        if len(dec) > 1:
            return True, dec
    return False, dec


SETTINGS = ((4, 1, 0, 4), (6, 1, 1, 4), (7, 2, 0, 4), (8, 1, 2, 4), (9, 2, 1, 3), (13, 2, 3, 3), (10, 1, 0, 4), (25, 2, 8, 3), (25, 6, 3, 3))


def all_tasks():
    out = [("protocol", Cfg(n, f, p, R), False) for n, f, p, R in SETTINGS]
    out += [("protocol, three blocks", Cfg(4, 1, 0, 4, blocks=3), False), ("protocol, three blocks", Cfg(7, 2, 0, 3, blocks=3), False), ("protocol, two rounds", Cfg(8, 1, 2, 2), False)]
    for n, f, p, R in SETTINGS:
        c = Cfg(n, f, p, R)
        out += [("MUTANT fast quorum one vote too small", Cfg(n, f, p, R, qf=c.qf - 1), True),
                ("MUTANT lock quorum one vote too small", Cfg(n, f, p, R, q=c.q - 1), True),
                ("MUTANT selection threshold one too large", Cfg(n, f, p, R, rule="threshold+1"), True),
                ("MUTANT selection looks at locks only", Cfg(n, f, p, R, rule="locks-only"), True)]
        if n == 3 * f + 2 * p + 1 and n < 25:
            out.append(("MUTANT one validator too few, n=3f+2p", Cfg(n - 1, f, p, R, rule="paper-n"), True))
        if (n, f, p) not in ((10, 1, 0), (25, 2, 8)):             # here the spare validators hide this mistake (or make it too rare)
            out.append(("MUTANT selection ignores the round of a vote", Cfg(n, f, p, R, rule="ignore-rounds"), True))
    return out


def work(task):
    i, name, cfg, expect, k = task
    rng = random.Random(1000 + i); viol = some = done = 0; t0 = time.time()
    while done < (4000000 if expect else k):
        v, d = run(cfg, rng, (10 if cfg.R == 2 else 14) * cfg.h)
        viol += v; some += bool(d); done += 1
        if v and expect:
            break
    ok = (viol > 0) == expect
    return ok, "%-46s n=%-2d f=%d p=%d rounds 0..%d  quorums %d/%d/%d  runs=%-7d with a decision=%-7d violations=%d  %.0fs %s" % (
        name, cfg.n, cfg.f, cfg.p, cfg.R - 1, cfg.q, cfg.qf, cfg.qc, done, some, viol, time.time() - t0, "" if ok else "*** UNEXPECTED ***")


if __name__ == "__main__":
    k = int(sys.argv[1]) if len(sys.argv) > 1 else 500000
    procs = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    tasks = [(i,) + t + (k,) for i, t in enumerate(all_tasks())]
    bad = 0
    with Pool(procs) as pool:
        for ok, line in pool.imap(work, tasks, chunksize=1):
            bad += not ok
            print(line, flush=True)
    print("unexpected results:", bad)
