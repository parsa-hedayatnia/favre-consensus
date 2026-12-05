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

import org.hyperledger.besu.config.FavreConfigOptions;
import org.hyperledger.besu.consensus.favre.bls.Bls;
import org.hyperledger.besu.consensus.favre.core.FavreBlockHeader;
import org.hyperledger.besu.consensus.favre.core.FavreFinalState;
import org.hyperledger.besu.consensus.favre.metrics.FavreMetricCalculator;
import org.hyperledger.besu.consensus.favre.network.FavreMessageTransmitter;
import org.hyperledger.besu.consensus.favre.validation.MessageValidatorFactory;

import org.hyperledger.besu.ethereum.chain.Blockchain;
import org.hyperledger.besu.ethereum.eth.manager.EthPeers;
import org.hyperledger.besu.ethereum.eth.sync.state.SyncState;
import org.hyperledger.besu.ethereum.eth.transactions.TransactionPool;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** The Favre block height manager factory. */
public class FavreBlockHeightManagerFactory {

    private static final Logger LOG = LoggerFactory.getLogger(FavreBlockHeightManagerFactory.class);

    private final FavreRoundFactory roundFactory;
    private final TransactionPool transactionPool;
    private final FavreFinalState finalState;
    private final MessageValidatorFactory messageValidatorFactory;
    private final FavreConfigOptions posConfig;
    private final FavreRoundFactory.MessageFactory messageFactory;
    private final FavreProposerSelector posProposerSelector;
    private final Bls.KeyPair blsKeyPair;
    private final EthPeers ethPeers;
    private final SyncState syncState;
    /**
     * Instantiates a new Favre block height manager factory.
     *
     * @param finalState              the final state
     * @param roundFactory            the round factory
     * @param messageValidatorFactory the message validator factory
     * @param messageFactory          the message factory
     * @param blsKeyPair
     */
    public FavreBlockHeightManagerFactory(
            final FavreFinalState finalState,
            final FavreRoundFactory roundFactory, TransactionPool transactionPool,
            final MessageValidatorFactory messageValidatorFactory, FavreConfigOptions posConfig,
            final FavreRoundFactory.MessageFactory messageFactory, FavreProposerSelector posProposerSelector, EthPeers ethPeers, SyncState syncState, Bls.KeyPair blsKeyPair) {
        this.roundFactory = roundFactory;
        this.finalState = finalState;
        this.transactionPool = transactionPool;
        this.messageValidatorFactory = messageValidatorFactory;
        this.posConfig = posConfig;
        this.messageFactory = messageFactory;
        this.posProposerSelector = posProposerSelector;
        this.ethPeers = ethPeers;
        this.syncState = syncState;
        this.blsKeyPair = blsKeyPair;
    }

    /**
     * Create base favre block height manager.
     *
     * @param parentHeader the parent header
     * @return the base favre block height manager
     */
    public BaseFavreBlockHeightManager create(final FavreBlockHeader parentHeader, Blockchain blockchain) {
        if (finalState.isLocalNodeValidator()) {
            LOG.debug("Local node is a validator");
            return createFullBlockHeightManager(parentHeader,blockchain);
        } else {
            LOG.debug("Local node is a non-validator");
            return createNoOpBlockHeightManager(parentHeader);
        }
    }

    /**
     * Create a no-op block height manager.
     *
     * @param parentHeader the parent header
     * @return the no-op height manager
     */
    protected BaseFavreBlockHeightManager createNoOpBlockHeightManager(
            final FavreBlockHeader parentHeader) {
        return new NoOpBlockHeightManager(parentHeader);
    }

    private BaseFavreBlockHeightManager createFullBlockHeightManager(final FavreBlockHeader parentHeader,Blockchain blockchain) {
        return new FavreBlockHeightManager(
                transactionPool,
                parentHeader,
                finalState,
                roundFactory,
                finalState.getClock(),
                messageFactory,
                posProposerSelector,
                new FavreMessageTransmitter(messageFactory, finalState.getValidatorMulticaster(),finalState.getLocalAddress()),
                posConfig,
                blockchain,
                ethPeers,
                syncState,
                blsKeyPair
                );
    }
}
