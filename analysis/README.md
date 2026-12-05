# From the results to the numbers of the paper

Run the programs with Python 3. No extra packages are needed.

| Program | What it does |
|---|---|
| `make_results.py` | reads `data/` and writes every measured number, the result tables and the data of the plots to `out/` (LaTeX and CSV) |
| `run_fairness.py` | fairness experiment: 200 000 drawn rounds, writes `data/model_fairness*.csv` |
| `run_faults.py` | Byzantine leaders: runs the simulator of the whole protocol (`../verification/protocol_check.py`), writes `data/model_faults.csv` |
| `client_blocks.py` | calculates how many blocks a node of the Ethereum client saw in a run |

```bash
python make_results.py
```

`run_fairness.py` and `run_faults.py` use fixed random seeds, so they give the same files again. `run_faults.py 200 4` uses 200 seeds per setting and 4 processes.

| File in `data/` | Content |
|---|---|
| `ns3_runs.csv` | network simulator: one line per run. `favre22` (main setting), `favre17` and `favre25` are FAVRE with 22, 17 and 25 of 25 votes; `ref1` and `ref2` are the reference program on computer 1 and 2 |
| `ns3_series.csv` | network simulator: the three series of repeated runs |
| `ns3_blocks.csv` | network simulator: time of the proposal and of the decision of every block |
| `client_nodes.csv` | Ethereum client: one line per node. Series `1` and `1b` are the first and second run of January 2026, `2A` and `2B` are loads A and B of August 2026 |
| `stakes.csv` | stakes of the 25 validators |
| `model_*.csv` | results of `run_fairness.py` and `run_faults.py` |
