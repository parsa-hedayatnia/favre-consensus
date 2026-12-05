/*
 * Copyright ConsenSys AG.
 *
 * Licensed under the Apache License, Version 2.0 (the "License"); you may not use this file except in compliance with
 * the License. You may obtain a copy of the License at
 *
 * http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software distributed under the License is distributed on
 * an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the License for the
 * specific language governing permissions and limitations under the License.
 *
 * SPDX-License-Identifier: Apache-2.0
 */
package org.hyperledger.besu.consensus.favre.statemachine;

//import com.google.common.annotations.VisibleForTesting;
import lombok.Getter;
import org.apache.tuweni.bytes.Bytes;
import org.apache.tuweni.bytes.Bytes32;
import org.hyperledger.besu.config.FavreConfigOptions;
import org.hyperledger.besu.consensus.common.bft.ConsensusRoundIdentifier;
import org.hyperledger.besu.consensus.favre.bls.Bls;
import org.hyperledger.besu.consensus.favre.messagedata.FavreMessage;
import org.hyperledger.besu.consensus.favre.metrics.FavreMetricCalculator;
import org.hyperledger.besu.ethereum.eth.manager.EthPeers;

import org.hyperledger.besu.consensus.common.bft.events.RoundExpiry;
import org.hyperledger.besu.consensus.common.bft.messagewrappers.BftMessage;
import org.hyperledger.besu.consensus.common.bft.payload.SignedData;
import org.hyperledger.besu.consensus.favre.FavreExtraData;
import org.hyperledger.besu.consensus.favre.FavreExtraDataCodec;
import org.hyperledger.besu.consensus.favre.core.*;
import org.hyperledger.besu.consensus.favre.messagewrappers.*;
import org.hyperledger.besu.consensus.favre.network.FavreMessageTransmitter;
import org.hyperledger.besu.consensus.favre.payload.*;

import java.math.BigDecimal;
import java.time.Clock;
import java.util.*;
import java.util.function.BiConsumer;
import java.util.function.Consumer;
import java.util.function.Function;

import com.google.common.collect.Maps;
import org.hyperledger.besu.consensus.favre.vrf.VRF;
import org.hyperledger.besu.crypto.SECPPublicKey;
import org.hyperledger.besu.datatypes.Address;
import org.hyperledger.besu.datatypes.Hash;
import org.hyperledger.besu.ethereum.chain.Blockchain;
import org.hyperledger.besu.ethereum.core.BlockHeader;
import org.hyperledger.besu.ethereum.core.Util;
import org.hyperledger.besu.ethereum.eth.sync.state.SyncState;
import org.hyperledger.besu.ethereum.eth.transactions.TransactionPool;
import org.hyperledger.besu.plugin.services.securitymodule.SecurityModuleException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Responsible for starting/clearing Consensus rounds at a given block height. One of these is
 * created when a new block is imported to the chain. It immediately then creates a Round-0 object,
 * and sends a Propose message. If the round times out prior to importing a block, this class is
 * responsible for creating a RoundChange message and transmitting it.
 */
public class FavreBlockHeightManager implements BaseFavreBlockHeightManager {

    private static final Logger LOG = LoggerFactory.getLogger(FavreBlockHeightManager.class);

    private final FavreRoundFactory roundFactory;
    private final TransactionPool transactionPool;
    private final FavreBlockHeader parentHeader;
    private final FavreRoundFactory.MessageFactory messageFactory;
    private final Map<Integer, RoundState> futureRoundStateBuffer = Maps.newHashMap();
    private final Clock clock;
    private final FavreFinalState finalState;
    private final FavreProposerSelector proposerSelector;
    private final FavreMessageTransmitter transmitter;
    private final FavreConfigOptions posConfig;
    private final Function<Map<String, Long>, RoundState> roundStateCreator;
    private final Blockchain blockchain;
    private Optional<FavreRound> currentRound = Optional.empty();
    private boolean isEarlyRoundChangeEnabled = false;

    private final FavreMetricCalculator favreMetricCalculator;

    private final EthPeers ethPeers;
    private final SyncState syncState;
    private final Bls.KeyPair blsKeyPair;
    @Getter
    private boolean isFirstRoundStarted = false;
    private VRF.Proof leaderProof;
    private FavreExtraData posExtraData;

    private byte[] voteMessage ;
    // Store only 1 round change per round per validator
//    @VisibleForTesting
//    final Map<Address, RoundChange> receivedMessages = Maps.newLinkedHashMap();

    private int retryCounter =10;
    /**
     * Instantiates a new Favre block height manager.
     *
     * @param parentHeader    the parent header
     * @param finalState      the final state
     * @param posRoundFactory the favre round factory
     * @param clock           the clock
     * @param messageFactory  the message factory
     * @param blsKeyPair
     */
    public FavreBlockHeightManager(
            TransactionPool transactionPool, final FavreBlockHeader parentHeader,
            final FavreFinalState finalState,
            final FavreRoundFactory posRoundFactory,
            final Clock clock,
            final FavreRoundFactory.MessageFactory messageFactory, FavreProposerSelector proposerSelector, FavreMessageTransmitter transmitter, FavreConfigOptions posConfig, Blockchain blockchain, EthPeers ethPeers, SyncState syncState,
            Bls.KeyPair blsKeyPair) {
        this.transactionPool = transactionPool;
        this.parentHeader = parentHeader;
        this.roundFactory = posRoundFactory;
        this.messageFactory = messageFactory;
        this.clock = clock;
        this.finalState = finalState;
        this.proposerSelector = proposerSelector;
        this.transmitter = transmitter;

        roundStateCreator = (infoMap) ->
                new RoundState(
                        new ConsensusRoundIdentifier(getChainHeight(), Math.toIntExact(infoMap.get("round"))),
                        finalState.getQuorum(),
                        infoMap.get("height"));
        this.posConfig = posConfig;
        this.blockchain = blockchain;
        this.favreMetricCalculator = finalState.getFavreMetricCalculator();
        this.ethPeers = ethPeers;
        this.syncState = syncState;
        this.blsKeyPair = blsKeyPair;

        final long nextBlockHeight = getChainHeight();

        posExtraData = readFavreData();
        proposerSelector.setPreviousSeed(posExtraData.getSeed());
        final ConsensusRoundIdentifier roundIdentifier;
        if(nextBlockHeight>1) {
            roundIdentifier = new ConsensusRoundIdentifier(nextBlockHeight, posExtraData.getRound() + 1);
        }else
            roundIdentifier = new ConsensusRoundIdentifier(nextBlockHeight, posExtraData.getRound());
        if(roundIdentifier.getRoundNumber()==0) {
            finalState.getBlockTimer().startTimer(roundIdentifier, parentHeader.getBesuHeader()::getTimestamp);
            setCurrentRound(roundIdentifier.getRoundNumber());
            getRoundState().setCurrentState(FavreMessage.SELECT_LEADER);
        }else
            startNewRound(roundIdentifier);

        this.transactionPool.subscribePendingTransactions(
                favreMetricCalculator::recordTransactionCreated
        );
    }


    @Override
    public void handleBlockTimerExpiry(final ConsensusRoundIdentifier roundIdentifier) {
//    if (currentRound.isPresent()) {
//      // It is possible for the block timer to take longer than it should due to the precision of
//      // the timer in Java and the OS. This means occasionally the proposal can arrive before the
//      // block timer expiry and hence the round has already been set. There is no negative impact
//      // on the protocol in this case.
//      return;
//    }
//
//    long headerTimeStampSeconds = Math.round(clock.millis() / 1000D);
//    Block lastBlock = blockchain.getChainHeadBlock();
//    currentRound.get().updateRound(lastBlock,headerTimeStampSeconds);
//
//    startNewRound(roundIdentifier.getRoundNumber());
//
//    logValidatorChanges(posRound);
        finalState.getBlockTimer().cancelTimer();

        final long now = clock.millis() / 1000;
        if(retryCounter<10){
            finalState.getBlockTimer().startTimer(roundIdentifier, () -> now);
            retryCounter++;
            return;
        }
//        var blockPeriodSeconds=posConfig.getBlockPeriodSeconds();
//        final long nextBlockPeriodExpiryTime = now + (blockPeriodSeconds );
        var round =roundIdentifier;
        LOG.debug("before round {} ,roundIdentifier{}", round,roundIdentifier);
//        LOG.debug("round ");
        LOG.debug("syncState.isInSync() {}", syncState.isInSync());
        LOG.debug("peerPublicKeyFetcher.getEthPeers().peerCount() {}",ethPeers.peerCount());
        if(currentRound.isEmpty() && !isFirstRoundStarted && roundIdentifier.getRoundNumber() ==0){
            setCurrentRound(0);
        }
        if (syncState.isInSync() && ethPeers.peerCount() > 0) {
            round = new ConsensusRoundIdentifier(roundIdentifier.getSequenceNumber(), roundIdentifier.getRoundNumber()+1);
            LOG.debug("after round {} ,roundIdentifier{}", round,roundIdentifier);

           if (roundIdentifier.getRoundNumber() ==0 && !isFirstRoundStarted){
               LOG.debug("first round");
               isFirstRoundStarted = true;

               startNewRound(roundIdentifier);
           }else {
               doRoundChange(round.getRoundNumber());
               finalState.getBlockTimer().startTimer(round, () -> now);
           }
        }
        else{
            finalState.getBlockTimer().startTimer(round, () -> now);

        }
//    if (roundIdentifier.equals(posRound.getRoundIdentifier())) {
//        refreshRound(roundIdentifier.getRoundNumber());
//
//    }else {
//      LOG.trace(
//              "Block timer expired for a round ({}) other than current ({})",
//              roundIdentifier,
//              posRound.getRoundIdentifier());
//    }
    }

    //    private void logValidatorChanges(final FavreRound posRound) {
//    if (posRound.getRoundIdentifier().getRoundNumber() == 0) {
//      final Collection<Address> previousValidators =
//              validatorProvider.getValidatorsForBlock(parentHeader);
//      final Collection<Address> validatorsForHeight =
//              validatorProvider.getValidatorsAfterBlock(parentHeader);
//      if (!(validatorsForHeight.containsAll(previousValidators))
//              || !(previousValidators.containsAll(validatorsForHeight))) {
//        LOG.info(
//                "FAVRE Validator list change. Previous chain height {}: {}. Current chain height {}: {}.",
//                parentHeader.getNumber(),
//                previousValidators,
//                parentHeader.getNumber() + 1,
//                validatorsForHeight);
//      }
//    }
//    }
    public void roundExpired(final RoundExpiry expire) {
//    if (currentRound.isEmpty()) {
//      LOG.error(
//              "Received Round timer expiry before round is created timerRound={}", expire.getView());
//      return;
//    }
//
//    FavreRound posRound = currentRound.get();
//    if (!expire.getView().equals(posRound.getRoundIdentifier())) {
//      LOG.trace(
//              "Ignoring Round timer expired which does not match current round. round={}, timerRound={}",
//              posRound.getRoundIdentifier(),
//              expire.getView());
//      return;
//    }
//
//        LOG.debug("round expired: $$");
//    doRoundChange(posRound.getRoundIdentifier().getRoundNumber() + 1);
    }

//    public void startRoundWith( final long headerTimestamp) {
    /// /    final Optional<Block> bestBlockFromRoundChange = roundChangeArtifacts.getBlock();
    /// /
    /// /    final RoundChangeCertificate roundChangeCertificate =
    /// /            roundChangeArtifacts.getRoundChangeCertificate();
//        final Block blockToPublish;
//        if (!bestBlockFromRoundChange.isPresent()) {
//            LOG.debug("Sending proposal with new block. round={}", roundState.getRoundIdentifier());
//            blockToPublish = blockCreator.createBlock(headerTimestamp, this.parentHeader).getBlock();
//        } else {
//            LOG.debug(
//                    "Sending proposal from VotedCertificate. round={}", roundState.getRoundIdentifier());
//
//            final BftBlockInterface bftBlockInterface =
//                    protocolContext.getConsensusContext(BftContext.class).getBlockInterface();
//            blockToPublish =
//                    bftBlockInterface.replaceRoundInBlock(
//                            bestBlockFromRoundChange.get(),
//                            getRoundIdentifier().getRoundNumber(),
//                            BftBlockHeaderFunctions.forCommittedSeal(bftExtraDataCodec));
//        }
//
//        updateStateWithProposalAndTransmit(blockToPublish, Optional.of(roundChangeCertificate));
//    }

    @Override
    public boolean checkValidState(int msgCode) {
        int currentStateCode = getRoundState().getCurrentState().getCode();
        if(msgCode==FavreMessage.SELECT_LEADER.getCode() && currentStateCode == FavreMessage.VOTE.getCode() ) {
            return true;
        }
        return  currentStateCode ==msgCode || msgCode==FavreMessage.VIEW_CHANGE.getCode();
    }

    private void startNewRound(ConsensusRoundIdentifier targetRound) {
        finalState.getBlockTimer().cancelTimer();
        long headerTimeStampSeconds = Math.round(clock.millis() / 1000D);
        finalState.getBlockTimer().startTimer(targetRound,()->headerTimeStampSeconds);
        proposerSelector.setCurrentLeader(Optional.empty());
        setCurrentRound(targetRound.getRoundNumber());
        getRoundState().setCurrentState(FavreMessage.SELECT_LEADER);
        callUpdateRound(targetRound.getRoundNumber());
    }

    private FavreExtraData readFavreData() {
        var extraData = blockchain.getChainHeadBlock().getHeader().getExtraData();
        return new FavreExtraDataCodec().decodeFavreData(extraData);
    }


    private synchronized void doRoundChange(final int newRoundNumber) {

        LOG.debug("currentRound.isPresent() {}", currentRound.isPresent());
        if (currentRound.isPresent() && currentRound.get().getRoundIdentifier().getRoundNumber() >= newRoundNumber) {
            LOG.debug("currentRound.get().getRoundIdentifier().getRoundNumber(){}, newRoundNumber {} ",
                    currentRound.get().getRoundIdentifier().getRoundNumber(), newRoundNumber);
            return;
        }
        LOG.debug(
                "Round has expired or changing based on RC quorum,current round={} ,new round{}",
                currentRound.get().getRoundIdentifier(),newRoundNumber);

        FavreRound posRoundNew = currentRound.get();
        var newRoundIdentifier = new ConsensusRoundIdentifier(currentRound.get().getRoundIdentifier().getSequenceNumber(), newRoundNumber);
        try {
            RoundChangePayload unsigned = messageFactory.createViewChangePayload(newRoundIdentifier, posRoundNew.getRoundState().getHeight());
            SignedData<RoundChangePayload> signedData = currentRound.get().createSignedData(unsigned);
            final RoundChange localViewChangeMessage = messageFactory.createViewChange(signedData);

            // Add local message to RoundState logic (merged from RoundChangeManager)
            // We treat our own message just like an incoming one to trigger state change if quorum is met
            handleRoundChangeMessage(localViewChangeMessage);

            transmitter.multicastRoundChange(localViewChangeMessage);

        } catch (final SecurityModuleException e) {
            LOG.warn("Failed to create signed RoundChange message.", e);
        }
    }

    private RoundState getRoundState() {
        return currentRound.map(FavreRound::getRoundState).orElse(null);
    }
    public void consumeSelectLeaderMessage(final SelectLeader msg){
        actionOrBufferMessage(
                msg,
                currentRound.isPresent() ? this::handleSelectLeaderMessage : (ignore) -> {},
                RoundState::addSelectLeaderMessage);
    }

    public void consumeProposeMessage(final Propose msg){
        actionOrBufferMessage(
                msg,
                currentRound.isPresent() ? this::handleProposalMessage : (ignore) -> {},
                RoundState::addProposalMessage);
    }
    public void consumeVoteMessage(final Vote msg){
        actionOrBufferMessage(
                msg,
                currentRound.isPresent() ? this::handleVoteMessage: (ignore) -> {},
                RoundState::addVoteMessage);
    }
    public void consumeCommitMessage(final Commit msg){
        actionOrBufferMessage(
                msg,
                currentRound.isPresent() ? this::handleCommitMessage : (ignore) -> {},
                RoundState::addCommitMessage);
    }

    public void consumeBlockAnnounceMessage(final BlockAnnounce msg){
        actionOrBufferMessage(
                msg,
                currentRound.isPresent() ? this::handleBlockAnnounceMessage : (ignore) -> {},
                RoundState::addBlockAnnounceMessage);
    }

    public void consumeRoundChangeMessage(final RoundChange msg){
        // Direct call to the merged handler which handles buffering internally for RoundChange
        // to support jumping to future rounds upon Quorum.
        handleRoundChangeMessage(msg);
    }


    public void handleRoundChangeMessage(final RoundChange message) {
        final ConsensusRoundIdentifier targetRound = message.getRoundIdentifier();

        LOG.debug(
                "Processing RoundChange from {}: block {}, round {}",
                message.getAuthor(),
                message.getRoundIdentifier().getSequenceNumber(),
                message.getRoundIdentifier().getRoundNumber());

        final MessageAge messageAge = determineAgeOfPayload(message.getRoundIdentifier().getRoundNumber());

        if (messageAge == MessageAge.PRIOR_ROUND) {
            LOG.debug("Received RoundChange Payload for a prior round. targetRound={}", targetRound);
            return;
        }

        // Determine which RoundState to add this message to (Current or Future Buffer)
        RoundState targetState;
        if (messageAge == MessageAge.CURRENT_ROUND && currentRound.isPresent()) {
            targetState = getRoundState();
        } else {
            // It's a future round, create or get from buffer
            Map<String, Long> info = Map.of(
                    "round", (long) targetRound.getRoundNumber() ,
                    "height", message.getSignedPayload().getPayload().getHeight()
            );
            targetState = futureRoundStateBuffer.computeIfAbsent(
                    targetRound.getRoundNumber()-1, k -> roundStateCreator.apply(info)
            );
        }

        // Add message to the specific state
        targetState.addRoundChangeMessage(message);

        // Check if we have enough messages for this specific round to switch
        // Note: We use false for isVote, assuming checkThreshold handles RoundChange sets correctly based on size/weight
        if (!isEarlyRoundChangeEnabled) {
            if (checkThreshold(targetState.getRoundChangeMessages(), false)) {
                LOG.debug(
                        "Received sufficient RoundChange messages to change round to targetRound={}", targetRound);
                startNewRound(targetRound);
                LOG.debug("startNewRound with round{} ", targetRound.getRoundNumber());
            }
        }
    }


    public void handleSelectLeaderMessage(final SelectLeader msg){
        handleSelectLeaderMessage(msg,true);
    }

    public void handleSelectLeaderMessage(final SelectLeader msg,boolean logReceived) {
        if (logReceived) {
            LOG.debug("Received a select leader message. round={}. author={}", msg.getRoundIdentifier(), msg.getAuthor());
        }
//        SelectLeaderPayload payload =msg.getSignedPayload().getPayload();
        if(determineAgeOfPayload(msg.getRoundIdentifier().getRoundNumber())==MessageAge.CURRENT_ROUND) {
            getRoundState().addSelectLeaderMessage(msg);
            LOG.debug("checkThreshold(getRoundState().getSelectLeaderMessages()) {}",checkThreshold(getRoundState().getSelectLeaderMessages(),false ));
            LOG.debug("proposerSelector.getCurrentProposer().isEmpty() {}",proposerSelector.getCurrentProposer().isEmpty());

            if (checkThreshold(getRoundState().getSelectLeaderMessages(),false) && proposerSelector.getCurrentProposer().isEmpty()) {
                LOG.debug("getRoundState().getSelectLeaderMessages() {}",Arrays.toString(getRoundState().getSelectLeaderMessages().toArray()));
                List<SelectLeader> candidates = filterLeaders(getRoundState().getSelectLeaderMessages(),
                        msg.getRoundIdentifier(), blockchain.getChainHeadHash());
                var seed = proposerSelector.seed(msg.getRoundIdentifier().getRoundNumber(), blockchain.getChainHeadHash(),
                        getRoundState().getHeight());
                SelectLeader selected = null;

                if (candidates.isEmpty()) {
                    if (currentRound.isPresent()) {
                        LOG.debug("currentRound.get().getNodeSet()totalSize(){}", currentRound.get().getNodeSet().totalSize());
                        LOG.debug("getRoundState().getSelectLeaderMessages().size(){}", getRoundState().getSelectLeaderMessages().size());
                        if (getRoundState().getSelectLeaderMessages().size() == currentRound.get().getNodeSet().totalSize()) {
                            LOG.debug("candidates.isEmpty()");
                            handleBlockTimerExpiry(msg.getRoundIdentifier());
                            return;
                        }
                        LOG.debug("wait for more selectleader messages");
                        return;
                    }
                } else if (candidates.size() == 1) {
                    selected = candidates.getFirst();
                    LOG.debug("candidates.size()==1 {}", selected.getAuthor());
                    leaderProof= selected.getSignedPayload().getPayload().getProof();
                    BigDecimal score= proposerSelector.getAllScore().get(selected.getAuthor());
                       var y= VRF.hash(selected.getSignedPayload().getPayload().getPublicKey(), seed, leaderProof);
                    proposerSelector.setCurrentLeader(Optional.of(selected.getAuthor()));
                    proposerSelector.setLeaderScore(score);
                    proposerSelector.setLeaderY(y);
                } else {
                    LOG.debug("candidates.size()= {}", candidates.size());
                    BigDecimal selectedScore = BigDecimal.ZERO;
                    Bytes32 selectedY = Bytes32.ZERO;
                    if(currentRound.isPresent()) {
                        LOG.debug("yes");
                        for (SelectLeader candidate : candidates) {
                            var proof = candidate.getSignedPayload().getPayload().getProof();
                            Optional<Node> optionalNode = currentRound.get().getNodeSet().getNode(candidate.getAuthor());
                            if(optionalNode.isPresent()) {
                                var publicKey = candidate.getSignedPayload().getPayload().getPublicKey();
                                var score = proposerSelector.getAllScore().get(optionalNode.get().getAddress());
                                LOG.debug(" author{}",candidate.getAuthor());
                                LOG.debug("score{}", score);
                                if (Objects.isNull(selected) || score.compareTo(selectedScore) < 0) {
                                    LOG.debug("previous selected:{}", selected);
                                    selectedScore = score;
                                    selected = candidate;
                                    selectedY =VRF.hash(publicKey, seed, proof);
                                }//todo:, if y equal -> instead of ID, we select earlier msg
                                else if (Objects.isNull(selected) || score.compareTo(selectedScore) == 0) {
                                    LOG.debug("previous selected:{}", selected);

                                    var y = VRF.hash(publicKey, seed, proof);
                                    if (y.compareTo(selectedY) < 0){
                                        selectedScore = score;
                                        selected = candidate;
                                        selectedY =y;
                                    }
                                }
                            }
                        }
                        if (Objects.nonNull(selected)) {
                            leaderProof= selected.getSignedPayload().getPayload().getProof();
                            proposerSelector.setCurrentLeader(Optional.of(selected.getAuthor()));
                            proposerSelector.setLeaderScore(selectedScore);
                            proposerSelector.setLeaderY(selectedY);

                        }
                    }
                }
                if(Objects.nonNull(selected)) {
                    LOG.debug("leader is {}", selected.getAuthor());
                }
                if (proposerSelector.isLocalProposer() && currentRound.isPresent() && Objects.nonNull(selected)) {
                    System.out.println("im leader");
                    getRoundState().setCurrentState(FavreMessage.VOTE);
                    currentRound.get().createProposalAndTransmit(clock, selected.getSignedPayload().getPayload().getProof()
                    );
                }else {
                    getRoundState().setCurrentState(FavreMessage.PROPOSE);
                }
            }
            else {
                if( proposerSelector.getCurrentProposer().isEmpty()) {
                    LOG.debug("SELECT LEADER not enough");
                }else {
                    boolean isProposerBefore=proposerSelector.isLocalProposer();
                   boolean isValidCandidates = !filterLeaders(Set.of(msg),
                            msg.getRoundIdentifier(), blockchain.getChainHeadHash()).isEmpty();
                    if(isValidCandidates) {
                        var publicKey = msg.getSignedPayload().getPayload().getPublicKey();
                        var proof = msg.getSignedPayload().getPayload().getProof();
                        var y = VRF.hash(publicKey, proposerSelector.getSeedAtRound(msg.getRoundIdentifier().getRoundNumber(), blockchain.getChainHeadHash(), getRoundState().getHeight()), proof);
                        var score = proposerSelector.getAllScore().get(msg.getAuthor());
                        LOG.debug("new y vrf {}, author{}", y,msg.getAuthor());
                        if( score.compareTo(proposerSelector.getLeaderScore()) < 0){
                            proposerSelector.setLeaderScore(score);
                            proposerSelector.setLeaderY(y);
                            proposerSelector.setCurrentLeader(Optional.of(msg.getAuthor()));
                        } else  if( score.compareTo(proposerSelector.getLeaderScore()) == 0){
                            if( y.compareTo(proposerSelector.getLeaderY()) <0 ) {
                                proposerSelector.setLeaderY(y);
                                proposerSelector.setCurrentLeader(Optional.of(msg.getAuthor()));
                            }
                        }
                    }
                    if (proposerSelector.isLocalProposer() && !isProposerBefore) {
                        System.out.println("im leader");
                        currentRound.get().createProposalAndTransmit(clock, leaderProof);
                    }
                }
            }
        }
        else {
            LOG.debug("invalid round in message");
        }
    }

    public List<SelectLeader> filterLeaders(Set<SelectLeader> leaders, ConsensusRoundIdentifier roundNumber,
                                                   Bytes32 prevBlockHash) {
        if(currentRound.isPresent()) {

            final long totalStake = currentRound.get().nodeSet.getAllNodes().stream().mapToLong(n ->
                    n.getStakeInfo().getStakedAmount()).sum();
            List<SelectLeader> condidates = new ArrayList<>();

            if (totalStake <= 0) {
                LOG.debug("total stake {} is below 0", totalStake);
                return condidates;
            }
            LOG.debug("roundNumber.getRoundNumber(){}",roundNumber.getRoundNumber());
            LOG.debug("prevBlockHash{}",prevBlockHash);
            LOG.debug("getRoundState().getHeight(){}",getRoundState().getHeight());
                   var seed = proposerSelector.seed(roundNumber.getRoundNumber(), prevBlockHash, getRoundState().getHeight());
//                    proposerSelector.getSeedAtRound(roundNumber.getRoundNumber()-1, blockchain.getChainHeadHash(), getRoundState().getHeight()));

            LOG.debug("seed is {}", seed);



            leaders.forEach(leaderMsg -> {
                var proof = leaderMsg.getSignedPayload().getPayload().getProof();
                LOG.debug("leaderMsg.getSignedPayload().getPayload().getProof()={}", proof.bytes());
                boolean isCandidate = leaderMsg.getSignedPayload().getPayload().isCandidate();
                SECPPublicKey publicKey = leaderMsg.getSignedPayload().getPayload().getPublicKey();
                if (isCandidate && currentRound.get().getNodeSet().getNode(leaderMsg.getAuthor()).isPresent()
                    && Util.publicKeyToAddress(publicKey).equals(leaderMsg.getAuthor())) {

                    Node node = currentRound.get().getNodeSet().getNode(leaderMsg.getAuthor()).get();
                    LOG.debug("node{}", node.getAddress());
                    LOG.debug("node leaderMsg.getAuthor(){}", leaderMsg.getAuthor());
                    LOG.debug("leaderMsg.getSignedPayload().getPayload().getPublicKey(){}", publicKey);
                    LOG.debug(" others knew publickey author is ={}",node.getPublicKey());

                    if (VRF.verify(publicKey, seed, proof)) {
                        LOG.debug("seed{}",seed);
                        if (proposerSelector.canLeader(proof,seed,node.getAddress(),publicKey)) {
                            condidates.add(leaderMsg);
                        }else {
                            LOG.debug("leaderMsg can't leader");
                        }
                    }
                    else {
                        LOG.debug("seed{}",seed);
                        LOG.debug("roundNumber.getRoundNumber(){}",roundNumber.getRoundNumber());
                        LOG.debug("prevBlockHash{}",prevBlockHash);
                        LOG.debug(" getRoundState().getHeight(){}", getRoundState().getHeight());
                        LOG.debug("proposerSelector.getSeedAtRound(roundNumber.getRoundNumber()-1{}, blockchain.getChainHeadHash(){}, getRoundState().getHeight()){}",
                                proposerSelector.getSeedAtRound(roundNumber.getRoundNumber()-1, blockchain.getChainHeadHash(), getRoundState().getHeight()));

                        LOG.debug("not verify vrf");
                    }
                }
            });
            return condidates;
        }
        return List.of();
    }


    public void handleProposalMessage(final Propose msg) {
        LOG.debug("Received a proposal message. round={}. author={}", msg.getRoundIdentifier(), msg.getAuthor());
        ProposePayload payload = msg.getSignedPayload().getPayload();
        final FavreBlock block = payload.getProposedBlock();

        favreMetricCalculator.recordProposalArrival(msg.getSignedPayload().getPayload().getProposedBlock().getBesuBlock());

        if (validateProposal(msg.getSignedPayload())) {
            proposerSelector.setCurrentLeader(Optional.of(msg.getAuthor()));
            LOG.debug("Valid a proposal message.");
            getRoundState().setProposeMessage(msg);

            sendVote(block);
        } else {
            LOG.debug("Invalid a proposal message.");
        }
    }

    private boolean validateProposal(SignedData<ProposePayload> payload) {
        int roundNumber = payload.getPayload().getRoundIdentifier().getRoundNumber();
        LOG.debug(" payload.getPayload().getRoundIdentifier().getRoundNumber() {} ", roundNumber);
        LOG.debug(" getRoundState().getRoundIdentifier().getRoundNumber() {} ", getRoundState().getRoundIdentifier().getRoundNumber());


        long headerTimeStampSeconds = payload.getPayload().getProposedBlock().getHeader().getTimestamp();
        long diff= headerTimeStampSeconds- parentHeader.getTimestamp();
        long systemTime = (long) (System.currentTimeMillis()/1000D);
        LOG.debug("roundNumber == getRoundState().getRoundIdentifier().getRoundNumber(){}",roundNumber == getRoundState().getRoundIdentifier().getRoundNumber());
        LOG.debug("diff >= (posConfig.getBlockPeriodSeconds() / 5)  ={}",diff >= (posConfig.getBlockPeriodSeconds() / 5) );
        LOG.debug("diff{}",diff);
        LOG.debug("headerTimeStampSeconds{}",headerTimeStampSeconds);
        LOG.debug("parentHeader.getTimestamp(){}",parentHeader.getTimestamp());
        LOG.debug("payload.getPayload().getHeight() == getRoundState().getHeight(){}",payload.getPayload().getHeight() == getRoundState().getHeight());
        LOG.debug("headerTimeStampSeconds-systemTime<1{}",headerTimeStampSeconds-systemTime<1);

        if(proposerSelector.getCurrentProposer().isPresent()) {
            LOG.debug("proposerSelector.getCurrentProposer().get().equals(payload.getAuthor()){}",proposerSelector.getCurrentProposer().get().equals(payload.getAuthor()));

            return roundNumber == getRoundState().getRoundIdentifier().getRoundNumber() &&
                    payload.getPayload().getHeight() == getRoundState().getHeight() &&
                    diff >= (posConfig.getBlockPeriodSeconds() / 5) &&
                    proposerSelector.getCurrentProposer().get().equals(payload.getAuthor()) &&
                    headerTimeStampSeconds-systemTime<1
                    ;
        }else {
            LOG.debug("proposerSelector.getCurrentProposer().isPresent()=false");
        }
        return false;
    }



    private void sendVote(final FavreBlock block) {
        LOG.debug("Sending vote message. round={}", getRoundState().getRoundIdentifier());
        try {
            getRoundState().setCurrentState(FavreMessage.VOTE);
            if(currentRound.isPresent()) {
                Bls.Signature blsSignature = getBlsSignature(block);
                VotePayload unsigned = messageFactory.createVotePayload(block,blsSignature);
                SignedData<VotePayload> signedData = currentRound.get().createSignedData(unsigned);


                final Vote localVoteMessage = messageFactory.createVote(signedData);
                getRoundState().addVoteMessage(localVoteMessage);
                if (proposerSelector.getCurrentProposer().isPresent()) {
                    Address proposer = proposerSelector.getCurrentProposer().get();
                    LOG.debug("proposer: {} ", proposer);
                    transmitter.multicastVote(localVoteMessage);

                }
            }
        } catch (final SecurityModuleException e) {
            LOG.warn("Failed to create a signed Vote; {}", e.getMessage());
        }
    }

    private Bls.Signature getBlsSignature(FavreBlock block) {
        String context= FavreMessage.VOTE.getCode() +"||"+ block.getHeader().getRoundIdentifier().getRoundNumber()
                +"||" + block.getHeader().getHeight() + "||" + block.getHash();
        byte[] message = context.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        // raw bytes, not the "0x..." string


        return Bls.sign(blsKeyPair.getSecretKey(),message);
    }

    public void handleVoteMessage(final Vote msg) {
        LOG.debug("Received a vote message. round={}. author={}", getRoundState().getRoundIdentifier(), msg.getAuthor());
        LOG.debug("block hash {}", msg.getSignedPayload().getPayload().getDigest().toHexString());
        if (validateBlockHash(msg.getSignedPayload().getPayload().getDigest()) &&
                validateHeightAndRound(msg.getSignedPayload().getPayload()) &&
                validateBlsSignature(msg.getSignedPayload().getPayload().getSignature(),msg.getSignedPayload().getPayload(),msg.getAuthor()))
        {
            getRoundState().addVoteMessage(msg);
            getRoundState().addBlsSignatureMessage(msg.getSignedPayload().getPayload().getSignature());
            if(checkThreshold(getRoundState().getVoteMessages(),true) && currentRound.isPresent() &&
                    !currentRound.get().isValidCommit()) {
//aggre
                sendCommit(getRoundState().getProposedBlock());

            }else {
                LOG.debug("votes not enough");
            }
        } else {
            LOG.debug("Invalid a vote message.");
        }
    }

    private boolean validateBlsSignature(Bls.Signature blsSignature, VotePayload votePayload, Address author) {
        String context = FavreMessage.VOTE.getCode() + "||" + votePayload.getRoundIdentifier().getRoundNumber()
                + "||" + votePayload.getHeight() + "||" + votePayload.getDigest();
        byte[] message = context.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        voteMessage=message;
        if (currentRound.isPresent()) {
            Optional<Node> nodeOptional = currentRound.get().getNodeSet().getNode(author);
            if (nodeOptional.isPresent()) {
                Bls.PublicKey blsPublicKey = nodeOptional.get().getBlsPublicKey();
                return Bls.verify(blsPublicKey, message, blsSignature);
            }
        }
        return false;
    }

    private boolean checkThreshold(Set<?> msg,boolean isVote) {
        return currentRound.map(posRound -> posRound.checkThreshold(msg, isVote)).orElse(false);
    }

    private boolean validateHeightAndRound(FavrePayload posPayload) {
        return posPayload.getHeight() == getRoundState().getHeight() &&
                posPayload.getRoundIdentifier().getRoundNumber() == getRoundState().getRoundIdentifier().getRoundNumber();
    }

    private boolean validateBlockHash(Hash blockHash) {
        if (Objects.isNull(getRoundState().getProposeMessage())) {
            LOG.debug("Propose message is null");
            return false;
        }
        FavreBlock block = getRoundState().getProposeMessage().getSignedPayload().getPayload().getProposedBlock();
        return blockHash.equals(block.getHash());
    }

    private void sendCommit(final FavreBlock block) {
        ConsensusRoundIdentifier roundIdentifier = getRoundState().getRoundIdentifier();
        LOG.debug("Sending Commit message. round={}", roundIdentifier);
        getRoundState().setCurrentState(FavreMessage.COMMIT);
        try {
            if (currentRound.isPresent()) {
                List<Bls.Signature> signatureList = getRoundState().getBlsSignaturesMessages().stream().toList();
                byte[] aggregate=Bls.aggregateSignatures(signatureList);
                if(currentRound.isPresent()) {
                    QuorumCertificate quorumCertificate = getQuorumCertificate(block, aggregate);
                    CommitPayload unsigned = messageFactory.createCommitPayload(block, quorumCertificate);
                    SignedData<CommitPayload> signedData = currentRound.get().createSignedData(unsigned);
                    final Commit localCommitMessage = messageFactory.createCommit(signedData);
                    getRoundState().addCommitMessage(localCommitMessage);
                    transmitter.multicastCommit(localCommitMessage);
                    handleCommitMessage(localCommitMessage);
                }
            }
        } catch (final SecurityModuleException e) {
            LOG.warn("Failed to create a signed Commit; {}", e.getMessage());
        }

    }

    private QuorumCertificate getQuorumCertificate(FavreBlock block, byte[] aggregate) {
        if(currentRound.isPresent()) {
            List<Address> addresses = currentRound.get().getNodeSet().getAllNodes().stream().map(Node::getAddress).toList();

            List<Address> voters = getRoundState().getVoteMessages().stream().map(BftMessage::getAuthor).toList();
            String bits="certificate bits: ";
            BitSet bitSet = new BitSet(voters.size());
            for (Address author : voters) {
                if (author != null && addresses.contains(author)) {
                    int index = addresses.indexOf(author);
                    if (index != -1) {
                        bitSet.set(index);
                        bits+=index+",";
                    }
                }
            }
            LOG.info(bits);
            for (Bls.PublicKey publicKey : currentRound.get().getNodeSet().getAllNodes().stream().map(Node::getBlsPublicKey).toList()) {
                LOG.info("qc publickey {}", publicKey.toHexString());
            }
            for (Address address : addresses) {
                LOG.info("qc address {}", address.toHexString());
            }

            return new QuorumCertificate(block.getHash(), block.getFavreBlockHeader().getHeight(),
                    (long) block.getFavreBlockHeader().getRoundIdentifier().getRoundNumber(), Bytes.wrap(aggregate), bitSet
            );
        }
        LOG.debug("Quorum certificate not found");
        return null;
    }

    public void handleCommitMessage(final Commit msg) {
        ConsensusRoundIdentifier roundIdentifier = getRoundState().getRoundIdentifier();
        LOG.debug("Received a commit message. round={}. author={}", roundIdentifier, msg.getAuthor());

        BitSet bitmap = msg.getSignedPayload().getPayload().getQuorumCertificate().getBitmap();
        List<Bls.PublicKey> committers = new ArrayList<>();

        if (currentRound.isPresent()) {
            NodeSet nodeSet = currentRound.get().getNodeSet();
            // Iterate over all set bits in the bitmap
            String one_bits="agg one bits: ";
            for (int i = bitmap.nextSetBit(0); i >= 0; i = bitmap.nextSetBit(i + 1)) {
                Node node = nodeSet.getNodeByIndex(i);
                one_bits+= i +",";
                committers.add(node.getBlsPublicKey());
            }
        LOG.debug("one_bits:{}",one_bits);
        }
        LOG.debug("commiters size={}", committers.size());
        boolean fastAggregateVerify=Bls.fastAggregateVerify(committers,voteMessage,msg.getSignedPayload().getPayload().getQuorumCertificate().getAggregate().toArray())
                ;
        if( validateHeightAndRound(msg.getSignedPayload().getPayload()) && currentRound.isPresent() &&
                validateBlockHash(msg.getSignedPayload().getPayload().getDigest()) &&
                !currentRound.get().isValidCommit()  && fastAggregateVerify  ) {
            retryCounter =0;
            getRoundState().addCommitMessage(msg);
            currentRound.get().setValidCommit(true);
            sendBlockAnnounce(msg);

        }else {
            LOG.debug("Invalid a commit message.");
            LOG.debug("fast aggregate verify: {}",fastAggregateVerify);
        }
//        startNewRound(new ConsensusRoundIdentifier(
//                roundIdentifier.getSequenceNumber()+1,
//                roundIdentifier.getRoundNumber()+1
//        ));
    }

    private void sendBlockAnnounce(Commit msg) {
        getRoundState().setCurrentState(FavreMessage.BLOCK_ANNOUNCE);
        if( currentRound.isPresent() && currentRound.get().isValidCommit()) {
            BlockAnnouncePayload unsigned = messageFactory.createBlockAnnouncePayload(msg.getSignedPayload().getPayload().getRoundIdentifier(),
                    msg.getSignedPayload().getPayload().getHeight(),msg.getSignedPayload().getPayload().getQuorumCertificate());
            LOG.debug("sending block announce");
            SignedData<BlockAnnouncePayload> signedData = currentRound.get().createSignedData(unsigned);
            final BlockAnnounce localBlockAnnounceMessage = messageFactory.createBlockAnnounce(signedData);
            getRoundState().addBlockAnnounceMessage(localBlockAnnounceMessage);
            transmitter.multicastBlockAnnounce(localBlockAnnounceMessage);
        }else{
            LOG.debug("cannot send block announce.");
        }
    }


    public void handleBlockAnnounceMessage(final BlockAnnounce msg) {
        ConsensusRoundIdentifier roundIdentifier = getRoundState().getRoundIdentifier();
        LOG.debug("Received a BlockAnnounce message. round={}. author={}", roundIdentifier, msg.getAuthor());
        if( validateHeightAndRound(msg.getSignedPayload().getPayload()) && currentRound.isPresent() &&
                currentRound.get().isValidCommit()) {
            getRoundState().addBlockAnnounceMessage(msg);
            if(checkThreshold(getRoundState().getBlockAnnounceMessages(),false)) {

//                boolean result= false;
//                finalState.getBlockTimer().cancelTimer();
                finalState.getBlockTimer().cancelTimer();
                QuorumCertificate qc=msg.getSignedPayload().getPayload().getQuorumCertificate();
                Bytes32 seed= proposerSelector.getSeedAtRound(
                        roundIdentifier.getRoundNumber(),blockchain.getChainHeadHash(),
                        msg.getSignedPayload().getPayload().getHeight());
                boolean isSuccess= currentRound.get().importBlockToChain(qc,seed);
                if(isSuccess) {
                    favreMetricCalculator.recordBlockCommit(getRoundState().getProposedBlock().getBesuBlock());
                    getRoundState().setCurrentState(FavreMessage.SELECT_LEADER);
                    final long now = clock.millis() / 1000;
                    finalState.getBlockTimer().startTimer(roundIdentifier, () -> now);
                }else {
                    handleBlockTimerExpiry(roundIdentifier);
                }
            }else {
                LOG.debug("Invalid a BlockAnnounce message.");
            }
        }else {
            LOG.debug("validateHeightAndRound(msg.getSignedPayload().getPayload()){} && currentRound.isPresent() {}&&\n" +
                    " currentRound.get().isValidCommit(){}",validateHeightAndRound(msg.getSignedPayload().getPayload()) , currentRound.isPresent(),
                    currentRound.get().isValidCommit());
        }
    }
    private <P extends FavrePayload, M extends BftMessage<P>> void actionOrBufferMessage(
            final M posMessage,
            final Consumer<M> inRoundHandler,
            final BiConsumer<RoundState, M> buffer) {
        final MessageAge messageAge =
                determineAgeOfPayload(posMessage.getRoundIdentifier().getRoundNumber());
        if (messageAge == MessageAge.CURRENT_ROUND) {
            inRoundHandler.accept(posMessage);
        } else if (messageAge == MessageAge.FUTURE_ROUND) {
            final ConsensusRoundIdentifier msgRoundId = posMessage.getRoundIdentifier();
            Map<String, Long> info = Map.of(
                    "round", (long) msgRoundId.getRoundNumber(),
                    "height", posMessage.getSignedPayload().getPayload().getHeight()
            );
            final RoundState roundstate =
                    futureRoundStateBuffer.computeIfAbsent(
                            msgRoundId.getRoundNumber(), k -> roundStateCreator.apply(info)
                    );
            buffer.accept(roundstate, posMessage);
        }
    }


    private void setCurrentRound(final int roundNumber) {
        if(roundNumber==0 && currentRound.isPresent()) {
            return;
        }
        LOG.debug("Starting new round {}", roundNumber);
        // validate the current round

        if (futureRoundStateBuffer.containsKey(roundNumber)) {
            LOG.debug("Round state {} has been added to future round state buffer",roundNumber);
            currentRound = Optional.of(
                            roundFactory.createNewRoundWithState(parentHeader, futureRoundStateBuffer.get(roundNumber)));
            checkMessages();


            futureRoundStateBuffer.keySet().removeIf(k -> k <= roundNumber);
        } else {
            currentRound = Optional.of(roundFactory.createNewRound(parentHeader, roundNumber));
        }
        currentRound.get().setFavreBlockHeightManager(this);
//    // discard roundChange messages from the current and previous rounds
//    roundChangeManager.discardRoundsPriorTo(currentRound.get().getRoundIdentifier());
    }

    private void checkMessages() {
        if (currentRound.isPresent()) {
            for (SelectLeader selectLeaderMessage : currentRound.get().getRoundState().getSelectLeaderMessages()) {
                handleSelectLeaderMessage(selectLeaderMessage);
            }
            for (Propose proposeMessage : currentRound.get().getRoundState().getProposeMessages()) {
                handleProposalMessage(proposeMessage);
            }
            for (Vote voteMessage : currentRound.get().getRoundState().getVoteMessages()) {
                handleVoteMessage(voteMessage);
            }
            for (Commit commitMessage : currentRound.get().getRoundState().getCommitMessages()) {
                handleCommitMessage(commitMessage);
            }
            for (BlockAnnounce blockAnnounceMessage : currentRound.get().getRoundState().getBlockAnnounceMessages()) {
                handleBlockAnnounceMessage(blockAnnounceMessage);
            }
            for (RoundChange viewChangeMessage : currentRound.get().getRoundState().getRoundChangeMessages()) {
                handleRoundChangeMessage(viewChangeMessage);
            }
        }
    }


    private void callUpdateRound(int roundNumber) {
        if(currentRound.isEmpty()) {
            setCurrentRound(roundNumber);
        }
        proposerSelector.clearScores();
        currentRound.get().updateRound(blockchain.getChainHeadBlock(), clock, roundNumber);

    }


    public long getChainHeight() {
        return parentHeader.getBesuHeader().getNumber() + 1;
    }

    public BlockHeader getParentBlockHeader() {
        return parentHeader.getBesuHeader();
    }

    public MessageAge determineAgeOfPayload(final int messageRoundNumber) {
        final int currentRoundNumber = currentRound.map(r -> r.getRoundIdentifier().getRoundNumber()).orElse(-1);
        if (messageRoundNumber > currentRoundNumber) {
            return MessageAge.FUTURE_ROUND;
        } else if (messageRoundNumber == currentRoundNumber) {
            return MessageAge.CURRENT_ROUND;
        }
        return MessageAge.PRIOR_ROUND;
    }

    /**
     * The enum Message age.
     */
    public enum MessageAge {
        /**
         * Prior round message age.
         */
        PRIOR_ROUND,
        /**
         * Current round message age.
         */
        CURRENT_ROUND,
        /**
         * Future round message age.
         */
        FUTURE_ROUND
    }


}