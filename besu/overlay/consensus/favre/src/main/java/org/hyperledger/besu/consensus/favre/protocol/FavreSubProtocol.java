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
package org.hyperledger.besu.consensus.favre.protocol;

import org.hyperledger.besu.consensus.favre.messagedata.FavreMessage;
import org.hyperledger.besu.ethereum.p2p.rlpx.wire.Capability;
import org.hyperledger.besu.ethereum.p2p.rlpx.wire.SubProtocol;

import java.util.Arrays;
import java.util.Map;
import java.util.stream.Collectors;


public class FavreSubProtocol implements SubProtocol {

  /** The constant NAME. */
  public static String NAME = "FAVRE";


  public static final Capability FAVRE = Capability.create(NAME, 1);

  private static final FavreSubProtocol INSTANCE = new FavreSubProtocol();

  // Precomputed map for fast lookup by code
  private static final Map<Integer, FavreMessage> CODE_TO_MESSAGE =
          Arrays.stream(FavreMessage.values()).collect(Collectors.toMap(FavreMessage::getCode, m -> m));

  /** Default constructor. */
  public FavreSubProtocol() {}


  public static FavreSubProtocol get() {
    return INSTANCE;
  }

  @Override
  public String getName() {
    return NAME;
  }

  @Override
  public int messageSpace(final int protocolVersion) {
    return FavreMessage.MESSAGE_SPACE.getCode();
  }

  @Override
  public boolean isValidMessageCode(final int protocolVersion, final int code) {
    FavreMessage message = CODE_TO_MESSAGE.get(code);
    if (message == null) {
      return false;
    }
    return switch (message) {
      case PROPOSE, VOTE, COMMIT, VIEW_CHANGE , SELECT_LEADER,BLOCK_ANNOUNCE-> true;
      default -> false;
    };
  }

  @Override
  public String messageName(final int protocolVersion, final int code) {
    FavreMessage message = CODE_TO_MESSAGE.get(code);
    if (message == null) {
      return INVALID_MESSAGE_NAME;
    }
    return switch (message) {
      case PROPOSE -> "Proposal";
      case VOTE -> "Vote";
      case COMMIT -> "Commit";
      case VIEW_CHANGE -> "RoundChange";
      case SELECT_LEADER -> "SelectLeader";
      case BLOCK_ANNOUNCE -> "BlockAnnounce";
      default -> INVALID_MESSAGE_NAME;
    };
  }

}
