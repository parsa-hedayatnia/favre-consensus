# FAVRE in Hyperledger Besu

This folder holds the version of FAVRE (Fast Agreement with Verifiable Randomized Election) inside the Ethereum client Hyperledger Besu. It contains only our own files and changes, not the whole client.

| Path | Content |
|---|---|
| `overlay/` | 70 new files: the module `consensus/favre`, its start code in `app`, its options in `config` |
| `integration.patch` | changes in 17 files of Besu that connect the module with the client |
| `comparison/` | code of the comparison: `ibft.patch` and `qbft.patch` add our measuring code to the two BFT protocols of Besu, `pos.patch` adds the proof-of-stake protocol |
| `config/favreConfigFile.json` | example of a network with 10 validators |
| `pin.gradle` | keeps library versions that are in the list of verified files of this Besu version |
| `LICENSE` | Apache License 2.0, the licence of Besu |

All of it fits to the Besu version of 28 November 2025, commit `b2c70a45503a71a9767e056ba6a9e94870bd502c`.

## Requirements

- Linux or WSL, Git
- Java 21
- Docker

## Build

```bash
git clone https://github.com/hyperledger/besu.git
cd besu
git checkout b2c70a45503a71a9767e056ba6a9e94870bd502c
cp -r /path/to/favre-consensus/besu/overlay/. .
git apply /path/to/favre-consensus/besu/integration.patch
./gradlew -I /path/to/favre-consensus/besu/pin.gradle distDocker -x test
```

The option `-x test` leaves out the unit tests of Besu; they are not adapted to the changed classes. The result is a Docker image with the name `favre:<version>`. Without Docker, use `installDist` in place of `distDocker`; the program is then in `build/install/besu/bin`.

For the other protocols, take a second clone at the same commit and apply only one patch, for example:

```bash
git apply /path/to/favre-consensus/besu/comparison/pos.patch
```

## Run a network

The steps show three nodes. The other nodes are started in the same way. Replace `/your/path` by a folder on your computer.

1. Start Docker and create a network for the containers:

   ```bash
   sudo service docker start
   docker network create besu-network
   ```

2. Generate the keys and the genesis file. Copy `config/favreConfigFile.json` to `/your/path` first.

   ```bash
   docker run --rm -v /your/path:/mnt/private-network favre:<version> operator generate-blockchain-config \
     --config-file=/mnt/private-network/favreConfigFile.json \
     --to=/mnt/private-network/networkFiles --private-key-file-name=key
   ```

   The stakes of the list `initialstake` are written into the storage of the stake contract, in the order of the generated validators.

3. Every node needs its own folder. Copy the four files of one key folder (`key`, `key.pub`, `BlsKey`, `BlsKey.pub`) into it, and copy the genesis file next to the folders:

   ```text
   /your/path/favre/genesis.json
   /your/path/favre/Node-1/data/key, key.pub, BlsKey, BlsKey.pub
   /your/path/favre/Node-2/data/...
   ```

4. Start node 1:

   ```bash
   docker run --network besu-network --rm --name node1 -p 8545:8545 -p 30303:30303 \
     -v /your/path:/mnt/private-network \
     favre:<version> \
     --data-path=/mnt/private-network/favre/Node-1/data \
     --genesis-file=/mnt/private-network/favre/genesis.json \
     --rpc-http-enabled --rpc-http-api=ETH,NET \
     --host-allowlist="*" --rpc-http-cors-origins="all" --profile=ENTERPRISE
   ```

5. Copy the enode address from the log. Replace `127.0.0.1` by the address of node 1 in the Docker network:

   ```bash
   docker network inspect besu-network
   export ENODE=enode://<public key of node 1>@<address of node 1>:30303
   ```

6. Start node 2 (and the others in the same way, with their own ports and folders):

   ```bash
   docker run --network besu-network --rm --name node2 -p 8546:8545 -p 30304:30304 \
     -v /your/path:/mnt/private-network \
     favre:<version> \
     --data-path=/mnt/private-network/favre/Node-2/data \
     --genesis-file=/mnt/private-network/favre/genesis.json \
     --bootnodes=$ENODE --p2p-port=30304 \
     --rpc-http-enabled --rpc-http-port=8545 --rpc-http-api=ETH,NET \
     --host-allowlist="*" --rpc-http-cors-origins="all" --profile=ENTERPRISE
   ```

7. Check the network:

   ```bash
   curl -X POST --data '{"jsonrpc":"2.0","method":"net_peerCount","params":[],"id":1}' \
     -H "Content-Type: application/json" http://localhost:8545
   curl -X POST --data '{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}' \
     -H "Content-Type: application/json" http://localhost:8545
   ```

   FAVRE has no RPC methods of its own. IBFT 2.0 and QBFT are started in the same way, with `--rpc-http-api=ETH,NET,IBFT` or `QBFT`. There, `ibft_getValidatorsByBlockNumber` and `qbft_getValidatorsByBlockNumber` show the validators.

Never push the generated keys. The file `.gitignore` of this repository leaves them out.

## Small network without Docker

Four validators run on one computer. Set `count` to 4 in `favreConfigFile.json` and keep four values in `initialstake`. The program is `build/install/besu/bin/besu`, here written as `besu`.

```bash
export BESU_OPTS="-Xmx300m"
besu operator generate-blockchain-config --config-file=favreConfigFile.json --to=networkFiles --private-key-file-name=key
```

Make the folders as in step 3. Then start every node in its own folder, with its own ports. Node 1 needs no `--bootnodes`.

```bash
cd favre/Node-2
export ENODE=enode://<content of key.pub of node 1, without 0x>@127.0.0.1:30303
besu --data-path=data --genesis-file=../genesis.json --bootnodes=$ENODE \
  --p2p-host=127.0.0.1 --p2p-port=30304 --nat-method=NONE \
  --rpc-http-enabled --rpc-http-port=8546 --rpc-http-api=ETH,NET \
  --host-allowlist="*" --profile=ENTERPRISE
```

After two minutes the chain has about ten blocks, and every node has a file `logs/besu-metrics.log`.

## Settings

Section `favre` of the configuration file:

| Key | Meaning |
|---|---|
| `blockperiodseconds` | block period. A new block may start after one fifth of it |
| `epochlength` | blocks of one epoch |
| `seed` | first seed of the lottery |
| `contractaddress` | address of the stake contract |
| `initialstake` | stakes of the validators at the start |

The limit of the lottery is `LAMBDA = 3.0` in `FavreProposerSelector.java`.

## Measuring code

Every node writes one line after each block with the logger `BesuMetrics`, to `logs/besu-metrics.log` (`/opt/besu/logs` in the container):

| Value | Meaning |
|---|---|
| `userCpuTime`, `systemCpuTime` | CPU time of the process since the start, in seconds |
| `peakMemoryUsageKB` | largest memory of the Java machine (heap and non-heap) up to now |
| `throughput` | confirmed transactions per second since the first block |
| `avgLatency` | mean time from the arrival of a transaction at this node until this node commits its block, in seconds |

The result files in `../results/client` hold the mean of these lines for every node. The same measuring code is used for all four protocols.

Load of the second series (13 minutes per run): load A sends a transaction at the earliest 6 seconds after the last one, and only when this one is confirmed; load B sends one transaction every 6 seconds. The program that sends the transactions is not part of this repository; every Ethereum wallet or script can be used.

## Differences to the specification

The module uses two votes with 6 of 10 validators each, a linear score in the lottery and real signatures (BLS for the votes, a verifiable random function for the tickets). The paper lists all differences between specification and prototype.
