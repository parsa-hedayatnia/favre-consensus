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

import org.hyperledger.besu.consensus.common.bft.statemachine.BaseBlockHeightManager;
import org.hyperledger.besu.consensus.favre.messagewrappers.*;

/** The interface Base favre block height manager. */
public interface BaseFavreBlockHeightManager extends BaseBlockHeightManager {

  void handleProposalMessage(final Propose msg);
  void handleVoteMessage(final Vote msg);
  void handleCommitMessage(final Commit msg);
  void handleRoundChangeMessage(final RoundChange message);
  void handleSelectLeaderMessage(final SelectLeader message);
  void consumeProposeMessage(final Propose msg);
  void consumeVoteMessage(final Vote msg);
  void consumeCommitMessage(final Commit msg);
  void consumeBlockAnnounceMessage(final BlockAnnounce msg);

  void consumeRoundChangeMessage(final RoundChange message);
  void consumeSelectLeaderMessage(final SelectLeader message);

  boolean checkValidState(int msgCode);
//
//  /**
//   * Handle prepare payload.
//   *
//   * @param prepare the prepare
//   */
//  void handlePreparePayload(Prepare prepare);
//
//  /**
//   * Handle commit payload.
//   *
//   * @param commit the commit
//   */
//  void handleCommitPayload(Commit commit);
//
//  /**
//   * Handle round change payload.
//   *
//   * @param roundChange the round change
//   */
//  void handleRoundChangePayload(RoundChange roundChange);
}
