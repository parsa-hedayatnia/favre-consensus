# FAVRE consensus simulation using NS-3

This program simulates the fast path of FAVRE (Fast Agreement with Verifiable Randomized Election) in the network simulator NS-3: 25 validators decide 8 blocks of 20 transactions.

## Features

- 🏗️ **FAVRE fast path** with:
  - Election phase (every validator sends a ticket, the best ticket leads)
  - Proposal phase
  - Voting phase (one round, 22 of 25 votes; also 17 and 25)
  - Commit phase
  - View-change message after a timeout
- 📊 Lottery weighted by stake
- 🌐 Hierarchical network topology with:
  - 5 node groups (25 nodes total)
  - Backbone connections between group leaders
  - Inner-group connections
- 📨 Custom message types for tickets, blocks, votes, commits and view changes
- ⏱️ Timeout handling
- 📈 Output of latency, throughput, CPU time and memory
- 📊 NetAnim visualization support

## Requirements

- NS-3.43 (Linux or WSL)
- C++17 compatible compiler, CMake
- Python 3.x (for the run script)
- NetAnim (included in NS-3)

Install them on Ubuntu or Debian:

```bash
sudo apt update
sudo apt install build-essential python3 cmake
```

Download NS-3.43 from https://www.nsnam.org/releases/ns-3-43/ and unpack it, for example to `~/ns-allinone-3.43`.

## Usage

### All settings with one command

```bash
python3 run_all.py --ns3 ~/ns-allinone-3.43/ns-3.43
```

The script copies `favre.cc` to the `scratch` folder of NS-3, builds it as a release build and runs every setting 10 times.
It writes `own_results/summary.txt` and `own_results/summary.csv`, and for every run the log and `metrics.csv`.
Use `--runs 1` for a short trial. If NS-3 was never built before, the first build takes 30 to 60 minutes.

With WSL, put this folder on the Linux drive (for example `~/favre`), not on `/mnt/c`. The program writes log files, and on a Windows drive it needs 3 to 4 times as much CPU time. The simulated times are the same everywhere.

### One run by hand

```bash
cp favre.cc ~/ns-allinone-3.43/ns-3.43/scratch/
cd ~/ns-allinone-3.43/ns-3.43
./ns3 configure -d release
./ns3 build favre
./ns3 run "favre --data=/path/to/this/folder/data --votes=22"
```

| Option | Meaning |
|---|---|
| `--data` | folder with the two data sets |
| `--votes` | votes that decide a block: 22 is the main setting of the paper, 17 and 25 are the other two. Without this option the program uses 17 |
| `--reference=true` | reference program: an early version that stops after one block. The paper uses its CPU time and memory to compare two computers |

### View the animation

```bash
./NetAnim favre_network.xml
```

## Expected results

Simulated times are the same on every computer.

| Setting | Blocks | Transactions | Latency (s) | Run time without pauses (s) | Throughput (tx/s) |
|---|---|---|---|---|---|
| 22 of 25 votes (main setting) | 8 | 160 | 0.0351 | 1.8563 | 86.19 |
| 17 of 25 votes | 8 | 160 | 0.0336 | 1.8476 | 86.60 |
| 25 of 25 votes | 8 | 160 | 1.3893 | 2.5336 | 63.15 |

The program adds up the time of the 8 heights without the pause of 0.05 s between two blocks. The paper also counts the pauses: 2.21 s and 72.5 tx/s with 22 votes.

## Key components

### Network architecture

```mermaid
graph TD
    G0[Group 0 Leader] -->|Backbone| G1[Group 1 Leader]
    G0 -->|Backbone| G2[Group 2 Leader]
    G0 -->|Backbone| G3[Group 3 Leader]
    G0 -->|Backbone| G4[Group 4 Leader]

    subgraph Group 0
    G0 --> M0-1[Member 1]
    G0 --> M0-2[Member 2]
    G0 --> M0-3[Member 3]
    G0 --> M0-4[Member 4]
    end
```

All five group leaders are connected with each other. Every group leader is connected to the four members of its group.

### Message types

| Type code | Message | Description |
|---|---|---|
| 14 | SELECT_LEADER | ticket of a validator |
| 10 | PROPOSE | proposed block |
| 11 | VOTE | vote for a block |
| 12 | COMMIT | block that has enough votes |
| 13 | NEWVIEW | request for a new round |

## Data structures

### Block structure

```cpp
struct Block {
    int Id;
    int Height;
    int Round;
    double Timestamp;
    int ProposerId;
    std::string ProofStr;                  // proof of the winning ticket
    std::vector<UserTransaction> Txs;

    std::string serialize() const;
    static Block deserialize(const std::string& s);
};
```

### Node status

```cpp
struct NodeStatus {
    int Round;
    int Node_ID;
    double Stake;
    double Reputation;
    std::string Node_Role;
    int Vote_Count;
};
```

Only `Stake` is used by this program.

### Data sets

| File | Content |
|---|---|
| `data/Transactions_Dataset.csv` | 160 transactions, 20 per round |
| `data/Node_Status_Dataset.csv` | stake of the 25 validators in 8 rounds |

## Configuration

### Network parameters

```cpp
// Inner group links
PointToPointHelper innerGroup_p2p;
innerGroup_p2p.SetDeviceAttribute("DataRate", StringValue("10Mbps"));
innerGroup_p2p.SetChannelAttribute("Delay", StringValue("2ms"));

// Backbone links
PointToPointHelper backbone_p2p;
backbone_p2p.SetDeviceAttribute("DataRate", StringValue("100Mbps"));
backbone_p2p.SetChannelAttribute("Delay", StringValue("5ms"));
```

### Consensus parameters

| Parameter | Value |
|---|---|
| Validators | 25 |
| Votes that decide a block | option `--votes`: 22 (f = 6 and p = 3 in the terms of the paper: at most 3 votes may be missing), 17 (f = 2, p = 8) or 25 (f = 8, p = 0) |
| Window for tickets | 0.15 s |
| Wait of the leader before the proposal | 0.05 s |
| Wait before a commit | 0.01 s |
| Pause between two blocks | 0.05 s |
| Timeout of a round | 2 s, times 1.5 per round, at most 10 s |

## Analysis

The program tracks:

- Latency of every transaction: from the proposal until the last validator has committed its block
- Throughput
- CPU time and memory of the simulation process
- Number of timeouts (in the log)

## What the program leaves out

The program covers rounds without faulty validators. A deterministic function takes the place of the verifiable random function, and signatures are not computed. The second vote (slow path) and the reports of the round change are not part of it. The paper lists all differences between specification and program.
