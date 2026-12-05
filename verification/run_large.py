from safety_modelcheck import Cfg, check
for name, cfg in [("n=6 f=1 p=1 R=3", Cfg(6,1,1,3,2)), ("n=9 f=2 p=1 R=2", Cfg(9,2,1,2,2,raise_locks=False))]:
    r = check(cfg, 2400); print("PROTOCOL", name, "q=%d qf=%d qc=%d" % (cfg.q,cfg.qf,cfg.qc), r, flush=True)
