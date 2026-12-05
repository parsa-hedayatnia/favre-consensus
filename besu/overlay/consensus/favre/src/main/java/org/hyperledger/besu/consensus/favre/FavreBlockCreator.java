/*
 * Copyright contributors to Besu.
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

import lombok.Builder;
import lombok.Data;
import lombok.EqualsAndHashCode;
import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;
import org.apache.tuweni.bytes.Bytes32;
import org.hyperledger.besu.consensus.common.bft.BftBlockHeaderFunctions;
import org.hyperledger.besu.consensus.common.bft.ConsensusRoundIdentifier;
import org.hyperledger.besu.consensus.favre.core.FavreBlock;
import org.hyperledger.besu.consensus.favre.core.FavreBlockHeader;
import org.hyperledger.besu.consensus.favre.statemachine.QuorumCertificate;
import org.hyperledger.besu.crypto.SECPSignature;
import org.hyperledger.besu.datatypes.Address;
import org.hyperledger.besu.ethereum.blockcreation.BlockCreator;
import org.hyperledger.besu.ethereum.core.Block;
import org.hyperledger.besu.ethereum.core.BlockHeader;
import org.hyperledger.besu.ethereum.core.BlockHeaderBuilder;

import java.util.Collection;
@Data
@Builder
//@NoArgsConstructor
//@AllArgsConstructor
@EqualsAndHashCode(callSuper = false)
public class FavreBlockCreator {

  private static final Logger log = LogManager.getLogger(FavreBlockCreator.class);
  private final BlockCreator besuBlockCreator;
  private final FavreExtraDataCodec posExtraDataCodec;


  public FavreBlock createBlock(
          final long headerTimeStampSeconds, final FavreBlockHeader parentHeader, Address proposer) {
    var blockResult = besuBlockCreator.createBlock(headerTimeStampSeconds, parentHeader.getBesuBlockHeader());
    log.info("transaction size:{}",blockResult.getTransactionSelectionResults().getSelectedTransactions().size());
    var round=new ConsensusRoundIdentifier(
            parentHeader.getRoundIdentifier().getSequenceNumber()+1,
            parentHeader.getRoundIdentifier().getRoundNumber()+1
    );
//    FavreBlockHeader header=FavreBlockHeader.builder()
//            .besuHeader(blockResult.getBlock().getHeader())
//            .roundIdentifier(round)
//            .proposer(proposer)
//            .build();
    return new FavreBlock(blockResult.getBlock(),round,proposer);
  }

  public FavreBlock createSealedBlock(
          final FavreBlock block, final int roundNumber, final Collection<SECPSignature> commitSeals, Address propser,
          QuorumCertificate quorumCertificate, Bytes32 seed ) {
      log.debug("creating sealed block");
    final Block besuBlock = BlockUtil.toBesuBlock(block);
    final FavreBlockHeader initialHeader = block.getHeader();
    final FavreExtraData initialExtraData =
        posExtraDataCodec.decodeFavre(BlockUtil.toBesuBlockHeader(initialHeader));

    final FavreExtraData sealedExtraData =
        new FavreExtraData(
            initialExtraData.getVanityData(),
            commitSeals,
            initialExtraData.getVote(),
            roundNumber,
            initialExtraData.getValidators(),
            propser,
                initialExtraData.getPublicKeys(),
                initialExtraData.getBlsPublicKeys(),
                initialExtraData.getPops(),
                quorumCertificate,seed

        );

    final BlockHeader sealedHeader =
        BlockHeaderBuilder.fromHeader(BlockUtil.toBesuBlockHeader(initialHeader))
            .extraData(posExtraDataCodec.encodeFavreData(sealedExtraData))
            .blockHeaderFunctions(BftBlockHeaderFunctions.forOnchainBlock(posExtraDataCodec))
            .buildBlockHeader();
    final Block sealedBesuBlock = new Block(sealedHeader, besuBlock.getBody());
    return new FavreBlock(sealedBesuBlock,block.getFavreBlockHeader());
  }
}
