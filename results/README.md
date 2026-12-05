# Saved results

| Folder | Content |
|---|---|
| `ns3/favre/linux_drive` | FAVRE and the reference program, 10 runs each, log files on the Linux drive. The tables of the paper show this series |
| `ns3/favre/windows_drive_1`, `ns3/favre/windows_drive_2` | the same runs, with the log files on the Windows drive |
| `ns3/other_protocols` | PBFT, Tendermint, HotStuff, proof of stake and the reference program on an earlier computer, 10 runs each |
| `client` | Hyperledger Besu: one file per run, one line per node |

The program `../analysis/make_results.py` turns the collected data into the numbers of the paper.

## Network simulator

`summary.csv` has one line per run. The columns are the same as in every `metrics.csv`:

| Column | Meaning |
|---|---|
| `user_cpu_s`, `system_cpu_s` | CPU time of the simulation process, in seconds |
| `memory_kb` | largest memory of the simulation process |
| `total_time_s` | simulated time (FAVRE: without the pause of 0.05 s between two blocks) |
| `confirmed_tx` | confirmed transactions |
| `latency_s` | mean time from the proposal until the last validator has committed the block |
| `throughput_tps` | confirmed transactions per second |
| `blocks`, `timeouts` | number of blocks and of timeouts (only in `summary.csv`) |

Every simulated value is the same in all runs, because the simulator is deterministic. Only CPU time and memory change a little from run to run. So only the log of run 1 is stored for each setting.

FAVRE was run on an Intel Core i7-8565U (4 cores, 1.8 GHz) with 8 GB of memory, Windows 10 with WSL 2, Debian 12, g++ 12.2 and ns-3.43 (release build). Programs that write their log to the Windows drive (`/mnt/c`) need 3 to 4 times as much CPU time, because every write has to cross the border between the two systems.

The other protocols were run on an earlier computer, also with WSL. The reference program was run on both computers and joins them: it needs almost the same CPU time on both.

In the saved values of HotStuff, the latency contains waits for view timers and the run time does not. The paper leaves these waits out of all columns. `../analysis/make_results.py` does this calculation.

## Ethereum client

Every file holds one run with 10 nodes. Every line is the mean of the lines that one node wrote after each block.

All runs were made on one laptop, Lenovo LOQ 15IRX9: Intel Core i7-13650HX (14 cores, 2.6 GHz), 24 GB of DDR5 memory, 512 GB SSD, Windows with WSL. All ten containers ran in one Docker network.

| File | Run |
|---|---|
| `series1_*.csv` | January 2026, main series: IBFT 2.0, QBFT, proof of stake, FAVRE |
| `series1b_*.csv` | January 2026, second runs of IBFT 2.0 and FAVRE |
| `series2a_*.csv`, `series2b_*.csv` | August 2026, loads A and B: proof of stake, FAVRE |

| Column | Meaning |
|---|---|
| `userCpuTime`, `systemCpuTime` | CPU time of the process, in seconds |
| `peakMemoryUsageKB` | largest memory of the Java machine |
| `throughput` | confirmed transactions per second |
| `avgLatency` | mean time from the arrival of a transaction at the node until the node commits its block, in seconds |
