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
package org.hyperledger.besu.consensus.favre.core;

import com.fasterxml.jackson.core.JsonProcessingException;
import lombok.Builder;
import lombok.Data;
import lombok.EqualsAndHashCode;
import org.hyperledger.besu.consensus.common.bft.BftBlockHeaderFunctions;
import org.hyperledger.besu.consensus.common.bft.ConsensusRoundIdentifier;
import org.hyperledger.besu.consensus.favre.FavreExtraDataCodec;
import org.hyperledger.besu.datatypes.Address;
import org.hyperledger.besu.datatypes.Hash;
import org.hyperledger.besu.ethereum.core.Block;
import org.hyperledger.besu.ethereum.rlp.RLPInput;
import org.hyperledger.besu.ethereum.rlp.RLPOutput;

import java.io.IOException;

@Data
@Builder
//@NoArgsConstructor
//@AllArgsConstructor
@EqualsAndHashCode(callSuper = false)
public class FavreBlock {

  private final Block besuBlock;
  private final FavreBlockHeader favreBlockHeader;

  /**
   * Constructs a FavreBlock from a Besu Block.
   *
   * @param besuBlock the Besu Block
   */
  public FavreBlock(final Block besuBlock, ConsensusRoundIdentifier roundIdentifier, Address proposer) {
    this.besuBlock = besuBlock;
    this.favreBlockHeader = new FavreBlockHeader(besuBlock.getHeader(),roundIdentifier,proposer);
  }

  public FavreBlock(final Block besuBlock, FavreBlockHeader favreBlockHeader) {
    this.besuBlock = besuBlock;
    this.favreBlockHeader = favreBlockHeader;
  }


  public FavreBlockHeader getHeader() {
    return favreBlockHeader;
  }


  public boolean isEmpty() {
    return besuBlock.getHeader().getTransactionsRoot().equals(Hash.EMPTY_TRIE_HASH);
  }

  public void writeTo(RLPOutput rlpOutput) throws JsonProcessingException {

    besuBlock.writeTo(rlpOutput);
    favreBlockHeader.writeTo(rlpOutput);
  }

  public static FavreBlock readFrom(RLPInput rlpInput) throws IOException {
//    Block block= Block.readFrom(rlpInput, BftBlockHeaderFunctions.forCommittedSeal(new FavreExtraDataCodec()));
    Block block= Block.readFrom(rlpInput, BftBlockHeaderFunctions.forCommittedSeal(new FavreExtraDataCodec()));
    FavreBlockHeader header= FavreBlockHeader.readFrom(rlpInput,block.getHeader());
    return new FavreBlock(block,header);
  }

  public Hash getHash() {
    return besuBlock.getHeader().getHash();
  }
}
