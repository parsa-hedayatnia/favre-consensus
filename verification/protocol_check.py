"""Discrete-event simulation of the complete protocol (lottery election, votes sent to everybody, unit voting power).
It checks the rules of the paper (Algorithms 1-3); it is not a performance measurement.
Checked: agreement, termination, latency in message delays, message counts, duration of good rounds,
number of failed rounds, share of Byzantine blocks, empty rounds, and several attacks.
"""
import heapq, math, random, hashlib, itertools, sys
from collections import defaultdict


def H(*x):
    return int.from_bytes(hashlib.sha256(repr(x).encode()).digest()[:8], "big")


def select(M, f, p):
    """Algorithm 2.  M: dict sender -> (round, vr, lk).  Returns the forced block or None."""
    a, A = -1, None
    for _, vr, lk in M.values():
        if lk and lk[0] > a:
            a, A = lk
    c = defaultdict(int)
    for _, vr, lk in M.values():
        if vr and vr[0] > a:
            c[vr[1]] += 1
    forced = [x for x, k in c.items() if k >= len(M) - f - p]
    assert len(forced) <= 1, "selection not unique"
    return forced[0] if forced else A


class Sim:
    """mode of the Byzantine validators:
    silent     send nothing
    mute       send ELECT to all, never propose, vote at random
    equivocate send ELECT and different blocks to random validators, vote at random for everything
    split      show ELECT and the proposal only to a random half
    isolate    show everything to one validator only, NEW-VIEW only among themselves
    """

    def __init__(s, n, f, p, heights, byz=(), mode="silent", crashed=(), seed=1, gst=0.0, delta=1.0, Delta=1.0, Tf=0.0,
                 x0=None, jitter=False, stake=None, lam=math.inf, leak=False, early=False, exact=False, entry=True):
        s.n, s.f, s.p, s.Hmax = n, f, p, heights
        s.q, s.qf, s.qr = -((-(n + f + 1)) // 2), n - p, n - f
        s.byz, s.mode, s.crashed = set(byz), mode, set(crashed)
        s.rng = random.Random(seed); s.seed = seed
        s.gst, s.delta, s.Delta, s.Tf = gst, delta, Delta, Tf
        s.x0 = x0 if x0 is not None else Delta              # delay estimate of round 0
        s.jitter, s.stake, s.lam, s.leak, s.early = jitter, stake or [1.0] * n, lam, leak, early
        s.exact, s.entry = exact, entry                      # exact: round certificates need NEW-VIEW for exactly that round
        s.W = sum(s.stake)
        s.ev, s.cnt, s.now = [], itertools.count(), 0.0
        s.v = [Val(s, i) for i in range(n)]
        s.honest = [i for i in range(n) if i not in s.byz and i not in s.crashed]
        s.decided, s.start, s.rounds, s.msgs = defaultdict(dict), {}, defaultdict(int), defaultdict(int)
        s.proposed, s.entered = {}, {}
        s.pool = defaultdict(set)                            # votes and confirmations the adversary has seen

    # ---------------------------------------------------------------- lottery
    def score(s, h, r, i):
        return -math.log((H("s", s.seed, h, r, i) + 1) / 2 ** 64) / s.stake[i]

    def candidate(s, h, r, i):
        return s.W * s.score(h, r, i) < s.lam

    def winner(s, h, r):
        c = [(s.score(h, r, i), i) for i in range(s.n) if s.candidate(h, r, i)]
        return min(c)[1] if c else None

    def x(s, r):
        return min(s.x0 * 2 ** r, 64 * s.x0)

    # ---------------------------------------------------------------- network
    def at(s, t, fn, *a):
        heapq.heappush(s.ev, (t, next(s.cnt), fn, a))

    def send(s, i, j, kind, *data):
        if i in s.crashed:
            return
        s.msgs[kind] += (i != j)
        if i == j:
            s.at(s.now, s.v[j].recv, i, kind, data); return
        d = s.rng.uniform(0.1, 1) * s.Delta if s.jitter else s.delta
        if s.mode == "isolate" and (i in s.byz or j in s.byz):
            d = 0.01
        t = s.now + d
        if s.mode != "isolate" and s.now < s.gst:
            t = s.now + s.rng.uniform(0, 3 * s.gst)
            t = min(t, s.gst + s.Delta) if t > s.gst else t
        s.at(t, s.v[j].recv, i, kind, data)

    def bcast(s, i, kind, *data):
        for j in range(s.n):
            s.send(i, j, kind, *data)

    def run(s, tmax=1e6):
        for i in range(s.n):
            if i not in s.crashed:
                s.at(s.rng.uniform(0, s.gst) if s.gst else 0.0, s.v[i].enter_height, 1)
        while s.ev:
            t, _, fn, a = heapq.heappop(s.ev); s.now = t
            if t > tmax:
                break
            fn(*a)
            if all(i in s.decided[s.Hmax] for i in s.honest):
                break
        for h in range(1, s.Hmax + 1):
            bl = {s.decided[h][i][0] for i in s.honest if i in s.decided[h]}
            assert len(bl) <= 1, ("AGREEMENT VIOLATED", h, bl)
        return all(i in s.decided[h] for h in range(1, s.Hmax + 1) for i in s.honest)


class Val:
    def __init__(s, sim, i):
        s.S, s.i, s.h = sim, i, 0
        s.chain, s.buf = {}, defaultdict(list)

    @property
    def byz(s):
        return s.i in s.S.byz

    def may_act(s, r):
        return r == s.r and s.tau == r

    # ---------------------------------------------------------------- heights and rounds
    def enter_height(s, h):
        if h <= s.h:
            return
        s.h = h
        if h > s.S.Hmax:
            return
        s.r, s.tau, s.vr, s.lk = -1, 0, None, None
        s.voted, s.conf, s.window = set(), set(), False
        s.NV, s.NVmax = defaultdict(dict), {}
        s.E, s.heard, s.props = defaultdict(dict), defaultdict(set), defaultdict(list)
        s.votes = defaultdict(lambda: defaultdict(set)); s.confs = defaultdict(lambda: defaultdict(set))
        s.S.start[(s.i, h)] = s.S.now
        s.enter_round(0, None)
        for m in s.buf.pop(h, []):
            s.recv(*m)

    def enter_round(s, r, M):
        S = s.S
        if r > 0 and S.entry:
            s.promise(r)
        s.tau = max(s.tau, r)
        s.r, s.M, s.window = r, M, False
        if not s.byz:
            S.rounds[s.h] = max(S.rounds[s.h], r)
            S.entered.setdefault((s.h, r), S.now)
        S.at(S.now + 8 * S.x(r) + S.Tf + 1e-9, s.timeout, s.h, r)
        S.at(S.now + 3 * S.x(r), s.window_end, s.h, r)
        args = ("ELECT", s.h, r)
        if s.byz and S.mode != "mute":
            if S.mode == "silent":
                return
            if S.mode == "equivocate":
                for j in range(S.n):
                    if S.rng.random() < 0.85: S.send(s.i, j, *args)
                return
            if S.mode == "split":
                s.half = set(S.rng.sample(range(S.n), S.n // 2)) | S.byz
                for j in s.half: S.send(s.i, j, *args)
                return
            late = [j for j in S.honest if M and j not in M] or S.honest
            s.half = {S.rng.choice(late)} | S.byz
            for j in s.half: S.send(s.i, j, *args)
            return
        S.bcast(s.i, *args)

    def best(s, r):
        return min((sc, j) for j, sc in s.E[r].items())[1] if s.E[r] else None

    def window_end(s, h, r):
        if h != s.h or r != s.r or s.window or h > s.S.Hmax:
            return
        s.window = True
        if s.best(r) == s.i and s.may_act(r):
            s.propose(r, s.M)
        s.try_vote(r)

    def propose(s, r, M):
        h, S = s.h, s.S
        x = select(M, S.f, S.p) if r > 0 else None
        blk = x if x is not None else (h, r, s.i, "a")
        S.proposed.setdefault((h, r), S.now)
        if s.byz:
            if S.mode in ("silent", "mute"):
                return
            alt = x if x is not None else (h, r, s.i, "b")
            if S.mode == "equivocate":
                for j in range(S.n):
                    if S.rng.random() < 0.85: S.send(s.i, j, "PROPOSE", h, r, blk if S.rng.random() < 0.5 else alt, M)
                return
            for j in s.half: S.send(s.i, j, "PROPOSE", h, r, blk, M)
            return
        S.bcast(s.i, "PROPOSE", h, r, blk, M)

    def timeout(s, h, r):
        if h == s.h and r == s.r and s.tau == r:
            s.promise(r + 1)

    def promise(s, rho):
        if rho <= s.tau:
            return
        s.tau = rho
        vr, lk = (None, None) if s.byz else (s.vr, s.lk)         # Byzantine validators lie about the past
        args = ("NEWVIEW", s.h, rho, vr, lk)
        if s.byz and s.S.mode == "isolate":
            for j in s.S.byz: s.S.send(s.i, j, *args)
            return
        if s.byz and s.S.mode == "silent":
            return
        s.S.bcast(s.i, *args)

    # ---------------------------------------------------------------- decisions
    def decide(s, k, chain, kind):
        if k < s.h:
            return
        for h in range(s.h, k + 1):
            s.chain[h] = chain[h]
            s.S.decided[h][s.i] = (chain[h], s.S.now, kind)
        if not s.byz:
            s.S.bcast(s.i, "COMMIT", k, dict(s.chain))
        s.enter_height(k + 1)

    # ---------------------------------------------------------------- messages
    def recv(s, j, kind, data):
        h = data[0]
        if kind == "COMMIT":
            if h >= s.h >= 1: s.decide(h, data[1], "commit")
            return
        if h > s.h:
            s.buf[h].append((j, kind, data)); return
        if h == s.h <= s.S.Hmax:
            getattr(s, "on_" + kind)(j, *data[1:])

    def on_ELECT(s, j, r):
        s.heard[r].add(j)
        if s.S.candidate(s.h, r, j):
            s.E[r][j] = s.S.score(s.h, r, j)
        if s.S.early and r == s.r and len(s.heard[r]) == s.S.n:
            if not s.E[r] and s.tau == r: s.promise(r + 1)       # empty round, noticed at once
            else: s.window_end(s.h, r)

    def on_NEWVIEW(s, j, rho, vr, lk):
        S = s.S
        s.NV[j][rho] = (rho, vr, lk)
        s.NVmax[j] = max(s.NVmax.get(j, 0), rho)
        tops = sorted(s.NVmax.values(), reverse=True)
        if len(tops) > S.f:
            s.promise(tops[S.f])
        if S.exact:                                              # old rule: NEW-VIEW messages for exactly this round
            for rr in sorted({x for d in s.NV.values() for x in d}, reverse=True):
                M = {i: d[rr] for i, d in s.NV.items() if rr in d}
                if rr > s.r and rr >= s.tau and len(M) >= S.qr:
                    s.enter_round(rr, M); return
        elif len(tops) >= S.qr:
            rr = tops[S.qr - 1]
            if rr > s.r and rr >= s.tau:
                M = {i: d[min(x for x in d if x >= rr)] for i, d in s.NV.items() if max(d) >= rr}
                s.enter_round(rr, M)

    def on_PROPOSE(s, j, r, blk, M):
        S = s.S
        if r > s.r and r >= s.tau and M and len(M) >= S.qr and all(m[0] >= r for m in M.values()):
            s.enter_round(r, M)
        if S.candidate(s.h, r, j):
            s.E[r][j] = S.score(s.h, r, j)
        s.props[r].append((j, blk, M)); s.try_vote(r)

    def try_vote(s, r):
        S = s.S
        if not (s.may_act(r) and s.window) or r in s.voted:
            return
        b = s.best(r)
        for j, blk, M in s.props[r]:
            if j != b:
                continue
            if r > 0:
                x = select(M, S.f, S.p)
                if not (x == blk or (x is None and blk[1] == r and blk[2] == j)): continue
            elif not (blk[1] == 0 and blk[2] == j):
                continue
            s.voted.add(r); s.vr = (r, blk)
            if s.byz and (S.mode == "silent" or S.rng.random() < 0.5):
                return
            S.pool[("V", s.h, r, blk)].add(s.i); s.leak(r, blk)
            S.bcast(s.i, "VOTE", s.h, r, blk); return

    def leak(s, r, blk):
        """the adversary sees every vote; it hands a fast certificate to one random validator"""
        S = s.S
        if S.leak and S.byz and len(S.pool[("V", s.h, r, blk)] | S.byz) >= S.qf and S.rng.random() < 0.3:
            b = next(iter(S.byz)); t = S.rng.choice([j for j in range(S.n) if j not in S.byz])
            ch = dict(s.chain); ch[s.h] = blk
            S.send(b, t, "COMMIT", s.h, ch)

    def certify(s, r, blk):
        if s.lk is None or r > s.lk[0]:
            s.lk = (r, blk)

    def on_VOTE(s, j, r, blk):
        V = s.votes[r][blk]; V.add(j)
        if len(V) >= s.S.qf:
            ch = dict(s.chain); ch[s.h] = blk; s.decide(s.h, ch, "fast"); return
        if len(V) >= s.S.q:
            s.certify(r, blk)
            s.S.at(s.S.now + s.S.Tf, s.confirm, s.h, r, blk)

    def confirm(s, h, r, blk):
        if h == s.h <= s.S.Hmax and s.may_act(r) and r not in s.conf:
            s.conf.add(r); s.certify(r, blk)
            if s.byz and (s.S.mode == "silent" or s.S.rng.random() < 0.5):
                return
            s.S.bcast(s.i, "CONFIRM", h, r, blk)

    def on_CONFIRM(s, j, r, blk):
        s.certify(r, blk); s.confirm(s.h, r, blk)                # the message carries the lock certificate
        C = s.confs[r][blk]; C.add(j)
        if len(C) >= s.S.q:
            ch = dict(s.chain); ch[s.h] = blk; s.decide(s.h, ch, "slow")


# ==================================================================== round synchronizer alone, worst-case schedules
def jump_attack(exact):
    """n=7, f=2.  One validator enters round 1 alone, another one jumps over round 1.  Does anybody ever move again?"""
    n, f, qr = 7, 2, 5
    r, tau = [0] * 5, [0] * 5                                    # honest validators 0..4; 5 and 6 are Byzantine
    sent = {i: set() for i in range(n)}                          # NEW-VIEW rounds sent to everybody in the end
    for i in (0, 2, 3, 4): tau[i] = 1; sent[i].add(1)            # four timers expire; Byzantine 5 adds its own message secretly
    r[0] = 1                                                     # RC(1) = {0,2,3,4,5} is shown to validator 0 only
    tau[0] = 2; sent[0].add(2)                                   # its timer expires
    tau[1] = 2; sent[1].add(2)                                   # validator 1 sees NEW-VIEW(2) from 0, 5, 6 (f+1 = 3) and jumps
    # from here on: all honest messages are delivered, Byzantine validators are silent, all timers expire
    for _ in range(50):
        old = (list(r), list(tau))
        mx = sorted((max(sent[j]) for j in range(5) if sent[j]), reverse=True)
        for i in range(5):
            if len(mx) > f and mx[f] > tau[i]: tau[i] = mx[f]; sent[i].add(tau[i])
            rounds = {x for j in range(5) for x in sent[j]}
            for rr in sorted(rounds, reverse=True):
                k = sum((rr in sent[j]) if exact else (max(sent[j], default=0) >= rr) for j in range(5))
                if k >= qr and rr > r[i] and rr >= tau[i]:
                    r[i] = rr
                    if tau[i] < rr: tau[i] = rr; sent[i].add(rr)
                    break
            if r[i] == tau[i]: tau[i] += 1; sent[i].add(tau[i])  # timer
        if (r, tau) == old: break
    return r, tau


def synchronizer_stress(runs, exact, seed=5):
    """Random asynchronous prefix with an adversary that delivers NEW-VIEW messages selectively and forges its own;
    then all honest messages arrive and the Byzantine validators are silent.  Count runs that stop moving."""
    rng = random.Random(seed); stuck = 0
    for _ in range(runs):
        f = rng.choice([1, 2, 2, 3]); n = 3 * f + 1; qr = n - f; hon = range(n - f)
        r, tau = [0] * n, [0] * n
        sent = {i: set() for i in hon}
        seen = {i: defaultdict(set) for i in hon}                # what i has received: sender -> rounds

        def step(i):
            mx = sorted((max(x) for x in seen[i].values() if x), reverse=True)
            if len(mx) > f and mx[f] > tau[i]: prom(i, mx[f])
            for rr in sorted({x for d in seen[i].values() for x in d}, reverse=True):
                k = sum((rr in d) if exact else (max(d) >= rr) for d in seen[i].values() if d)
                if k >= qr and rr > r[i] and rr >= tau[i]:
                    r[i] = rr; prom(i, rr); return

        def prom(i, x):
            if x > tau[i]: tau[i] = x; sent[i].add(x); seen[i][i].add(x)

        for _ in range(rng.randint(5, 60)):
            i = rng.choice(list(hon)); u = rng.random()
            if u < 0.35:
                if r[i] == tau[i]: prom(i, r[i] + 1)             # timer
            elif u < 0.75:
                j = rng.choice(list(hon))
                if sent[j]: seen[i][j].add(rng.choice(sorted(sent[j]))); step(i)
            else:
                top = max(max(t) if t else 0 for t in sent.values())
                for z in rng.sample(range(n - f, n), rng.randint(1, f)):
                    seen[i][z].add(rng.randint(1, top + 1))      # forged NEW-VIEW for a round that may help a jump
                step(i)
        top0 = max(r[i] for i in hon); ok = False
        for _ in range(60):
            for i in hon:
                for j in hon: seen[i][j] |= sent[j]
            for i in hon: step(i)
            for i in hon:
                if r[i] == tau[i]: prom(i, r[i] + 1)
            if min(r[i] for i in hon) > top0 + 1: ok = True; break
        stuck += (not ok)
    return stuck


if __name__ == "__main__":
    out = print
    out("== latency from the proposal, in message delays (median over heights)")
    for n, f, p, cr, lab in ((4, 1, 0, 0, "n=4,  f=1, p=0, no fault"), (25, 8, 0, 0, "n=25, f=8, p=0, no fault"), (25, 8, 0, 1, "n=25, f=8, p=0, one crash"),
                             (25, 6, 3, 3, "n=25, f=6, p=3, three crashes"), (25, 6, 3, 4, "n=25, f=6, p=3, four crashes"), (25, 2, 8, 8, "n=25, f=2, p=8, eight crashes")):
        lat, kinds = [], defaultdict(int)
        s = Sim(n, f, p, 60, crashed=range(n - cr, n), seed=3); assert s.run()
        for h in range(1, 61):
            if s.rounds[h] == 0:
                t0 = s.proposed[(h, 0)]
                lat.append(max(s.decided[h][i][1] for i in s.honest) - t0)
                for i in s.honest: kinds[s.decided[h][i][2]] += 1
        out("   %-32s all decide after %.1f   %s" % (lab, sorted(lat)[len(lat) // 2], dict(kinds)))
    for lab, kw, th in (("fast path (p=0)", {}, (3 * 25 + 1) * 24), ("slow path (one crash, p=0)", dict(crashed=[24]), None)):
        s = Sim(25, 8, 0, 60, seed=5, Tf=0.5, **kw); s.run()
        out("== messages per height, n=25, %s: %.1f%s  %s" % (lab, sum(s.msgs.values()) / 60, "  (theory (3n+1)(n-1) = %d)" % th if th else "",
                                                           {k: round(v / 60, 1) for k, v in s.msgs.items()}))

    out("== randomized runs: Byzantine validators, asynchronous start, random delays, leaked certificates, thresholds")
    tot = bad = 0; N = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
    by = defaultdict(int)
    for seed in range(N):
        rng = random.Random(seed)
        f, p = rng.choice([(1, 0), (2, 0), (1, 1), (2, 1), (3, 0), (2, 2), (1, 2)])
        n = 3 * f + 2 * p + 1 + rng.choice([0, 0, 1])
        mode = rng.choice(["silent", "mute", "equivocate", "split", "isolate"])
        s = Sim(n, f, p, 10, byz=rng.sample(range(n), f), mode=mode, seed=seed, gst=rng.choice([0, 0, 15, 40]), jitter=True,
                Tf=rng.choice([0, 0.5]), leak=rng.random() < 0.4, lam=rng.choice([math.inf, 3.0]), x0=rng.choice([1.0, 0.25]), early=rng.random() < 0.5)
        ok = s.run(tmax=2e5); tot += 1; bad += (not ok); by[mode] += 1
    out("   runs=%d  agreement violations=0  runs that missed a height=%d   %s" % (tot, bad, dict(by)))

    out("== a validator that enters alone and a validator that jumps over a round (n=7, f=2)")
    for ex in (True, False):
        r, tau = jump_attack(ex)
        out("   %-52s final rounds %s  %s" % ("certificates need NEW-VIEW for exactly the round" if ex else "NEW-VIEW for a higher round counts as well", r, "STUCK" if max(r) <= 2 else "keeps moving"))
    for ex in (True, False):
        k = 20000
        out("   random schedules: %-40s stuck runs: %d of %d" % ("exact rule" if ex else "rule of the paper", synchronizer_stress(k, ex), k))

    out("== a good round ends within 5*Delta + ticket window + Tf (random delays up to Delta, random Byzantine behavior)")
    worst = [0, 0]; cnt = [0, 0]
    for seed in range(400):
        rng = random.Random(seed); f, p = rng.choice([(1, 0), (2, 0), (1, 1)]); n = 3 * f + 2 * p + 1
        s = Sim(n, f, p, 10, byz=rng.sample(range(n), f), mode=rng.choice(["silent", "mute", "equivocate", "split"]), seed=seed, jitter=True, leak=rng.random() < 0.5)
        assert s.run()
        for h in range(1, 11):
            for r in range(s.rounds[h] + 1):
                w = s.winner(h, r)
                if (h, r) in s.entered and w in s.honest:
                    d = max(s.decided[h][i][1] for i in s.honest) - s.entered[(h, r)] - 3 * s.x(r)
                    k = min(r, 1); worst[k] = max(worst[k], d); cnt[k] += 1
                    break
    out("   first good round of a height, time after the window: %d times in round 0, longest %.2f; %d times in a later round, longest %.2f  (bound 5)" % (cnt[0], worst[0], cnt[1], worst[1]))
    assert max(worst) <= 5

    out("== failed rounds per height and share of Byzantine blocks (bounds 1/g-1 with g=(1-a)(1-exp(-lambda)), and a; +- is one standard error)")
    for n, f, lam, seeds in ((4, 1, math.inf, 200), (10, 3, math.inf, 200), (10, 3, 3.0, 200), (25, 8, math.inf, 80)):
        for mode in ("silent", "mute", "equivocate", "split"):
            fr, bz = [], []
            for seed in range(seeds):
                s = Sim(n, f, 0, 40, byz=range(f), mode=mode, seed=5000 + seed, lam=lam); assert s.run()
                fr += [s.rounds[h] for h in range(1, 41)]
                bz += [next(s.decided[h][i] for i in s.honest)[0][2] in s.byz for h in range(1, 41)]
            a = f / n; g = (1 - a) * (1 - math.exp(-lam)); c = len(fr)
            m1, m2 = sum(fr) / c, sum(bz) / c
            e1 = math.sqrt(sum((x - m1) ** 2 for x in fr) / c / c); e2 = math.sqrt(m2 * (1 - m2) / c)
            out("   n=%-3d f=%-2d lambda=%-4s %-10s heights %-5d failed %.3f +- %.3f (bound %.3f)   Byzantine share %.3f +- %.3f (bound %.3f)" % (n, f, lam, mode, c, m1, e1, 1 / g - 1, m2, e2, a))
            assert m1 <= 1 / g - 1 + 3.5 * e1 and m2 <= a + 3.5 * e2
