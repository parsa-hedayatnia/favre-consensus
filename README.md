# FAVRE: Fast Agreement with Verifiable Randomized Election

Code and data of the paper

> **FAVRE: Proof-of-Stake Byzantine Agreement with a Private Leader Lottery and an Optimistic Fast Path**
> Parsa Hedayatnia, Tina Tavakkoli, Hadi Amini, Mohammad Allahbakhsh, Haleh Amintoosi
> Ferdowsi University of Mashhad

## What is FAVRE?

FAVRE is a protocol with which the validators of a blockchain agree on the next block.

- **Private lottery.** In every round each validator draws a ticket with a verifiable random function. The best ticket leads. The chance to lead is exactly the share of the stake, and nobody can influence it. Nobody knows the leader before it speaks.
- **Fast path.** If at most `P` voting power is missing, one round of voting decides a block.
- **Slow path.** Otherwise a second vote decides in the same round.
- **Safety.** Byzantine voting power `F` is tolerated if the total voting power is at least `3F + 2P + 1`, for every distribution of voting power.

## Folders

| Folder | Content |
|---|---|
| [`ns3`](ns3) | the fast path in the network simulator ns-3, with 25 validators |
| [`besu`](besu) | the slow path in the Ethereum client Hyperledger Besu, with 10 validators |
| [`verification`](verification) | programs that check the rules of the protocol |
| [`analysis`](analysis) | from the data to the numbers of the paper |
| [`results`](results) | saved results of all runs |

Every folder has its own README.

## Main results

Network simulator, 25 validators, 8 blocks of 20 transactions:

| Protocol | Latency (s) | Run time (s) | Throughput (tx/s) |
|---|---|---|---|
| PBFT | 1.309 | 11.90 | 13.4 |
| Tendermint | 0.400 | 5.00 | 32.0 |
| HotStuff (without its timeouts) | 0.660 | 6.26 | 25.6 |
| Proof of stake | 0.200 | 3.20 | 50.0 |
| **FAVRE, 22 of 25 votes (main setting)** | **0.035** | **2.21** | **72.5** |
| FAVRE, 17 of 25 votes | 0.034 | 2.20 | 72.8 |
| FAVRE, 25 of 25 votes | 1.389 | 13.05 | 12.3 |

With 22 of 25 votes FAVRE tolerates six Byzantine validators, and the fast path works as long as at most three votes are missing. With 17 votes it tolerates two, with 25 votes eight.

The programs wait for different fixed times between their steps. So the table compares the programs, not only the protocols. Of one height of FAVRE only 9% is network time.

Ethereum client, 10 validators, main series:

| Protocol | Latency (s) | CPU time (s) |
|---|---|---|
| IBFT 2.0 | 6.56 | 38.6 |
| QBFT | 7.27 | 44.8 |
| Proof of stake | 2.66 | 45.4 |
| **FAVRE** | **0.82** | **52.2** |

IBFT 2.0 and QBFT start a block after the full block period, FAVRE and proof of stake after one fifth of it. Most of the difference to IBFT 2.0 and QBFT comes from this block timing.

Safety: exhaustive search of ten small settings, 6 million random runs and 1500 runs of the whole protocol found no violation. All variants that were weakened on purpose fail.

## Quick start

Network simulator (Linux or WSL, ns-3.43):

```bash
cd ns3
python3 run_all.py --ns3 ~/ns-allinone-3.43/ns-3.43
```

Checks of the protocol and numbers of the paper (Python 3, no extra packages):

```bash
cd verification
python election_checks.py
cd ../analysis
python make_results.py
```

Ethereum client: see [`besu/README.md`](besu/README.md).

## Which folder gives which result

| Question of the paper | Programs | Saved results |
|---|---|---|
| Q1 Is the protocol safe? | `verification/` | `verification/*_results.txt` |
| Q2 How fast is the fast path? | `ns3/` | `results/ns3/` |
| Q3 How fast is the slow path in a real client? | `besu/` | `results/client/` |
| Q4 Do the validators lead as often as their stake says? | `analysis/run_fairness.py` | `analysis/data/model_fairness*.csv` |
| Q5 What does a Byzantine leader cost? | `analysis/run_faults.py` | `analysis/data/model_faults.csv` |

## What the prototypes leave out

The two prototypes run rounds without faulty validators. The program for ns-3 has the fast path only and no cryptography. The module for Besu has the slow path with real signatures. The complete protocol, with the round change, runs in the simulator of the folder `verification`. The paper lists all differences between specification and prototypes.

The sources of the other protocols for ns-3 are not part of this repository, only their results.

## Licence

- `ns3` uses ns-3 and has its licence, GPL 2.0 (`ns3/LICENSE`).
- `besu` uses Hyperledger Besu and has its licence, Apache 2.0 (`besu/LICENSE`).

## Citation

See [`CITATION.cff`](CITATION.cff).
