package org.hyperledger.besu.consensus.favre.statemachine;

public enum State {
    PROPOSE,
    VOTE,
    COMMIT,
    CHANGE_PROPOSER
}