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

import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;
import org.hyperledger.besu.config.FavreConfigOptions;
import org.hyperledger.besu.consensus.common.bft.ConsensusRoundIdentifier;
import org.hyperledger.besu.consensus.common.bft.payload.SignedData;
import org.hyperledger.besu.consensus.favre.FavreBlockCreator;
import org.hyperledger.besu.consensus.favre.FavreBlockCreatorFactory;
import org.hyperledger.besu.consensus.favre.FavreExtraDataCodec;
import org.hyperledger.besu.consensus.favre.FavreProtocolSchedule;
import org.hyperledger.besu.consensus.favre.bls.Bls;
import org.hyperledger.besu.consensus.favre.core.*;
import org.hyperledger.besu.consensus.favre.messagewrappers.*;
import org.hyperledger.besu.consensus.favre.network.FavreMessageTransmitter;
import org.hyperledger.besu.consensus.favre.payload.*;
import org.hyperledger.besu.consensus.favre.validation.MessageValidatorFactory;
import org.hyperledger.besu.consensus.favre.vrf.VRF;
import org.hyperledger.besu.crypto.SECPPublicKey;
import org.hyperledger.besu.ethereum.ProtocolContext;
import org.hyperledger.besu.util.Subscribers;

/** The Favre round factory. */
public class FavreRoundFactory {

    private static final Logger log = LogManager.getLogger(FavreRoundFactory.class);
    private final FavreFinalState finalState;
    private final FavreBlockCreatorFactory blockCreatorFactory;
    private final ProtocolContext protocolContext;
    private final FavreProtocolSchedule protocolSchedule;
    private final FavreConfigOptions configOptions;
    private final Subscribers<FavreMinedBlockObserver> minedBlockObservers;
    private final MessageValidatorFactory messageValidatorFactory;
    private final MessageFactory messageFactory;
    private final FavreExtraDataCodec posExtraDataCodec;
    private final ContractCaller contractCaller;
    private final NodeSet nodeSet;
    private final FavreProposerSelector proposerSelector;

    /**
     * Instantiates a new Favre round factory.
     *
     * @param finalState the final state
     * @param protocolContext the protocol context
     * @param protocolSchedule the protocol schedule
     * @param minedBlockObservers the mined block observers
     * @param messageValidatorFactory the message validator factory
     * @param messageFactory the message factory
     * @param posExtraDataCodec the bft extra data codec
     */
    public FavreRoundFactory(
            final FavreFinalState finalState,
            final ProtocolContext protocolContext,
            final FavreProtocolSchedule protocolSchedule, FavreConfigOptions configOptions,
            final Subscribers<FavreMinedBlockObserver> minedBlockObservers,
            final MessageValidatorFactory messageValidatorFactory,
            final MessageFactory messageFactory,
            final FavreExtraDataCodec posExtraDataCodec, ContractCaller contractCaller, NodeSet nodeSet, FavreProposerSelector proposerSelector) {
        this.finalState = finalState;
        this.blockCreatorFactory = finalState.getBlockCreatorFactory();
        this.protocolContext = protocolContext;
        this.protocolSchedule = protocolSchedule;
        this.configOptions = configOptions;
        this.minedBlockObservers = minedBlockObservers;
        this.messageValidatorFactory = messageValidatorFactory;
        this.messageFactory = messageFactory;
        this.posExtraDataCodec = posExtraDataCodec;
        this.contractCaller = contractCaller;
        this.nodeSet = nodeSet;
        this.proposerSelector = proposerSelector;
    }

    /**
     * Create new favre round.
     *
     * @param parentHeader the parent header
     * @param round the round
     * @return the favre round
     */
    public FavreRound createNewRound(final FavreBlockHeader parentHeader, final int round) {
        long nextBlockHeight = parentHeader.getBesuBlockHeader().getNumber() + 1;
        final ConsensusRoundIdentifier roundIdentifier =
                new ConsensusRoundIdentifier(nextBlockHeight, round);

        final RoundState roundState =
                new RoundState(
                        roundIdentifier,
                        finalState.getQuorum(),
                        nextBlockHeight
                        );

        return createNewRoundWithState(parentHeader, roundState);
    }

    /**
     * Create new Favre round with state.
     *
     * @param parentHeader the parent header
     * @param roundState the round state
     * @return the favre round
     */
    public FavreRound createNewRoundWithState(
            final FavreBlockHeader parentHeader, final RoundState roundState) {
        final FavreBlockCreator blockCreator =
                blockCreatorFactory.create(roundState.getRoundIdentifier().getRoundNumber());
//
        final FavreMessageTransmitter messageTransmitter =
                new FavreMessageTransmitter(messageFactory, finalState.getValidatorMulticaster(),finalState.getLocalAddress());

        return new FavreRound(
                roundState,
                blockCreator,
                protocolContext,
                protocolSchedule,
                minedBlockObservers,
                finalState.getNodeKey(),
                messageFactory,
                messageTransmitter,
                finalState.getRoundTimer(),
                configOptions,
                posExtraDataCodec,
                parentHeader,
                contractCaller,
                nodeSet,
                proposerSelector,
                finalState
                );
    }

    public static class MessageFactory{

        public Propose createPropose(SignedData<ProposePayload> payload) {
            return new Propose(payload);
        }
        public Vote createVote(SignedData<VotePayload> payload) {
            return new Vote(payload);
        }

        public Commit createCommit(SignedData<CommitPayload> payload) {
            return new Commit(payload);
        }
        public BlockAnnounce createBlockAnnounce(SignedData<BlockAnnouncePayload> payload) {
            return new BlockAnnounce(payload);
        }
        public RoundChange createViewChange(SignedData<RoundChangePayload> payload) {
            return new RoundChange(payload);
        }
        public SelectLeader createSelectLeader(SignedData<SelectLeaderPayload> payload) {
            return new SelectLeader(payload);
        }


        public SelectLeaderPayload createSelectLeaderPayload(ConsensusRoundIdentifier round, long height, VRF.Proof proof,
                                                             boolean isCandidate, SECPPublicKey publicKey) {
            return SelectLeaderPayload.builder()
                    .roundIdentifier(round)
                    .height(height)
                    .proof(proof)
                    .isCandidate(isCandidate)
                    .publicKey(publicKey)
                    .build();
        }

        public BlockAnnouncePayload createBlockAnnouncePayload(ConsensusRoundIdentifier round, long height,QuorumCertificate quorumCertificate) {
            return BlockAnnouncePayload.builder()
                    .roundIdentifier(round)
                    .height(height)
                    .quorumCertificate(quorumCertificate)
                    .build();
        }
        
        public CommitPayload createCommitPayload(FavreBlock block, QuorumCertificate quorumCertificate) {
            return CommitPayload.builder()
                    .roundIdentifier(block.getHeader().getRoundIdentifier())
                    .height(block.getHeader().getHeight())
                    .digest(block.getHash())
                    .quorumCertificate(quorumCertificate)
                    .build();
        }

        public RoundChangePayload createViewChangePayload(ConsensusRoundIdentifier roundIdentifier, long height) {
            log.debug("createViewChangePayload roundIdentifier={} height={}", roundIdentifier, height);
            return RoundChangePayload.builder()
                    .roundIdentifier(roundIdentifier)
                    .height(height)
                    .build();
        }


        public ProposePayload createProposePayload(ConsensusRoundIdentifier round, long height, FavreBlock block, VRF.Proof proof) {
            return ProposePayload.builder()
                    .roundIdentifier(round)
                    .height(height)
                    .proposedBlock(block)
                    .proof(proof)
                    .build();
        }

        public VotePayload createVotePayload(FavreBlock block, Bls.Signature blsSignature) {
            return VotePayload.builder()
                    .digest(block.getHash())
                    .roundIdentifier(block.getHeader().getRoundIdentifier())
                    .height(block.getHeader().getHeight())
                    .signature(blsSignature)
                    .build();
        }


    }
}
