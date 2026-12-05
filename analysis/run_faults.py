"""Q5: what does a Byzantine leader cost?  Discrete-event simulator of the whole protocol (../verification/protocol_check.py).
n=10 validators with equal stake, f=3, p=0; k=0..3 of them are Byzantine.  Byzantine winners waste their round (mode 'mute'),
send different blocks to different validators ('equivocate'), or serve only a random half ('split').
Times are in units of Delta; delays are uniform in (0.1, 1) Delta.   python run_faults.py [seeds per setting] [processes]"""
import io, math, os, sys
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "verification"))
from protocol_check import Sim
H = 40


def one(task):
    n, f, k, lam, mode, early, seed = task
    s = Sim(n, f, 0, H, byz=range(k), mode=mode, seed=seed, lam=lam, jitter=True, early=early)
    assert s.run()
    rounds = [s.rounds[h] for h in range(1, H + 1)]
    byz = sum(next(s.decided[h][i] for i in s.honest)[0][2] in s.byz for h in range(1, H + 1))
    time = []
    for h in range(1, H + 1):
        t0 = min(s.start[(i, h)] for i in s.honest)
        time.append(max(s.decided[h][i][1] for i in s.honest) - t0)
    return rounds, byz, time


def stat(x):
    m = sum(x) / len(x)
    return m, math.sqrt(sum((y - m) ** 2 for y in x) / len(x) / len(x))


if __name__ == "__main__":
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    procs = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    out = io.open(os.path.join(HERE, "data", "model_faults.csv"), "w", newline="\n")
    out.write("n,f,byzantine,lambda,mode,window,heights,failed_mean,failed_se,failed_bound,byz_share,byz_share_se,time_mean,time_se\n")
    with Pool(procs) as pool:
        for n, f in ((10, 3),):
            for early in (False, True):
                for lam in (math.inf, 3.0):
                    for mode in ("mute", "equivocate", "split"):
                        for k in range(0, f + 1):
                            if k == 0 and mode != "mute":
                                continue
                            res = pool.map(one, [(n, f, k, lam, mode, early, 9000 + s) for s in range(seeds)])
                            fr = [x for r in res for x in r[0]]; tm = [x for r in res for x in r[2]]; b = sum(r[1] for r in res)
                            c = len(fr); a = k / n; g = (1 - a) * (1 - math.exp(-lam))
                            m, e = stat(fr); t, te = stat(tm); sh = b / c
                            out.write("%d,%d,%d,%s,%s,%s,%d,%.4f,%.4f,%.4f,%.4f,%.4f,%.3f,%.3f\n" % (n, f, k, "inf" if lam == math.inf else "3", mode, "early" if early else "fixed", c, m, e, 1 / g - 1, sh, math.sqrt(sh * (1 - sh) / c), t, te))
                            out.flush()
    out.close()
    print(io.open(os.path.join(HERE, "data", "model_faults.csv")).read())
