r"""Turn the data files into everything the paper needs.  The files go to the folder out:
   numbers.tex      every measured number in the text  (\res{key})
   tab_*.tex        bodies of the result tables
   plots/*.csv      data of the result figures
Run it again whenever a file in data/ changes:   python make_results.py"""
import collections, csv, io, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "data")
OUT = os.path.join(HERE, "out")
os.makedirs(os.path.join(OUT, "plots"), exist_ok=True)

# ---------------------------------------------------------------- facts about the programs
SIM_NAME = {"pbft": "PBFT", "tendermint": "Tendermint", "hotstuff": "HotStuff", "pos": "Proof of stake", "ref1": "Reference program", "ref2": "Reference program",
            "favre22": r"\textbf{\proto, 22 of 25}", "favre17": r"\proto, 17 of 25", "favre25": r"\proto, 25 of 25"}
SIM_WAIT = {"pbft": r"0.4\,s per step, 0.2\,s between blocks", "tendermint": r"0.1\,s per step", "hotstuff": r"none; view timer 10\,s", "pos": r"0.1\,s per step, 0.2\,s between blocks",
            "favre22": r"0.21\,s per block, 0.05\,s between blocks", "favre17": "the same", "favre25": "the same"}
MAIN = "favre22"                                   # the main setting: 22 of 25 votes decide a block
FAVRE = [MAIN, "favre17", "favre25"]
SIM_ORDER = ["pbft", "tendermint", "hotstuff", "pos"] + FAVRE
SERIES_NAME = [("windows_drive_1", "Windows drive, series 1"), ("windows_drive_2", "Windows drive, series 2"), ("linux_drive", "Linux drive")]
WINDOW, LEADER_WAIT, COMMIT_WAIT, PAUSE = 0.15, 0.05, 0.01, 0.05   # prototype in the network simulator, seconds
TIMEOUT_LIMIT = 5.0                               # a HotStuff block that takes longer has waited for a timer
CL_NAME = {"ibft": "IBFT 2.0", "qbft": "QBFT", "pos": "Proof of stake", "favre": r"\textbf{\proto}"}
CL_ORDER = ["ibft", "qbft", "pos", "favre"]

NUM = collections.OrderedDict()


def put(key, value):
    NUM[key] = value


def rows(name):
    return list(csv.DictReader(io.open(os.path.join(D, name), encoding="utf-8")))


def mean(x):
    return sum(x) / len(x)


def sd(x):                                        # sample standard deviation
    m = mean(x)
    return math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1)) if len(x) > 1 else 0.0


def write(name, text):
    with io.open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("%-28s %d lines" % (name, text.count("\n")))


def plot(name, head, data):
    write("plots/" + name, ",".join(head) + "\n" + "".join(",".join(str(v) for v in r) + "\n" for r in data))


def big(x):                                       # 59728 -> 59\,728
    s = "%d" % round(x)
    return s if len(s) < 5 else s[:-3] + r"\," + s[-3:]


# ================================================================= 1. network simulator
run = collections.defaultdict(list)
for r in rows("ns3_runs.csv"):
    run[r["program"]].append(r)
blocks = collections.defaultdict(list)
for r in rows("ns3_blocks.csv"):
    blocks[r["program"]].append((float(r["proposed_s"]), float(r["confirmed_s"])))

sim = {}
for p, rr in run.items():
    g = lambda k: [float(x[k]) for x in rr]
    total = [float(x["user_cpu_s"]) + float(x["system_cpu_s"]) for x in rr]
    sim[p] = dict(runs=len(rr), lat=mean(g("latency_s")), time=mean(g("total_time_s")), tps=mean(g("throughput_tps")), tx=mean(g("confirmed_tx")),
                  ucpu=mean(g("user_cpu_s")), ucpu_sd=sd(g("user_cpu_s")), scpu=mean(g("system_cpu_s")), scpu_sd=sd(g("system_cpu_s")), cpu=mean(total), cpu_sd=sd(total),
                  mem=mean(g("memory_kb")), mem_sd=sd(g("memory_kb")))
# HotStuff: the saved latency contains timeouts, the saved time does not; leave the timeouts out of both
d = [c - a for a, c in blocks["hotstuff"]]
ok = [x for x in d if x < TIMEOUT_LIMIT]
late = [x for x in d if x >= TIMEOUT_LIMIT]
sim["hotstuff"]["lat"] = mean(ok)
put("sim.hotstuff.late", len(late))
put("sim.hotstuff.ok", len(ok))
put("sim.hotstuff.latemin", "%.0f" % min(late))
put("sim.hotstuff.latemax", "%.0f" % max(late))
put("sim.hotstuff.end", "%.0f" % max(c for _, c in blocks["hotstuff"]))
put("sim.hotstuff.savedlat", "%.1f" % mean(d))
# our prototype: time from the start of the first height to the last decision, with the pauses between the blocks
for p in FAVRE:
    b = blocks[p]
    el = max(c for _, c in b) - (min(a for a, _ in b) - WINDOW - LEADER_WAIT)
    sim[p].update(nopause=sim[p]["time"], nopause_tps=sim[p]["tps"], time=el, tps=sim[p]["tx"] / el)
    put("sim.%s.nopause" % p, "%.2f" % sim[p]["nopause"])
    put("sim.%s.nopausetps" % p, "%.1f" % sim[p]["nopause_tps"])
# time between two decisions, from the first to the last block
for p in ("pbft", "pos"):
    c = sorted(c for _, c in blocks[p])
    put("sim.%s.period" % p, "%.1f" % ((c[-1] - c[0]) / (len(c) - 1)))
d25 = [c - a for a, c in blocks["favre25"]]
put("sim.favre25.others", "%.2f" % mean([x for x in d25 if x < TIMEOUT_LIMIT]))
put("sim.favre25.waited", sum(x >= TIMEOUT_LIMIT for x in d25))
nb = len(blocks[MAIN])
put("sim.blocks", nb)
put("sim.tx", "%d" % sim[MAIN]["tx"])
put("sim.runs", sim["pbft"]["runs"])
for p in SIM_ORDER:
    s = sim[p]
    put("sim.%s.lat" % p, "%.3f" % s["lat"])
    put("sim.%s.latms" % p, "%.0f" % (1000 * s["lat"]))
    put("sim.%s.time" % p, "%.2f" % s["time"])
    put("sim.%s.perblock" % p, "%.3f" % (s["time"] / nb))
    put("sim.%s.tps" % p, "%.1f" % s["tps"])
for p in ("pbft", "tendermint", "hotstuff", "pos"):
    put("sim.%s.latratio" % p, "%.0f" % (sim[p]["lat"] / sim[MAIN]["lat"]))
    put("sim.%s.tpsratio" % p, "%.1f" % (sim[MAIN]["tps"] / sim[p]["tps"]))
put("sim.latdiff", "%.1f" % (1000 * (sim[MAIN]["lat"] - sim["favre17"]["lat"])))
per = sim[MAIN]["nopause"] / nb                   # one height without the pause
net = per - WINDOW - LEADER_WAIT - COMMIT_WAIT
put("sim.height", "%.3f" % per)
put("sim.heightms", "%.0f" % (1000 * per))
put("sim.windowms", "%.0f" % (1000 * WINDOW))
put("sim.leaderms", "%.0f" % (1000 * LEADER_WAIT))
put("sim.commitms", "%.0f" % (1000 * COMMIT_WAIT))
put("sim.pausems", "%.0f" % (1000 * PAUSE))
put("sim.networkms", "%.0f" % (1000 * net))
put("sim.networkshare", "%.0f" % (100 * net / per))
put("sim.waitshare", "%.0f" % (100 * (1 - net / per)))
put("sim.waitms", "%.0f" % (1000 * (WINDOW + LEADER_WAIT + COMMIT_WAIT)))

out = ""
for p in SIM_ORDER:
    s = sim[p]
    note = {"hotstuff": r"$^{a}$", "favre25": r"$^{b}$"}.get(p, "")
    both = note if p == "hotstuff" else ""
    out += "%s & %.3f%s & %.2f%s & %.1f%s & %s\\\\\n" % (SIM_NAME[p], s["lat"], note, s["time"], both, s["tps"], both, SIM_WAIT[p])
    if p == "pos":
        out += "\\midrule\n"
write("tab_sim.tex", out)
plot("sim_compare.csv", ["y", "name", "latency_ms", "tps"],
     [[k, {"pbft": "PBFT", "tendermint": "Tendermint", "hotstuff": "HotStuff", "pos": "Proof of stake", MAIN: "FAVRE"}[p], "%.4f" % (1000 * sim[p]["lat"]), "%.4f" % sim[p]["tps"]]
      for k, p in enumerate([MAIN, "pos", "hotstuff", "tendermint", "pbft"])])

# ------------- resources: two computers, joined by the reference program
pm = lambda m, s, n: "$%.*f\\pm%.*f$" % (n, m, n, s)
out = ""
for ref, title, programs in (("ref1", "Computer 1", ("pbft", "tendermint", "hotstuff", "pos", "ref1")), ("ref2", "Computer 2", FAVRE + ["ref2"])):
    out += "\\multicolumn{6}{@{}l}{\\emph{%s}}\\\\\n" % title
    for p in programs:
        s = sim[p]
        s["cpurel"], s["memrel"] = s["cpu"] / sim[ref]["cpu"], s["mem"] / sim[ref]["mem"]
        out += "%s & %s & %s & %s & %.2f & %.2f\\\\\n" % (SIM_NAME[p], pm(s["ucpu"], s["ucpu_sd"], 3), pm(s["scpu"], s["scpu_sd"], 3), pm(s["mem"] / 1024, s["mem_sd"] / 1024, 1), s["cpurel"], s["memrel"])
        put("sim.%s.ucpu" % p, "%.3f" % s["ucpu"])
        put("sim.%s.cpu" % p, "%.2f" % s["cpu"])
        put("sim.%s.mem" % p, "%.0f" % (s["mem"] / 1024))
        put("sim.%s.cpurel" % p, "%.1f" % s["cpurel"])
        put("sim.%s.memrel" % p, "%.2f" % s["memrel"])
        put("sim.%s.memmore" % p, "%.0f" % (100 * (s["memrel"] - 1)))
    if ref == "ref1":
        out += "\\midrule\n"
write("tab_simres.tex", out)
for p in ("pbft", "tendermint", "hotstuff", "pos"):
    put("sim.%s.cpuvs.%s" % (MAIN, p), "%.1f" % (sim[MAIN]["cpurel"] / sim[p]["cpurel"]))

# ------------- the three series of runs on computer 2
ser = collections.defaultdict(list)
same = collections.defaultdict(set)
for r in rows("ns3_series.csv"):
    ser[(r["series"], r["program"])].append(float(r["user_cpu_s"]) + float(r["system_cpu_s"]))
    same[r["program"]].add(("%.4f" % float(r["total_time_s"]), "%.2f" % float(r["throughput_tps"]), "%.4f" % float(r["latency_s"]), r["confirmed_tx"], r["blocks"], r["timeouts"]))
assert all(len(same[p]) == 1 for p in FAVRE + ["ref2"]), same
put("sim.allruns", big(sum(len(v) for k, v in ser.items() if k[1] == MAIN)))
out = ""
for p in FAVRE + ["ref2"]:
    time, tps, lat, tx, bl, to = min(same[p])
    first = ("--", "--") if p == "ref2" else ("%.1f" % (1000 * float(lat)), "%.4f" % float(time))
    out += "%s & %s & %s & %s & %s & %s & %s\\\\\n" % ((SIM_NAME[p], bl) + first + tuple(pm(mean(ser[(s, p)]), sd(ser[(s, p)]), 2) for s, _ in SERIES_NAME))
write("tab_series.tex", out)
drive = [mean(ser[(s, p)]) / mean(ser[("linux_drive", p)]) for s in ("windows_drive_1", "windows_drive_2") for p in FAVRE + ["ref2"]]
put("sim.drive.min", "%.1f" % min(drive))
put("sim.drive.max", "%.1f" % max(drive))
put("sim.drive.ref", "%.2f" % mean(ser[("windows_drive_1", "ref2")]))

plot("breakdown.csv", ["part", "ms"], [["window", 1000 * WINDOW], ["leader", 1000 * LEADER_WAIT], ["network", round(1000 * net, 1)], ["commit", 1000 * COMMIT_WAIT]])

# ================================================================= 2. Ethereum client
cl = collections.defaultdict(lambda: collections.defaultdict(list))
for r in rows("client_nodes.csv"):
    for k in ("user_cpu_s", "system_cpu_s", "memory_kb", "throughput_tps", "latency_s"):
        cl[(r["series"], r["protocol"])][k].append(float(r[k]))
    cl[(r["series"], r["protocol"])]["cpu_s"].append(float(r["user_cpu_s"]) + float(r["system_cpu_s"]))
out = ""
for p in CL_ORDER:
    c = cl[("1", p)]
    out += "%s & %s & %s & %s & %s & %s & %s\\\\\n" % (CL_NAME[p], pm(mean(c["latency_s"]), sd(c["latency_s"]), 2), pm(mean(c["throughput_tps"]), sd(c["throughput_tps"]), 2),
        pm(mean(c["user_cpu_s"]), sd(c["user_cpu_s"]), 1), pm(mean(c["system_cpu_s"]), sd(c["system_cpu_s"]), 1), pm(mean(c["cpu_s"]), sd(c["cpu_s"]), 1), pm(mean(c["memory_kb"]) / 1024, sd(c["memory_kb"]) / 1024, 0))
write("tab_client.tex", out)
out = ""
for p in ("pos", "favre"):
    a, b = cl[("2A", p)], cl[("2B", p)]
    out += "%s & %s & %s & %s & %s & %s & %s\\\\\n" % (CL_NAME[p], pm(mean(a["latency_s"]), sd(a["latency_s"]), 2), pm(mean(a["throughput_tps"]), sd(a["throughput_tps"]), 2), pm(mean(a["cpu_s"]), sd(a["cpu_s"]), 1),
        pm(mean(b["latency_s"]), sd(b["latency_s"]), 2), pm(mean(b["throughput_tps"]), sd(b["throughput_tps"]), 2), pm(mean(b["cpu_s"]), sd(b["cpu_s"]), 1))
write("tab_client2.tex", out)
for (s, p), c in cl.items():
    put("cl.%s.%s.lat" % (s, p), "%.2f" % mean(c["latency_s"]))
    put("cl.%s.%s.latsd" % (s, p), "%.2f" % sd(c["latency_s"]))
    put("cl.%s.%s.tps" % (s, p), "%.2f" % mean(c["throughput_tps"]))
    put("cl.%s.%s.cpu" % (s, p), "%.0f" % mean(c["cpu_s"]))
    put("cl.%s.%s.mem" % (s, p), "%.0f" % (mean(c["memory_kb"]) / 1024))
put("cl.nodes", len(cl[("1", "favre")]["latency_s"]))
L = lambda s, p: mean(cl[(s, p)]["latency_s"])
for p in ("pos", "qbft", "ibft"):
    put("cl.1.ratio.%s" % p, "%.1f" % (L("1", p) / L("1", "favre")))
cpu = lambda s, p: mean(cl[(s, p)]["cpu_s"])
more = {p: 100 * (cpu("1", "favre") / cpu("1", p) - 1) for p in ("pos", "qbft", "ibft")}
for p in more:
    put("cl.1.cpumore.%s" % p, "%.0f" % more[p])
put("cl.1.cpumore.min", "%.0f" % min(more.values()))
put("cl.1.cpumore.max", "%.0f" % max(more.values()))
for s in ("2A", "2B"):
    put("cl.%s.cpumore.pos" % s, "%.0f" % (100 * (cpu(s, "favre") / cpu(s, "pos") - 1)))
mem = lambda s, p: mean(cl[(s, p)]["memory_kb"])
put("cl.1.memmin", "%.0f" % (min(mem("1", p) for p in CL_ORDER) / 1024))
put("cl.1.memmax", "%.0f" % (max(mem("1", p) for p in CL_ORDER) / 1024))
q = cl[("1", "qbft")]["throughput_tps"]
put("cl.1.qbft.tpsmin", "%.1f" % min(q))
put("cl.1.qbft.tpsmax", "%.1f" % max(q))
t3 = [mean(cl[("1", p)]["throughput_tps"]) for p in ("ibft", "pos", "favre")]
put("cl.1.tpsmin", "%.2f" % min(t3))
put("cl.1.tpsmax", "%.2f" % max(t3))
plot("client_latency.csv", ["y", "name", "mean", "sd"], [[k, {"ibft": "IBFT 2.0", "qbft": "QBFT", "pos": "Proof of stake", "favre": "FAVRE"}[p], "%.4f" % L("1", p), "%.4f" % sd(cl[("1", p)]["latency_s"])] for k, p in enumerate(reversed(CL_ORDER))])

# ================================================================= 3. fairness of the lottery
val = [(int(r["validator"]), float(r["stake"])) for r in rows("stakes.csv")]
W = sum(w for _, w in val)
fair = rows("model_fairness.csv")
smm = {r["variant"]: r for r in rows("model_fairness_summary.csv")}
R = int(smm["exact"]["rounds"])
put("fair.validators", len(val))
put("fair.rounds", big(R))
put("fair.smallest", "%.2f" % (100 * min(w for _, w in val) / W))
put("fair.largest", "%.2f" % (100 * max(w for _, w in val) / W))
for v in smm:
    put("fair.%s.chi" % v, "%.1f" % float(smm[v]["chi2"]))
    put("fair.%s.maxdiff" % v, "%.2f" % (100 * float(smm[v]["max_abs_difference"])))
    put("fair.%s.tv" % v, "%.2f" % (100 * float(smm[v]["total_variation"])))
    put("fair.%s.empty" % v, "%.2f" % (100 * float(smm[v]["empty_share"])))
put("fair.emptytheory", "%.2f" % (100 * math.exp(-3)))
put("fair.chilimit", "36.4")
put("fair.df", len(val) - 1)


def linear_exact(lam):
    """exact winning probabilities of the linear score u/w (numerical integration); lam=None: everybody is a candidate"""
    p = [w / W for _, w in val]
    # density of W*s_i is p_i on (0, 1/p_i]; the winner is decided at the smallest value
    end = lam if lam else 1 / min(p)
    n = 200000
    win = [0.0] * len(p)
    h = end / n
    for k in range(n):
        t = (k + 0.5) * h
        surv = [max(0.0, 1 - q * t) for q in p]
        prod = 1.0
        for s in surv:
            prod *= s
        if prod <= 0.0:
            if t > 1 / max(p):
                break
        for i, q in enumerate(p):
            if surv[i] > 0:
                win[i] += q * prod / surv[i] * h
    tot = sum(win)
    return [x / tot for x in win], tot


lin, tot = linear_exact(None)
lin3, tot3 = linear_exact(3.0)
share = [w / W for _, w in val]
put("fair.linear.exacttv", "%.2f" % (50 * sum(abs(a - b) for a, b in zip(lin, share))))
k = max(range(len(val)), key=lambda i: val[i][1])
put("fair.linear.exactlargest", "%.2f" % (100 * lin[k]))
put("fair.linear3.exactempty", "%.2f" % (100 * (1 - tot3)))
data = []
order = sorted(range(len(val)), key=lambda i: share[i])
for i in order:
    r = fair[i]
    data.append(["%.4f" % (100 * share[i]), "%.4f" % (100 * (float(r["win_exact"]) - share[i])), "%.4f" % (100 * (float(r["win_linear"]) - share[i])), "%.4f" % (100 * (lin[i] - share[i])),
                 "%.4f" % (196 * math.sqrt(share[i] * (1 - share[i]) / R))])
plot("fairness.csv", ["share", "exact", "linear", "lineartheory", "band"], data)
inside = sum(abs(float(r[1])) <= float(r[4]) for r in data)
insidelin = sum(abs(float(r[2])) <= float(r[4]) for r in data)
put("fair.exact.inside", inside)
put("fair.linear.inside", insidelin)
plot("fairness_band.csv", ["share", "hi", "lo"], [["%.3f" % x, "%.4f" % (196 * math.sqrt(x / 100 * (1 - x / 100) / R)), "%.4f" % (-196 * math.sqrt(x / 100 * (1 - x / 100) / R))] for x in [i * 0.25 for i in range(0, 37)]])

# ================================================================= 4. Byzantine leaders
fl = rows("model_faults.csv")
get = lambda lam, mode, win, k: next(r for r in fl if r["lambda"] == lam and r["mode"] == mode and r["window"] == win and int(r["byzantine"]) == k)
F = lambda r, k: float(r[k])
nmax = max(int(r["byzantine"]) for r in fl)
put("fault.n", fl[0]["n"])
put("fault.heights", big(int(fl[0]["heights"])))
put("fault.settings", len(fl))
worst = max((F(r, "failed_mean") - F(r, "failed_bound")) / F(r, "failed_se") for r in fl if F(r, "failed_se") > 0)
put("fault.worstz", "%.1f" % worst)
put("fault.above", sum(1 for r in fl if F(r, "failed_se") > 0 and F(r, "failed_mean") > F(r, "failed_bound") + 2 * F(r, "failed_se")))
put("fault.maxbyzshare", "%.1f" % (100 * max(F(r, "byz_share") for r in fl)))
out = ""
for lam, lname in (("inf", r"$\infty$"), ("3", "3")):
    for k in range(0, nmax + 1):
        cells = []
        for mode in ("mute", "equivocate", "split"):
            if k == 0 and mode != "mute":
                cells.append("--")
            else:
                r = get(lam, mode, "fixed", k)
                cells.append("$%.3f\\pm%.3f$" % (F(r, "failed_mean"), F(r, "failed_se")))
        r0 = get(lam, "mute", "fixed", k)
        r1 = get(lam, "mute", "early", k)
        sh = "--" if k == 0 else "%.1f" % (100 * max(F(get(lam, m, w, k), "byz_share") for m in ("mute", "equivocate", "split") for w in ("fixed", "early")))
        t0 = max(F(get(lam, m, "fixed", k), "time_mean") for m in (("mute",) if k == 0 else ("mute", "equivocate", "split")))
        t1 = max(F(get(lam, m, "early", k), "time_mean") for m in (("mute",) if k == 0 else ("mute", "equivocate", "split")))
        out += "%s & %d & %.3f & %s & %s & %.1f & %.1f\\\\\n" % (lname if k == 0 else "", k, F(r0, "failed_bound"), " & ".join(cells), sh, t0, t1)
    if lam == "inf":
        out += "\\midrule\n"
write("tab_faults.tex", out)
for lam in ("inf", "3"):
    for k in range(0, nmax + 1):
        r = get(lam, "mute", "fixed", k); e = get(lam, "mute", "early", k)
        put("fault.%s.%d.failed" % (lam, k), "%.3f" % F(r, "failed_mean"))
        put("fault.%s.%d.se" % (lam, k), "%.3f" % F(r, "failed_se"))
        put("fault.%s.%d.bound" % (lam, k), "%.3f" % F(r, "failed_bound"))
        put("fault.%s.%d.time" % (lam, k), "%.1f" % F(r, "time_mean"))
        put("fault.%s.%d.timeearly" % (lam, k), "%.1f" % F(e, "time_mean"))
put("fault.slow3", "%.1f" % (F(get("inf", "mute", "fixed", 3), "time_mean") / F(get("inf", "mute", "fixed", 0), "time_mean")))
data = [[100.0 * k / int(fl[0]["n"]), "%.4f" % F(get("inf", "mute", "fixed", k), "failed_mean"), "%.4f" % F(get("3", "mute", "fixed", k), "failed_mean"),
         "%.4f" % (1.96 * F(get("inf", "mute", "fixed", k), "failed_se")), "%.4f" % (1.96 * F(get("3", "mute", "fixed", k), "failed_se"))] for k in range(0, nmax + 1)]
plot("faults.csv", ["alpha", "inf", "three", "infci", "threeci"], data)

# ================================================================= numbers.tex
t = "% written by make_results.py -- do not edit\n"
for k, v in NUM.items():
    t += "\\defres{%s}{%s}\n" % (k, v)
write("numbers.tex", t)
