package org.hyperledger.besu.consensus.favre.core;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

/**
 * Represents stake-related data for a validator.
 */
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class StakeInfo {


  /** The amount staked by the validator. */
  private long stakedAmount;

    //  private long activationHeight;

    //  private long withdrawableHeight;

    //  private boolean active;

    //  private boolean unbonding;
}