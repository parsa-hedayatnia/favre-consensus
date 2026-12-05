#!/usr/bin/env python3
"""Build favre.cc in ns-3 and run it.  Use it in Linux (also WSL).

    python3 run_all.py --ns3 ~/ns-allinone-3.43/ns-3.43             10 runs of each setting
    python3 run_all.py --ns3 ~/ns-allinone-3.43/ns-3.43 --runs 1    short trial

Settings: favre22 (main setting of the paper: 22 of 25 votes decide a block), favre17, favre25 (17 and 25 votes) and
reference (an early version of the program that stops after one block; it only shows how fast the computer is).
The results are written to the folder own_results.

Simulated times are the same on every computer.  CPU time is not.  With WSL, put this folder on the Linux drive:
the program writes log files, and on a Windows drive (/mnt/c) it needs 3 to 4 times as much CPU time."""
import argparse, csv, glob, io, os, platform, re, shutil, statistics, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "own_results")
MODULES = "core;network;internet;point-to-point;applications;mobility;netanim"
SETTINGS = [("favre22", ["--votes=22"]), ("favre17", []), ("favre25", ["--votes=25"]), ("reference", ["--reference=true"])]
# blocks, transactions, latency (s), total time (s), throughput (tx/s)
EXPECT = {"favre22": (8, 160, 0.0351, 1.8563, 86.19), "favre17": (8, 160, 0.0336, 1.8476, 86.60),
          "favre25": (8, 160, 1.3893, 2.5336, 63.15), "reference": (1, 20, 0.0420, 5.5944, 3.58)}
METRICS = ["user_cpu_s", "system_cpu_s", "memory_kb", "total_time_s", "confirmed_tx", "latency_s", "throughput_tps"]


def build(ns3):
    if not os.path.isfile(os.path.join(ns3, "ns3")):
        sys.exit("There is no ns-3 in " + ns3)
    shutil.copy(os.path.join(HERE, "favre.cc"), os.path.join(ns3, "scratch", "favre.cc"))
    tool = [sys.executable, "ns3"]
    first = not glob.glob(os.path.join(ns3, "cmake-cache", "CMakeCache.txt"))
    conf = ["configure", "-d", "release"] + (["--enable-modules=" + MODULES] if first else [])
    print("Building (the first build of ns-3 takes long) ...", flush=True)
    for step in (conf, ["build", "favre"]):
        p = subprocess.run(tool + step, cwd=ns3, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if p.returncode:
            sys.exit(p.stdout.decode("utf-8", "replace")[-3000:] + "\nThe build failed.")
    found = [f for f in glob.glob(os.path.join(ns3, "build", "scratch", "ns3*-favre*")) if os.access(f, os.X_OK)]
    if not found:
        sys.exit("The compiled program was not found.")
    return max(found, key=os.path.getmtime)


def run(binary, name, options, k):
    folder = os.path.join(OUT, name, str(k))
    os.makedirs(folder)
    subprocess.run([binary, "--data=" + os.path.join(HERE, "data")] + options, cwd=folder, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
    os.remove(os.path.join(folder, "favre_network.xml"))
    row = dict(zip(METRICS, io.open(os.path.join(folder, "metrics.csv")).read().split("\n")[1].split(",")))
    text = io.open(os.path.join(folder, "favre_logs.txt"), encoding="utf-8").read()
    row.update(setting=name, run=k, blocks=len(set(re.findall(r"COMMITTED Block (\d+) at", text))), timeouts=text.count("TIMEOUT"))
    return row


def check(name, rows):
    if name not in EXPECT:
        return ""
    want = EXPECT[name]
    for r in rows:
        got = (r["blocks"], int(r["confirmed_tx"]), float(r["latency_s"]), float(r["total_time_s"]), float(r["throughput_tps"]))
        if got[:2] != want[:2] or any(abs(a - b) > 0.005 * b for a, b in zip(got[2:], want[2:])):
            return "different from the paper"
    return "as in the paper"


def main():
    a = argparse.ArgumentParser(description="Build favre.cc in ns-3 and run it.")
    a.add_argument("--ns3", required=True, help="folder of ns-3.43")
    a.add_argument("--runs", type=int, default=10, help="runs of each setting (default 10)")
    a = a.parse_args()
    binary = build(os.path.abspath(os.path.expanduser(a.ns3)))
    shutil.rmtree(OUT, ignore_errors=True)
    rows = []
    for name, options in SETTINGS:
        print("Running " + name, flush=True)
        rows += [run(binary, name, options, k) for k in range(1, a.runs + 1)]

    with io.open(os.path.join(OUT, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, ["setting", "run"] + METRICS + ["blocks", "timeouts"])
        w.writeheader()
        w.writerows(rows)
    table = ["%-10s %4s %6s %12s %13s %8s %8s  %s" % ("setting", "runs", "blocks", "latency (s)", "run time* (s)", "tx/s", "CPU (s)", "check")]
    for name, _ in SETTINGS:
        r = [x for x in rows if x["setting"] == name]
        m = lambda *keys: statistics.mean(sum(float(x[k]) for k in keys) for x in r)
        table.append("%-10s %4d %6d %12.4f %13.4f %8.2f %8.3f  %s" % (
            name, len(r), r[0]["blocks"], m("latency_s"), m("total_time_s"), m("throughput_tps"), m("user_cpu_s", "system_cpu_s"), check(name, r)))
    table.append("* without the pause of 0.05 s between two blocks")
    cpu = re.search(r"model name\s*:\s*(.*)", io.open("/proc/cpuinfo").read())
    table.append("computer: %s, %s" % (cpu.group(1) if cpu else "?", platform.release()))
    io.open(os.path.join(OUT, "summary.txt"), "w", encoding="utf-8").write("\n".join(table) + "\n")
    print("\n".join(table))


if __name__ == "__main__":
    main()
