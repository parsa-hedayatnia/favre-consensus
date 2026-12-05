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
package org.hyperledger.besu.consensus.favre;

import static org.hyperledger.besu.ethereum.mainnet.AbstractGasLimitSpecification.DEFAULT_MAX_GAS_LIMIT;
import static org.hyperledger.besu.ethereum.mainnet.AbstractGasLimitSpecification.DEFAULT_MIN_GAS_LIMIT;

import org.hyperledger.besu.consensus.common.bft.BftHelpers;
import org.hyperledger.besu.consensus.common.bft.headervalidationrules.BftCoinbaseValidationRule;
import org.hyperledger.besu.consensus.common.bft.headervalidationrules.BftValidatorsValidationRule;
import org.hyperledger.besu.consensus.favre.validation.ValidateHeightForBlock;
import org.hyperledger.besu.datatypes.Hash;
import org.hyperledger.besu.ethereum.chain.Blockchain;
import org.hyperledger.besu.ethereum.core.BlockHeader;
import org.hyperledger.besu.ethereum.mainnet.BlockHeaderValidator;
import org.hyperledger.besu.ethereum.mainnet.feemarket.BaseFeeMarket;
import org.hyperledger.besu.ethereum.mainnet.headervalidationrules.AncestryValidationRule;
import org.hyperledger.besu.ethereum.mainnet.headervalidationrules.ConstantFieldValidationRule;
import org.hyperledger.besu.ethereum.mainnet.headervalidationrules.GasLimitRangeAndDeltaValidationRule;
import org.hyperledger.besu.ethereum.mainnet.headervalidationrules.GasUsageValidationRule;
import org.hyperledger.besu.ethereum.mainnet.headervalidationrules.TimestampBoundedByFutureParameter;
import org.hyperledger.besu.ethereum.mainnet.headervalidationrules.TimestampMoreRecentThanParent;

import java.time.Duration;
import java.util.Optional;
import java.util.function.Supplier;

import org.apache.tuweni.units.bigints.UInt256;

/** The Ibft block header validation ruleset factory. */
public class FavreBlockHeaderValidationRulesetFactory {
  /** Default constructor. */
  private FavreBlockHeaderValidationRulesetFactory() {}


  public static BlockHeaderValidator.Builder blockHeaderValidator(
          final Duration minimumTimeBetweenBlocks, final Optional<BaseFeeMarket> baseFeeMarket, Supplier<Blockchain> blockchainProvider) {
    final BlockHeaderValidator.Builder ruleBuilder =
        new BlockHeaderValidator.Builder()
            .addRule(new AncestryValidationRule())
            .addRule(new GasUsageValidationRule())
            .addRule(
                new GasLimitRangeAndDeltaValidationRule(
                    DEFAULT_MIN_GAS_LIMIT, DEFAULT_MAX_GAS_LIMIT, baseFeeMarket))
            .addRule(new TimestampBoundedByFutureParameter(1))
            .addRule(
                new ConstantFieldValidationRule<>(
                    "MixHash", BlockHeader::getMixHash, BftHelpers.EXPECTED_MIX_HASH))
            .addRule(
                new ConstantFieldValidationRule<>(
                    "OmmersHash", BlockHeader::getOmmersHash, Hash.EMPTY_LIST_HASH))
            .addRule(
                new ConstantFieldValidationRule<>(
                    "Difficulty", BlockHeader::getDifficulty, UInt256.ONE))
            .addRule(new ConstantFieldValidationRule<>("Nonce", BlockHeader::getNonce, 0L))
            .addRule(new BftValidatorsValidationRule())
            .addRule(new BftCoinbaseValidationRule());
//            .qaddRule(new BftCommitSealsValidationRule());

    // Currently the minimum acceptable time between blocks is 1 second. The timestamp of an
    // Ethereum header is stored as seconds since Unix epoch so blocks being produced more
    // frequently than once a second cannot pass this validator. For non-production scenarios
    // (e.g. for testing block production much more frequently than once a second) Besu has
    // an experimental 'xblockperiodmilliseconds' option for BFT chains. If this is enabled
    // we cannot apply the TimestampMoreRecentThanParent validation rule so we do not add it
    if (minimumTimeBetweenBlocks.compareTo(Duration.ofSeconds(1)) >= 0) {
      ruleBuilder.addRule(new TimestampMoreRecentThanParent(minimumTimeBetweenBlocks.getSeconds()/5));
    }
    ruleBuilder.addRule(new ValidateHeightForBlock(blockchainProvider));
    return ruleBuilder;
  }
}
