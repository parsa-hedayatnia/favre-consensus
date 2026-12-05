# Programs that check the protocol

Run them with Python 3. No extra packages are needed. The text files hold the output of our runs.

| Program | Output | What it checks |
|---|---|---|
| `async_modelcheck.py` | `async_modelcheck_results.txt` | safety, all runs, free message order (small settings), and weakened variants that must fail |
| `async_random.py` | `async_random_results.txt` | safety, random runs, free message order (up to 25 validators, also the settings of the prototypes), and weakened variants |
| `safety_modelcheck.py` | `modelcheck_results.txt` | safety, all runs, round by round (more rounds), and weakened variants |
| `run_large.py` | `modelcheck_results.txt` | the same for two larger settings |
| `weighted_check.py` | `weighted_results.txt` | quorum lemma and selection rule with unequal voting power |
| `protocol_check.py 1500` | `check_results.txt` | whole protocol: agreement, every height decided, latency, messages, failed rounds, attacks |
| `election_checks.py` | `election_results.txt` | lottery: winning chances, empty rounds, linear score |

Lines with "MUTANT" or "STRAWMAN" are broken on purpose. They must show a violation; this shows that the programs can find mistakes.

For a short trial run `python election_checks.py` (a few seconds) or `python protocol_check.py 50` (about five minutes). The model checkers need much longer.

`data/node_status.csv` holds the stakes of the 25 validators; `election_checks.py` uses the stakes of round 1.
