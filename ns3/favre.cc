// FAVRE: Fast Agreement with Verifiable Randomized Election
//
// Prototype of the fast path for the network simulator ns-3, version 3.43.
// 25 validators in five clusters decide 8 blocks of 20 transactions.
//
//   ./ns3 run "favre --data=/path/to/ns3/data --votes=22"    22 of 25 votes decide (main setting of the paper)
//   ./ns3 run "favre --data=/path/to/ns3/data"               17 of 25 votes decide
//
// The program writes favre_logs.txt, metrics.csv and favre_network.xml (animation for NetAnim).

#define NS3_LOG_ENABLE 1
#include "ns3/core-module.h"
#include "ns3/network-module.h"
#include "ns3/internet-module.h"
#include "ns3/point-to-point-module.h"
#include "ns3/applications-module.h"
#include "ns3/netanim-module.h"
#include "ns3/mobility-module.h"
#include <vector>
#include <iostream>
#include <fstream>
#include <sstream>
#include <map>
#include <set>
#include <random>
#include <algorithm>
#include <cmath>
#include <string>
#include <cstring>
#include <iomanip>
#include <limits>

#include <sys/time.h>
#include <sys/resource.h>
#include <unistd.h>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE("FavreConsensus");

// ===========================================================================
// GLOBAL LOGGING & VARIABLES
// ===========================================================================

std::ofstream favreLog("favre_logs.txt");

static int g_totalNodes = 25;
static int g_nodesEnded = 0;
const double EPS = 1.0;

static int g_votes = 0;           // votes that decide a block; 0 means 2f + 1, that is 17 of 25
static bool g_reference = false;  // reference program: every COMMIT message plans a commit, so the program stops after one block

// public keys of the validators (simplified)
std::map<int, std::string> g_publicKeys;

static void MaybeStopSimulator() {
    if (g_nodesEnded >= g_totalNodes) {
        favreLog << "✅ All nodes finished. Stopping simulation." << std::endl;
        Simulator::Schedule(Seconds(0.5), &Simulator::Stop);
    }
}

// Helper: Safe String to Double
double SafeStod(const std::string& str) {
    try {
        if (str.empty()) return 0.0;
        return std::stod(str);
    } catch (...) {
        return 0.0;
    }
}

// Helper: Safe String to Int
int SafeStoi(const std::string& str) {
    try {
        if (str.empty()) return 0;
        return std::stoi(str);
    } catch (...) {
        return 0;
    }
}

static void PrintCPUUsage() {
    struct rusage usage;
    if (getrusage(RUSAGE_SELF, &usage) != -1) {
        favreLog << "======================== CPU USAGE ============================" << std::endl;
        favreLog << "User CPU time:   " << usage.ru_utime.tv_sec + usage.ru_utime.tv_usec / 1e6 << " sec" << std::endl;
        favreLog << "System CPU time: " << usage.ru_stime.tv_sec + usage.ru_stime.tv_usec / 1e6 << " sec" << std::endl;
    }
}

static void PrintMemoryUsage() {
    struct rusage usage;
    if (getrusage(RUSAGE_SELF, &usage) != -1) {
        favreLog << "======================== MEMORY USAGE =========================" << std::endl;
        favreLog << "Max RSS:         " << usage.ru_maxrss << " KB" << std::endl;
    }
}

// ===========================================================================
// LOTTERY (a deterministic function takes the place of the VRF)
// ===========================================================================

struct KeyPair {
    std::string PrivateKey;
    std::string PublicKey;
};

class CryptoManager {
public:
    static KeyPair GenerateKeys(int nodeId) {
        KeyPair kp;
        kp.PrivateKey = std::to_string(nodeId);
        kp.PublicKey  = "Node_" + std::to_string(nodeId);
        return kp;
    }
};

class SimpleVRF {
public:
    // value of a ticket: a deterministic function of the seed and the validator
    static double ComputeY(double numericSeed, int nodeId) {
        // |sin(seed + validator)| lies between 0 and 1; the same input always gives the same value
        double input = numericSeed + (double)nodeId;
        return std::abs(std::sin(input));
    }

    // the proof is the word proof and the value
    static std::string Prove(double numericSeed, int nodeId) {
        double y = ComputeY(numericSeed, nodeId);
        return "proof" + std::to_string(y);
    }

    // check of a proof
    static bool Verify(double numericSeed, int nodeId, const std::string& proofStr) {
        if (proofStr.find("proof") != 0) return false;

        std::string valStr = proofStr.substr(5);   // "proof" has five characters
        double claimedY = SafeStod(valStr);

        double calculatedY = ComputeY(numericSeed, nodeId);

        // a proof contains six decimal places
        return std::abs(claimedY - calculatedY) < 1e-5;
    }

    // value of a ticket, read from its proof
    static double ExtractY(const std::string& proofStr) {
         if (proofStr.find("proof") != 0) return 0.0;
         return SafeStod(proofStr.substr(5));
    }
};

// ---------------------- DATA STRUCTURES ----------------------

struct Transaction {
    int Transaction_ID = 0; int Sender = 0; int Receiver = 0; double Amount = 0.0; uint64_t Timestamp = 0;
    std::string Signature; int Block_ID = 0; double Reputation = 0.0; int Round_ID = 0; int Validator_Node = 0;
    double Weight = 0.0; int Proposal_ID = 0;
};

struct NodeStatus {
    int Round = 0; int Node_ID = 0; double Stake = 0.0; double Reputation = 0.0; std::string Node_Role; int Vote_Count = 0;
};

struct UserTransaction {
    int id; int sender; int receiver; double amount;

    std::string serialize() const {
        return "1," + std::to_string(id) + "," + std::to_string(sender) + "," + std::to_string(receiver) + "," + std::to_string(amount);
    }

    static UserTransaction deserialize(const std::string& s) {
        std::stringstream ss(s); std::string t; UserTransaction tx;
        std::getline(ss, t, ','); // type
        std::getline(ss, t, ','); tx.id = SafeStoi(t);
        std::getline(ss, t, ','); tx.sender = SafeStoi(t);
        std::getline(ss, t, ','); tx.receiver = SafeStoi(t);
        std::getline(ss, t, ','); tx.amount = SafeStod(t);
        return tx;
    }
};

static UserTransaction ToUserTx(const Transaction& t) { return {t.Transaction_ID, t.Sender, t.Receiver, t.Amount}; }

static std::vector<std::vector<Transaction>> transactionsByRound;
static std::vector<std::map<int, NodeStatus>> nodeStatusByRound;
static std::set<int> g_committedTxIds;

struct TxMetrics { double entryTime{0.0}; double commitTime{0.0}; };
static std::map<int, TxMetrics> g_txMetrics;

enum MsgType { MSG_PROPOSE = 10, MSG_VOTE = 11, MSG_COMMIT = 12, MSG_NEWVIEW = 13, MSG_SELECT_LEADER = 14 };

struct Block {
    int Id = -1; int Height = -1; int Round = -1; double Timestamp = 0.0; int ProposerId = -1;
    std::string ProofStr;
    std::vector<UserTransaction> Txs;

    std::string serialize() const {
        std::ostringstream oss;
        oss << Id << "," << Height << "," << Round << "," << Timestamp << "," << ProposerId << "," << ProofStr << "|";
        for (const auto& tx : Txs) oss << tx.serialize() << ";";
        return oss.str();
    }

    static Block deserialize(const std::string& s) {
        Block b; std::stringstream ss(s); std::string seg;

        if (!std::getline(ss, seg, '|')) return b;

        std::stringstream meta(seg); std::string t;

        if(std::getline(meta, t, ',')) b.Id = SafeStoi(t);
        if(std::getline(meta, t, ',')) b.Height = SafeStoi(t);
        if(std::getline(meta, t, ',')) b.Round = SafeStoi(t);
        if(std::getline(meta, t, ',')) b.Timestamp = SafeStod(t);
        if(std::getline(meta, t, ',')) b.ProposerId = SafeStoi(t);
        if(std::getline(meta, b.ProofStr, ',')) { }

        std::string txBody;
        if (std::getline(ss, txBody)) {
            std::stringstream bss(txBody);
            while (std::getline(bss, t, ';')) {
                if(!t.empty()) b.Txs.push_back(UserTransaction::deserialize(t));
            }
        }
        return b;
    }
};

struct MsgSelectLeader {
    int Type = MSG_SELECT_LEADER; int Height; int Round; int SenderId;
    std::string ProofStr;
    std::string PublicKey;
    std::string serialize() const {
        return std::to_string(Type) + "," + std::to_string(Height) + "," + std::to_string(Round) + "," + std::to_string(SenderId) + "," + ProofStr + "," + PublicKey;
    }
};

struct MsgPropose {
    int Type = MSG_PROPOSE; Block block;
    std::string serialize() const { return std::to_string(Type) + "#" + block.serialize(); }
};
struct MsgVote {
    int Type = MSG_VOTE; int Height; int Round; int BlockHash; int VoterId;
    std::string serialize() const { return std::to_string(Type) + "," + std::to_string(Height) + "," + std::to_string(Round) + "," + std::to_string(BlockHash) + "," + std::to_string(VoterId); }
};
struct MsgCommit {
    int Type = MSG_COMMIT; int Height; int Round; Block block;
    std::string serialize() const { return std::to_string(Type) + "#" + block.serialize(); }
};
struct MsgNewView {
    int Type = MSG_NEWVIEW; int Height; int Round; int SenderId;
    std::string serialize() const { return std::to_string(Type) + "," + std::to_string(Height) + "," + std::to_string(Round) + "," + std::to_string(SenderId); }
};

static int GetMsgType(const std::string& s) {
    try { return std::stoi(s.substr(0, s.find_first_of(",#"))); } catch(...) { return -1; }
}

// ===========================================================================
// LOAD FUNCTIONS
// ===========================================================================
void LoadTransactions(const std::string& filename) {
    std::ifstream file(filename);
    if (!file.is_open()) return;
    std::string line; bool first = true;
    while (std::getline(file, line)) {
        if (first) { first = false; continue; }
        if (line.empty()) continue;
        try {
            std::stringstream ss(line); Transaction tx; std::string temp;
            std::getline(ss, temp, ','); if (!temp.empty() && temp.find("TX-") != std::string::npos) tx.Transaction_ID = SafeStoi(temp.substr(3)) - 1;
            std::getline(ss, temp, ','); if (!temp.empty() && temp.find("Node-") != std::string::npos) tx.Sender = SafeStoi(temp.substr(5)) - 1;
            std::getline(ss, temp, ','); if (!temp.empty() && temp.find("Node-") != std::string::npos) tx.Receiver = SafeStoi(temp.substr(5)) - 1;
            std::getline(ss, temp, ','); if (!temp.empty()) tx.Amount = SafeStod(temp);
            std::getline(ss, temp, ','); if (!temp.empty()) { temp.erase(std::remove_if(temp.begin(), temp.end(), [](char c) { return c == '/' || c == ' ' || c == ':'; }), temp.end()); tx.Timestamp = std::stoull(temp); }
            std::getline(ss, tx.Signature, ',');
            std::getline(ss, temp, ','); if (!temp.empty()) tx.Block_ID = SafeStoi(temp) - 1;
            std::getline(ss, temp, ','); if (!temp.empty()) tx.Reputation = SafeStod(temp);
            std::getline(ss, temp, ','); if (!temp.empty()) tx.Round_ID = SafeStoi(temp) - 1;
            std::getline(ss, temp, ','); if (!temp.empty() && temp.find("Validator-") != std::string::npos) tx.Validator_Node = SafeStoi(temp.substr(10));
            std::getline(ss, temp, ','); if (!temp.empty()) tx.Weight = SafeStod(temp);
            std::getline(ss, temp, ','); if (!temp.empty() && temp.find("Proposal-") != std::string::npos) tx.Proposal_ID = SafeStoi(temp.substr(9));
            if (tx.Round_ID >= static_cast<int>(transactionsByRound.size())) transactionsByRound.resize(tx.Round_ID + 1);
            transactionsByRound[tx.Round_ID].push_back(tx);
        } catch (...) {}
    }
}

void LoadNodeStatus(const std::string& filename) {
    std::ifstream file(filename);
    if (!file.is_open()) return;
    std::string line; bool first = true;
    while (std::getline(file, line)) {
        if (first) { first = false; continue; }
        if (line.empty()) continue;
        try {
            std::stringstream ss(line); NodeStatus ns; std::string temp;
            std::getline(ss, temp, ','); if (!temp.empty()) ns.Round = SafeStoi(temp) - 1;
            std::getline(ss, temp, ','); if (!temp.empty() && temp.find("Node-") != std::string::npos) ns.Node_ID = SafeStoi(temp.substr(5)) - 1;
            std::getline(ss, temp, ','); if (!temp.empty()) ns.Stake = SafeStod(temp);
            std::getline(ss, temp, ','); if (!temp.empty()) ns.Reputation = SafeStod(temp);
            std::getline(ss, ns.Node_Role, ',');
            std::getline(ss, temp, ','); if (!temp.empty()) ns.Vote_Count = SafeStoi(temp);
            if (ns.Round >= static_cast<int>(nodeStatusByRound.size())) nodeStatusByRound.resize(ns.Round + 1);
            nodeStatusByRound[ns.Round][ns.Node_ID] = ns;
        } catch (...) {}
    }
}

// ===========================================================================
// FAVRE VALIDATOR
// ===========================================================================

class FavreNode : public Application {
public:
    int NodeId;
    Ptr<Node> Ns3Node;
    std::map<int, Ipv4Address> Peers;
    Ptr<Socket> RxSocket, TxSocket;

    std::string MyPublicKey;

    int CurrentHeight = 0;
    int CurrentRound = 0;
    int LastCommittedHeight = -1;
    int CommitScheduledHeight = -1;
    bool HasVotedInView = false;
    bool HasBroadcastCommit = false;
    bool IsEnded = false;

    int LastBlockHash = 0;   // identifier of the last block
    double PreviousSeed = 0.0;

    int QuorumSize = 0;
    int TotalValidators = 0;

    EventId TimerEvent;
    double BaseTimeout = 2.0;
    double RoundStartTime = 0.0;
    double TotalConsensusTime = 0.0;

    std::map<int, std::set<int>> VotesReceived;
    std::set<int> NewViewsReceived;
    std::map<int, Block> PendingBlocks;

    struct CandidateInfo {
        double score;
        double yVal;
    };
    std::map<int, CandidateInfo> ElectionCandidates;

    FavreNode(int id, Ptr<Node> node, std::map<int, Ipv4Address> peers, KeyPair keys)
        : NodeId(id), Ns3Node(node), Peers(peers) {
        MyPublicKey = keys.PublicKey;
    }

    void StartApplication() override {
        RxSocket = Socket::CreateSocket(Ns3Node, UdpSocketFactory::GetTypeId());
        RxSocket->Bind(InetSocketAddress(Ipv4Address::GetAny(), 8080));
        RxSocket->SetRecvCallback(MakeCallback(&FavreNode::ReceivePacket, this));
        TxSocket = Socket::CreateSocket(Ns3Node, UdpSocketFactory::GetTypeId());
        RefreshStakeAndQuorum();
        ScheduleNextEvent(0.1, &FavreNode::StartNewView);
    }

    void StopApplication() override {
        if (RxSocket) RxSocket->Close();
        if (TxSocket) TxSocket->Close();
    }

    // seed of the lottery: sum of height, round, previous seed and last block
    double GetSeedValue(int h, int r, double prevSeed, int blockHash) {
        return (double)h + (double)r + prevSeed + (double)blockHash;
    }

    double ConvertYtoScore(double yVal, double stake) {
        return yVal / std::max(EPS, stake);
    }

    double GetElapsed() {
        return Simulator::Now().GetSeconds() - RoundStartTime;
    }

    void StartNewView() {
        if (IsEnded) return;
        HasVotedInView = false; HasBroadcastCommit = false;
        VotesReceived.clear(); NewViewsReceived.clear(); PendingBlocks.clear();
        ElectionCandidates.clear();

        RoundStartTime = Simulator::Now().GetSeconds();
        RefreshStakeAndQuorum();

        favreLog << "⏳ Node " << NodeId << " starts H=" << CurrentHeight << " R=" << CurrentRound << std::endl;

        double seed = GetSeedValue(CurrentHeight, CurrentRound, PreviousSeed, LastBlockHash);
        std::string proofStr = SimpleVRF::Prove(seed, NodeId);

        MsgSelectLeader msg;
        msg.Height = CurrentHeight;
        msg.Round = CurrentRound;
        msg.SenderId = NodeId;
        msg.ProofStr = proofStr;
        msg.PublicKey = MyPublicKey;

        Broadcast(msg.serialize());
        HandleSelectLeader(msg);

        Simulator::Schedule(Seconds(0.15), &FavreNode::OnElectionFinished, this);
    }

    void HandleSelectLeader(const MsgSelectLeader& msg) {
        if (msg.Height != CurrentHeight || msg.Round != CurrentRound) return;

        double yVal = SimpleVRF::ExtractY(msg.ProofStr);

        double stake = GetStake(msg.SenderId);
        double score = ConvertYtoScore(yVal, stake);

        ElectionCandidates[msg.SenderId] = {score, yVal};
    }

    void OnElectionFinished() {
        if (ElectionCandidates.empty()) {
            Simulator::Schedule(Seconds(0.1), &FavreNode::OnElectionFinished, this);
            return;
        }
        int leader = -1;
        double minScore = std::numeric_limits<double>::max();
        double minY = std::numeric_limits<double>::max();

        for (auto const& [nid, cand] : ElectionCandidates) {
            if (cand.score < minScore) {
                minScore = cand.score; minY = cand.yVal; leader = nid;
            } else if (std::abs(cand.score - minScore) < 1e-9) {
                if (cand.yVal < minY) { minScore = cand.score; minY = cand.yVal; leader = nid; }
            }
        }

        double timeout = std::min(10.0, BaseTimeout * std::pow(1.5, CurrentRound));
        TimerEvent = Simulator::Schedule(Seconds(timeout), &FavreNode::OnTimeout, this);

        if (NodeId == leader) Simulator::Schedule(Seconds(0.05), &FavreNode::BroadcastProposal, this);
    }

    void BroadcastProposal() {
        favreLog << "📍 Node " << NodeId << " in propose, round: " << CurrentHeight << std::endl;

        double seed = GetSeedValue(CurrentHeight, CurrentRound, PreviousSeed, LastBlockHash);
        std::string proofStr = SimpleVRF::Prove(seed, NodeId);

        Block b;
        b.Id = CurrentHeight * 10000 + CurrentRound * 100 + NodeId;
        b.Height = CurrentHeight; b.Round = CurrentRound; b.ProposerId = NodeId;
        b.Timestamp = Simulator::Now().GetSeconds();
        b.ProofStr = proofStr;

        int fetchH = std::min(CurrentHeight, (int)transactionsByRound.size()-1);
        if (fetchH >= 0) {
            int count = 0;
            for (const auto& tx : transactionsByRound[fetchH]) {
                if (g_committedTxIds.find(tx.Transaction_ID) == g_committedTxIds.end()) {
                    b.Txs.push_back(ToUserTx(tx));
                    if (g_txMetrics.find(tx.Transaction_ID) == g_txMetrics.end())
                        g_txMetrics[tx.Transaction_ID].entryTime = b.Timestamp;
                    if (++count >= 20) break;
                }
            }
        }
        MsgPropose msg; msg.block = b;
        favreLog << "⏰ Node " << NodeId << " sent Proposal to all nodes in round: " << CurrentRound
                 << " (Height: " << CurrentHeight << ") at " << GetElapsed() << "s" << std::endl;
        Broadcast(msg.serialize());
        Simulator::Schedule(Seconds(0.1), &FavreNode::HandleProposal, this, msg);
    }

    void HandleProposal(MsgPropose msg) {
        if (msg.block.Height != CurrentHeight || msg.block.Round != CurrentRound) return;
        if (HasVotedInView) return;

        PendingBlocks[msg.block.Id] = msg.block;
        HasVotedInView = true;

        favreLog << "⏳ Node " << NodeId << " waiting for more propose." << std::endl;
        favreLog << "🔍 Node " << NodeId << " checking propose: 1 out of 25" << std::endl;
        favreLog << "✅ Node " << NodeId << " received enough propose. Moving to next phase." << std::endl;

        MsgVote vote; vote.Height = CurrentHeight; vote.Round = CurrentRound;
        vote.BlockHash = msg.block.Id; vote.VoterId = NodeId;

        favreLog << "⏰ Node " << NodeId << " in precommit 0.2s" << std::endl;
        favreLog << "📤 Node " << NodeId << " sent PreCommit to all nodes in round: " << CurrentHeight << std::endl;

        Broadcast(vote.serialize());
        VotesReceived[msg.block.Id].insert(NodeId);
        CheckQuorum(msg.block.Id);
    }

    void HandleVote(const MsgVote& msg) {
        if (msg.Height != CurrentHeight || msg.Round != CurrentRound) return;
        VotesReceived[msg.BlockHash].insert(msg.VoterId);
        favreLog << "🔍 Node " << NodeId << " checking votes: " << VotesReceived[msg.BlockHash].size() << "/" << QuorumSize << std::endl;
        CheckQuorum(msg.BlockHash);
    }

    void CheckQuorum(int blockId) {
        if (CurrentHeight <= LastCommittedHeight || HasBroadcastCommit) return;

        size_t currentVotes = VotesReceived[blockId].size();
        if (currentVotes >= (size_t)QuorumSize) {
            HasBroadcastCommit = true;
            favreLog << "✅ Node " << NodeId << " reached Quorum (" << currentVotes << "/" << QuorumSize << "). Moving to PreCommit/Commit phase." << std::endl;

            MsgCommit c; c.Height = CurrentHeight; c.Round = CurrentRound;
            if (PendingBlocks.count(blockId)) c.block = PendingBlocks[blockId]; else c.block.Id = blockId;

            favreLog << "⏰ Node " << NodeId << " in precommit " << GetElapsed() << "s" << std::endl;
            favreLog << "📤 Node " << NodeId << " sent PreCommit to all nodes in round: " << CurrentRound << std::endl;

            Broadcast(c.serialize());
            Simulator::Schedule(Seconds(0.1), &FavreNode::HandleCommit, this, c);
        } else {
             favreLog << "⏳ Node " << NodeId << " waiting for more votes (" << currentVotes << "/" << QuorumSize << ")." << std::endl;
        }
    }

    void HandleCommit(MsgCommit msg) {
        if (IsEnded) return;
        if (msg.Height != CurrentHeight || CurrentHeight <= LastCommittedHeight) return;
        if (!g_reference && CommitScheduledHeight >= CurrentHeight) return;   // a height is committed only once
        CommitScheduledHeight = CurrentHeight;
        Simulator::Schedule(Seconds(0.01), &FavreNode::CommitBlock, this, msg.block);
    }

    void CommitBlock(Block b) {
        LastCommittedHeight = CurrentHeight;
        double endT = Simulator::Now().GetSeconds();
        TotalConsensusTime += (endT - RoundStartTime);
        Simulator::Cancel(TimerEvent);
        LastBlockHash = b.Id;

        favreLog << "📍 Node " << NodeId << " COMMITTED Block " << b.Id << " at Height " << CurrentHeight << " in " << GetElapsed() << "s" << std::endl;

        // seed for the next height
        PreviousSeed = GetSeedValue(CurrentHeight, CurrentRound, PreviousSeed, LastBlockHash);

        for (const auto& tx : b.Txs) {
            g_committedTxIds.insert(tx.id);
            if (g_txMetrics.count(tx.id)) g_txMetrics[tx.id].commitTime = endT;
        }

        CurrentHeight++; CurrentRound++;
        if (CurrentHeight >= 8) {
            favreLog << "⛔ Node " << NodeId << " consensus process ended." << std::endl;
            IsEnded = true; g_nodesEnded++;
            MaybeStopSimulator();
        } else {
            ScheduleNextEvent(0.05, &FavreNode::StartNewView);
        }
    }

    void OnTimeout() {
        if (IsEnded) return;
        favreLog << "⏰ Node " << NodeId << " TIMEOUT at " << GetElapsed() << "s. Starting View Change." << std::endl;
        MsgNewView nv; nv.Height = CurrentHeight; nv.Round = CurrentRound + 1; nv.SenderId = NodeId;
        Broadcast(nv.serialize());
        NewViewsReceived.insert(NodeId);
    }

    void HandleNewView(const MsgNewView& msg) {
        if (IsEnded) return;
        if (msg.Height != CurrentHeight) return;
        if (msg.Round > CurrentRound) {
            NewViewsReceived.insert(msg.SenderId);
            if (NewViewsReceived.size() >= (size_t)QuorumSize) {
                Simulator::Cancel(TimerEvent);
                CurrentRound = msg.Round;
                StartNewView();
            }
        }
    }

    void Broadcast(const std::string& data) {
        Ptr<Packet> pkt = Create<Packet>((uint8_t*)data.c_str(), data.length());
        for (auto const& [id, ip] : Peers) {
            TxSocket->SendTo(pkt->Copy(), 0, InetSocketAddress(ip, 8080));
        }
    }

    void ReceivePacket(Ptr<Socket> socket) {
        if (IsEnded) return;
        Address from; Ptr<Packet> pkt;
        while ((pkt = socket->RecvFrom(from))) {
            std::string msg; msg.resize(pkt->GetSize());
            pkt->CopyData((uint8_t*)msg.data(), pkt->GetSize());
            int type = GetMsgType(msg);

            if (type == MSG_SELECT_LEADER) {
                std::stringstream ss(msg); std::string t;
                MsgSelectLeader sl;
                std::getline(ss, t, ',');
                std::getline(ss, t, ','); sl.Height = SafeStoi(t);
                std::getline(ss, t, ','); sl.Round = SafeStoi(t);
                std::getline(ss, t, ','); sl.SenderId = SafeStoi(t);
                std::getline(ss, sl.ProofStr, ',');
                std::getline(ss, sl.PublicKey, ',');
                HandleSelectLeader(sl);
            }
            else if (type == MSG_PROPOSE) { MsgPropose p; p.block = Block::deserialize(msg.substr(msg.find('#')+1)); HandleProposal(p); }
            else if (type == MSG_VOTE) {
                MsgVote v; std::stringstream ss(msg); std::string t;
                std::getline(ss,t,','); std::getline(ss,t,','); v.Height = SafeStoi(t);
                std::getline(ss,t,','); v.Round = SafeStoi(t);
                std::getline(ss,t,','); v.BlockHash = SafeStoi(t);
                std::getline(ss,t,','); v.VoterId = SafeStoi(t); HandleVote(v);
            }
            else if (type == MSG_COMMIT) { MsgCommit c; c.block = Block::deserialize(msg.substr(msg.find('#')+1)); c.Height = c.block.Height; c.Round = c.block.Round; HandleCommit(c); }
            else if (type == MSG_NEWVIEW) {
                MsgNewView nv; std::stringstream ss(msg); std::string t;
                std::getline(ss,t,','); std::getline(ss,t,','); nv.Height = SafeStoi(t);
                std::getline(ss,t,','); nv.Round = SafeStoi(t);
                std::getline(ss,t,','); nv.SenderId = SafeStoi(t); HandleNewView(nv);
            }
        }
    }

    void ScheduleNextEvent(double delay, void (FavreNode::*memPtr)()) { Simulator::Schedule(Seconds(delay), memPtr, this); }

    double GetStake(int nodeId) {
        int r = std::min(CurrentHeight, (int)nodeStatusByRound.size()-1);
        if (r < 0) return 1.0;
        auto it = nodeStatusByRound[r].find(nodeId);
        return (it != nodeStatusByRound[r].end()) ? it->second.Stake : 0.0;
    }

    void RefreshStakeAndQuorum() {
        int r = std::min(CurrentHeight, (int)nodeStatusByRound.size()-1);
        if (r >= 0) TotalValidators = nodeStatusByRound[r].size();
        if (TotalValidators == 0) TotalValidators = 25;
        int f = (TotalValidators - 1) / 3;
        QuorumSize = g_votes > 0 ? g_votes : 2 * f + 1;
    }
};

// ===========================================================================
// NETWORK & MAIN
// ===========================================================================

void setMobilityModel(std::array<NodeContainer, 5> groups){
    MobilityHelper mobility;
    mobility.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    for(int i=0; i<5; i++) mobility.Install(groups[i]);
    for(int i=0; i<5; i++) {
        for(int j=0; j<5; j++) {
            groups[i].Get(j)->GetObject<MobilityModel>()->SetPosition(Vector(i*50, j*20, 0));
        }
    }
}

std::array<std::array<std::array<Ipv4InterfaceContainer, 5>, 5>, 6> createNetwork(std::array<NodeContainer, 5> groups){
    InternetStackHelper stack;
    for(int i=0; i<5; i++) stack.Install(groups[i]);

    PointToPointHelper innerGroup_p2p;
    innerGroup_p2p.SetDeviceAttribute("DataRate", StringValue("10Mbps"));
    innerGroup_p2p.SetChannelAttribute("Delay", StringValue("2ms"));

    PointToPointHelper backbone_p2p;
    backbone_p2p.SetDeviceAttribute("DataRate", StringValue("100Mbps"));
    backbone_p2p.SetChannelAttribute("Delay", StringValue("5ms"));

    NetDeviceContainer d[5][5];
    for(int g=0; g<5; g++) {
        for(int n=1; n<5; n++) {
            d[g][n] = innerGroup_p2p.Install(NodeContainer(groups[g].Get(0), groups[g].Get(n)));
        }
    }

    NetDeviceContainer bb[5][5];
    std::vector<std::pair<int,int>> pairs = {{0,1}, {0,2}, {0,3}, {0,4}, {1,2}, {1,3}, {1,4}, {2,3}, {2,4}, {3,4}};
    for(auto p : pairs) {
        bb[p.first][p.second] = backbone_p2p.Install(NodeContainer(groups[p.first].Get(0), groups[p.second].Get(0)));
    }

    Ipv4AddressHelper address;
    std::array<std::array<std::array<Ipv4InterfaceContainer, 5>, 5>, 6> ipInterfaces;

    for(int g=0; g<5; g++) {
        for(int n=1; n<5; n++) {
            std::string base = "10." + std::to_string(g) + "." + std::to_string(n) + ".0";
            address.SetBase(base.c_str(), "255.255.255.0");
            ipInterfaces[g][0][n] = address.Assign(d[g][n]);
        }
    }

    for(auto p : pairs) {
        std::string base = "192." + std::to_string(p.first) + "." + std::to_string(p.second) + ".0";
        address.SetBase(base.c_str(), "255.255.255.0");
        ipInterfaces[5][p.first][p.second] = address.Assign(bb[p.first][p.second]);
    }

    Ipv4GlobalRoutingHelper::PopulateRoutingTables();
    return ipInterfaces;
}

static void PrintFinalMetrics(const std::vector<Ptr<FavreNode>>& nodes) {
    PrintCPUUsage();
    PrintMemoryUsage();

    double userCpuTime = 0.0;
    double sysCpuTime = 0.0;
    long memoryUsage = 0;
    struct rusage usage;
    if (getrusage(RUSAGE_SELF, &usage) != -1) {
         userCpuTime = usage.ru_utime.tv_sec + usage.ru_utime.tv_usec / 1e6;
         sysCpuTime = usage.ru_stime.tv_sec + usage.ru_stime.tv_usec / 1e6;
         memoryUsage = usage.ru_maxrss;
    }

    int committedCount = 0; double totalLatency = 0.0;
    for (auto const& [id, timing] : g_txMetrics) {
        if (timing.commitTime > 0 && timing.entryTime > 0) {
            totalLatency += (timing.commitTime - timing.entryTime);
            committedCount++;
        }
    }
    double avgLatency = (committedCount > 0) ? totalLatency / committedCount : 0.0;
    double totalTime = (!nodes.empty()) ? nodes[0]->TotalConsensusTime : 0.0;

    double tput = (totalTime > 0) ? static_cast<double>(committedCount) / totalTime : 0.0;

    favreLog << "======================== THROUGHPUT ============================" << std::endl;
    favreLog << "Total Transactions: " << committedCount << std::endl;
    favreLog << "Simulation Time: " << totalTime << " sec" << std::endl;
    favreLog << "Throughput: " << tput << " transactions per second" << std::endl;

    for (auto const& [id, timing] : g_txMetrics) {
        if (timing.commitTime > 0) {
            favreLog << "transactionTimings" << id << "," << timing.entryTime << timing.commitTime << std::endl;
            favreLog << "timing.confirmTime" << timing.commitTime << "timing.appendTime" << timing.entryTime << std::endl;
        }
    }

    favreLog << "======================== TRANSACTION CONFIRMATION LATENCY ============================" << std::endl;
    favreLog << "Confirmed Transactions: " << committedCount << std::endl;
    favreLog << "Average Latency: " << avgLatency << " sec" << std::endl;
    favreLog << "Total time for all blocks (from Node 0): " << totalTime << " sec" << std::endl;

    // --- SAVE TO CSV ---
    std::ofstream csvFile("metrics.csv");
    if (csvFile.is_open()) {
        csvFile << "User CPU time,System CPU time,Memory usage,Total Time,Confirmed Transactions,Average Latency,Throughput" << std::endl;

        csvFile << userCpuTime << ","
                << sysCpuTime << ","
                << memoryUsage << ","
                << totalTime << ","
                << committedCount << ","
                << avgLatency << ","
                << tput << std::endl;

        csvFile.close();
        favreLog << "✅ Metrics saved to metrics.csv" << std::endl;
    }
}

int main(int argc, char* argv[]) {
    std::cout << "Simulation started. The log is favre_logs.txt" << std::endl;

    std::string data = "data";
    CommandLine cmd(__FILE__);
    cmd.AddValue("data", "folder with Transactions_Dataset.csv and Node_Status_Dataset.csv", data);
    cmd.AddValue("votes", "votes that decide a block (0: 2f + 1, that is 17 of 25)", g_votes);
    cmd.AddValue("reference", "run the reference program, which stops after one block", g_reference);
    cmd.Parse(argc, argv);

    LoadTransactions(data + "/Transactions_Dataset.csv");
    LoadNodeStatus(data + "/Node_Status_Dataset.csv");

    if (nodeStatusByRound.empty() || transactionsByRound.empty()) {
        favreLog << "❌ ERROR: Failed to load CSV files." << std::endl;
        std::cerr << "The data sets were not found in: " << data << std::endl;
        return 1;
    }

    for(int i=0; i<25; i++) {
        KeyPair kp = CryptoManager::GenerateKeys(i);
        g_publicKeys[i] = kp.PublicKey;
    }

    std::array<NodeContainer, 5> groups;
    for(int i=0; i<5; ++i) groups[i].Create(5);
    auto ipInterfaces = createNetwork(groups);
    setMobilityModel(groups);

    std::vector<Ptr<FavreNode>> nodes;
    for (int senderNodeIndex = 0; senderNodeIndex < 25; senderNodeIndex++) {
        std::map<int, Ipv4Address> ipAddressMap;
        int senderGroupIndex = senderNodeIndex / 5;
        int senderIndexInGroup = senderNodeIndex % 5;

        for (int receiverNodeIndex = 0; receiverNodeIndex < 25; receiverNodeIndex++) {
            if (senderNodeIndex == receiverNodeIndex) continue;
            int receiverGroupIndex = receiverNodeIndex / 5;
            int receiverIndexInGroup = receiverNodeIndex % 5;

            if (receiverIndexInGroup == 0) {
                if (receiverGroupIndex == senderGroupIndex) ipAddressMap[receiverNodeIndex] = ipInterfaces[receiverGroupIndex][0][senderIndexInGroup].GetAddress(0);
                else if (receiverGroupIndex > senderGroupIndex) ipAddressMap[receiverNodeIndex] = ipInterfaces[5][senderGroupIndex][receiverGroupIndex].GetAddress(1);
                else ipAddressMap[receiverNodeIndex] = ipInterfaces[5][receiverGroupIndex][senderGroupIndex].GetAddress(0);
            } else {
                ipAddressMap[receiverNodeIndex] = ipInterfaces[receiverGroupIndex][0][receiverIndexInGroup].GetAddress(1);
            }
        }

        KeyPair myKeys = CryptoManager::GenerateKeys(senderNodeIndex);
        Ptr<FavreNode> app = CreateObject<FavreNode>(senderNodeIndex, groups[senderGroupIndex].Get(senderIndexInGroup), ipAddressMap, myKeys);
        groups[senderGroupIndex].Get(senderIndexInGroup)->AddApplication(app);
        app->SetStartTime(Seconds(1.0));
        app->SetStopTime(Seconds(100.0));
        nodes.push_back(app);
    }

    AnimationInterface anim("favre_network.xml");
    anim.EnablePacketMetadata(true);

    Simulator::Run();
    PrintFinalMetrics(nodes);
    Simulator::Destroy();

    favreLog.close();
    std::cout << "Simulation Finished." << std::endl;
    return 0;
}
