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
package org.hyperledger.besu.consensus.favre.messagewrappers;

import org.hyperledger.besu.consensus.common.bft.messagewrappers.BftMessage;
import org.hyperledger.besu.consensus.common.bft.payload.SignedData;
import org.hyperledger.besu.consensus.favre.payload.BlockAnnouncePayload;
import org.hyperledger.besu.consensus.favre.payload.PayloadDeserializers;
import org.hyperledger.besu.ethereum.rlp.BytesValueRLPOutput;
import org.hyperledger.besu.ethereum.rlp.RLP;

import org.apache.tuweni.bytes.Bytes;
import org.hyperledger.besu.ethereum.rlp.RLPInput;

/** The BlockAnnounce. */
public class BlockAnnounce extends BftMessage<BlockAnnouncePayload> {

  /**
   * Instantiates a new BlockAnnounce.
   *
   * @param payload the payload
   */
  public BlockAnnounce(final SignedData<BlockAnnouncePayload> payload) {
    super(payload);
  }

  @Override
  public Bytes encode() {
    final BytesValueRLPOutput rlpOut = new BytesValueRLPOutput();
    rlpOut.startList();
    getSignedPayload().writeTo(rlpOut);
    rlpOut.endList();
    return rlpOut.encoded();
  }


  public static BlockAnnounce decode(final Bytes data) {
    final RLPInput rlpIn = RLP.input(data);
    rlpIn.enterList();
    final SignedData<BlockAnnouncePayload> payload =
            PayloadDeserializers.readSignedBlockAnnouncePayloadFrom(rlpIn);

    rlpIn.leaveList();
    return new BlockAnnounce(payload);
  }
}
