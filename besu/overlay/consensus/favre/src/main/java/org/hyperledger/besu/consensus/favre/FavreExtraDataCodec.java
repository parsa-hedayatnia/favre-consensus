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

import static org.hyperledger.besu.consensus.common.bft.Vote.ADD_BYTE_VALUE;
import static org.hyperledger.besu.consensus.common.bft.Vote.DROP_BYTE_VALUE;

import lombok.Setter;
import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;
import org.apache.tuweni.bytes.Bytes32;
import org.hyperledger.besu.consensus.common.bft.BftExtraData;
import org.hyperledger.besu.consensus.common.bft.BftExtraDataCodec;
import org.hyperledger.besu.consensus.common.bft.Vote;
import org.hyperledger.besu.consensus.common.validator.VoteType;
import org.hyperledger.besu.consensus.favre.bls.Bls;
import org.hyperledger.besu.consensus.favre.statemachine.QuorumCertificate;
import org.hyperledger.besu.crypto.SECPPublicKey;
import org.hyperledger.besu.crypto.SECPSignature;
import org.hyperledger.besu.crypto.SignatureAlgorithmFactory;
import org.hyperledger.besu.datatypes.Address;
import org.hyperledger.besu.ethereum.chain.Blockchain;
import org.hyperledger.besu.ethereum.core.BlockHeader;
import org.hyperledger.besu.ethereum.rlp.BytesValueRLPInput;
import org.hyperledger.besu.ethereum.rlp.BytesValueRLPOutput;
import org.hyperledger.besu.ethereum.rlp.RLPException;
import org.hyperledger.besu.ethereum.rlp.RLPInput;
import org.hyperledger.besu.ethereum.rlp.RLPOutput;

import java.util.*;

import com.google.common.collect.ImmutableBiMap;
import org.apache.tuweni.bytes.Bytes;

/**
 * Represents the data structure stored in the extraData field of the BlockHeader used when
 * operating under an BFT consensus mechanism.
 */

public class FavreExtraDataCodec extends BftExtraDataCodec {
    private static final ImmutableBiMap<VoteType, Byte> voteToValue =
            ImmutableBiMap.of(
                    VoteType.ADD, ADD_BYTE_VALUE,
                    VoteType.DROP, DROP_BYTE_VALUE);
    private static final Logger log = LogManager.getLogger(FavreExtraDataCodec.class);
    private static String ALGORITHM = "ECDSA";


    @Setter
    private static List<SECPPublicKey> publicKeys;
    @Setter
    private static List<Bls.PublicKey> blsPublicKeys;

    @Setter
    private static List<Bls.Signature> pops;

    /**
     * Default constructor.
     */
    public FavreExtraDataCodec() {
    }

    /**
     * Encode from addresses.
     *
     * @param addresses the addresses
     * @return the bytes
     */
    public static Bytes encodeFromAddresses(final Collection<Address> addresses) {
        return new FavreExtraDataCodec()
                .encode(
                        new BftExtraData(
                                Bytes.wrap(new byte[EXTRA_VANITY_LENGTH]),
                                Collections.emptyList(),
                                Optional.empty(),
                                0,
                                addresses));
    }

    public static Bytes encodeFromAddressesAndKeys(final Collection<Address> addresses, Collection<SECPPublicKey> publicKeys,
                                                   Collection<Bls.PublicKey> blsPublicKeys, Collection<Bls.Signature> pops) {
        return new FavreExtraDataCodec()
                .encodeFavreData(
                        new FavreExtraData(
                                Bytes.wrap(new byte[EXTRA_VANITY_LENGTH]),
                                Collections.emptyList(),
                                Optional.empty(),
                                0,
                                addresses,
                                null,
                                publicKeys,
                                blsPublicKeys,
                                pops,
                                null,
                                Bytes32.ZERO
                        ));
    }

//  /**
//   * Create genesis extra data string.
//   *
//   * @param validators the validators
//   * @return the string
//   */
//  public static String createGenesisExtraDataString(final List<Address> validators) {
//    return encodeFromAddresses(validators).toString();
//  }

    @Override
    public BftExtraData decodeRaw(final Bytes input) {
        if (input.isEmpty()) {
            throw new IllegalArgumentException("Invalid Bytes supplied - Bft Extra Data required.");
        }
        return decodeFavreData(input);
//    final RLPInput rlpInput = new BytesValueRLPInput(input, false);
//
//    rlpInput.enterList(); // This accounts for the "root node" which contains BFT data items.
//    final Bytes vanityData = rlpInput.readBytes();
//    final List<Address> validators = rlpInput.readList(Address::readFrom);
//    final Optional<Vote> vote;
//    if (rlpInput.nextIsNull()) {
//      vote = Optional.empty();
//      rlpInput.skipNext();
//    } else {
//      vote = Optional.of(decodeVote(rlpInput));
//    }
//    final int round = rlpInput.readInt();
//    final List<SECPSignature> seals =
//            rlpInput.readList(
//                    rlp -> SignatureAlgorithmFactory.getInstance().decodeSignature(rlp.readBytes()));
//    rlpInput.leaveList();
//
//    return new BftExtraData(vanityData, seals, vote, round, validators);
    }

    public FavreExtraData decodeFavre(final BlockHeader blockHeader) {
        log.debug("decoding favre block header");
        final Object inputExtraData = blockHeader.getParsedExtraData();
        if (inputExtraData instanceof FavreExtraData) {
            return (FavreExtraData) inputExtraData;
        }
        log.warn(
                "Expected a BftExtraData instance but got {}. Reparsing required.",
                inputExtraData != null ? inputExtraData.getClass().getName() : "null");
        return decodeFavreData(blockHeader.getExtraData());
    }


    @Override
    protected Bytes encode(final BftExtraData bftExtraData, final EncodingType encodingType) {
        if (bftExtraData instanceof FavreExtraData posExtraData) {
            log.debug("encoding posExtraData");
            return encodeFavreData(posExtraData);
        }
        log.debug("encoding BftExtraData");
        final BytesValueRLPOutput encoder = new BytesValueRLPOutput();
        encoder.startList();
        encoder.writeBytes(bftExtraData.getVanityData());
        encoder.writeList(bftExtraData.getValidators(), (validator, rlp) -> rlp.writeBytes(validator));

        encoder.writeList(publicKeys, (publicKey, rlp) -> rlp.writeBytes(publicKey.getEncodedBytes()));
        encoder.writeList(blsPublicKeys, (BlsPublicKey, rlp) -> rlp.writeBytes(Bytes.wrap(BlsPublicKey.toBytesCompressed())));

        encoder.writeList(pops, (pops, rlp) -> rlp.writeBytes(Bytes.wrap(pops.toBytesCompressed())));
        if (bftExtraData.getVote().isPresent()) {
            encodeVote(encoder, bftExtraData.getVote().get());
        } else {
            encoder.writeNull();
        }

        if (encodingType != EncodingType.EXCLUDE_COMMIT_SEALS_AND_ROUND_NUMBER) {
            encoder.writeInt(bftExtraData.getRound());
            if (encodingType != EncodingType.EXCLUDE_COMMIT_SEALS) {
                encoder.writeList(
                        bftExtraData.getSeals(), (committer, rlp) -> rlp.writeBytes(committer.encodedBytes()));
            }
        }
        encoder.writeNull();


        encoder.endList();

        return encoder.encoded();
    }

    private void encodeVote(final RLPOutput rlpOutput, final Vote vote) {
        final VoteType voteType = vote.isAuth() ? VoteType.ADD : VoteType.DROP;
        rlpOutput.startList();
        rlpOutput.writeBytes(vote.getRecipient());
        rlpOutput.writeByte(voteToValue.get(voteType));
        rlpOutput.endList();
    }

    private Vote decodeVote(final RLPInput rlpInput) {
        rlpInput.enterList();
        final Address recipient = Address.readFrom(rlpInput);
        final VoteType vote = voteToValue.inverse().get(rlpInput.readByte());
        if (vote == null) {
            throw new RLPException("Vote field was of an incorrect binary value.");
        }
        rlpInput.leaveList();

        return new Vote(recipient, vote);
    }

    public Bytes encodeFavreData(final FavreExtraData posExtraData) {
        final BytesValueRLPOutput encoder = new BytesValueRLPOutput();
        encoder.startList();
        encoder.writeBytes(posExtraData.getVanityData());
        encoder.writeList(posExtraData.getValidators(), (validator, rlp) -> rlp.writeBytes(validator));
//    log.debug("posExtraData.getValidators(){}",posExtraData.getValidators());
        encoder.writeList(posExtraData.getPublicKeys(), (publicKey, rlp) -> rlp.writeBytes(publicKey.getEncodedBytes()));
//    log.debug("posExtraData.getPublicKeys(){}",posExtraData.getPublicKeys());
        encoder.writeList(posExtraData.getBlsPublicKeys(), (BlsPublicKey, rlp) -> rlp.writeBytes(Bytes.wrap(BlsPublicKey.toBytesCompressed())));
//    log.debug("posExtraData.getBlsPublicKeys(){}",posExtraData.getBlsPublicKeys());

        encoder.writeList(posExtraData.getPops(), (pop, rlp) ->
                rlp.writeBytes(Bytes.wrap(pop.toBytesCompressed())));


        if (posExtraData.getVote().isPresent()) {
            encodeVote(encoder, posExtraData.getVote().get());
        } else {
            encoder.writeNull();
        }

        encoder.writeInt(posExtraData.getRound());
        encoder.writeList(
                posExtraData.getSeals(),
                (committer, rlp) -> rlp.writeBytes(committer.encodedBytes())
        );

        // Handle null proposer (genesis case)
        if (posExtraData.getProposer() != null) {
            encoder.writeBytes(Bytes.fromHexString(posExtraData.getProposer().toHexString()));
        } else {
            encoder.writeNull(); // Genesis block marker
        }

        if (posExtraData.getQuorumCertificate() != null) {
            posExtraData.getQuorumCertificate().writeTo(encoder);
        } else {
            encoder.writeNull(); // Genesis block marker
        }

        if (posExtraData.getSeed() != Bytes32.ZERO && posExtraData.getSeed() != null) {
            encoder.writeBytes(posExtraData.getSeed());
        } else {
            encoder.writeNull(); // Genesis block marker
        }
        encoder.endList();
//    try {
//        FavreExtraData extraData=decodeFavreData(encoder.encoded());
//        log.debug("success");
//    }catch (RLPException e) {
//        throw new RLPException(e.getMessage());
//    }
        return encoder.encoded();
    }

    public FavreExtraData decodeFavreData(final Bytes input) {
        if (input == null || input.isEmpty()) {
            throw new IllegalArgumentException("Invalid Bytes supplied - Favre Extra Data required.");
        }

        final RLPInput rlpInput = new BytesValueRLPInput(input, false);
        rlpInput.enterList();

        // 1. vanity
        final Bytes vanityData = rlpInput.readBytes();

        // 2. validators list (may be empty list)
        final List<Address> validators = rlpInput.readList(Address::readFrom);
        final List<SECPPublicKey> publickeys;
        if (rlpInput.isEndOfCurrentList()) {
            publickeys = List.of();
            log.debug(" public key empty");
        } else {
            if (!rlpInput.nextIsNull()) {
                log.debug("validators{}", validators.size());
                publickeys = rlpInput.readList(rlpIn -> {

                    Bytes publicKeyByte = rlpIn.readBytes();
                    return SECPPublicKey.create(publicKeyByte, ALGORITHM);
                });

                log.debug("public keys{}", publickeys.size());
            } else {
                rlpInput.skipNext();
                publickeys = List.of();
                log.debug(" public key skipped");
            }
        }

        final List<Bls.PublicKey> blsPublickeys;
        if (rlpInput.isEndOfCurrentList()) {
            blsPublickeys = List.of();
            log.debug("blsPublic key empty");
        } else {
            if (!rlpInput.nextIsNull()) {
                blsPublickeys = rlpInput.readList(rlpIn ->
                        Bls.publicKeyFromBytes(rlpIn.readBytes().toArray(), true)
                );
                log.debug("blsPublic keys{}", blsPublickeys.size());
            } else {
                rlpInput.skipNext();
                blsPublickeys = List.of();
                log.debug("blsPublic key skipped");
            }
        }

        final List<Bls.Signature> pops;
        if (rlpInput.isEndOfCurrentList()) {
            pops = List.of();
            log.debug("pops empty");
        } else {
            if (!rlpInput.nextIsNull()) {
                pops = rlpInput.readList(rlpIn ->
                        Bls.signatureFromBytes(rlpIn.readBytes().toArray(), true)
                );
                log.debug("pops{}", pops.size());
            } else {
                rlpInput.skipNext();
                pops = List.of();
                log.debug("pops skipped");
            }
        }


        // 3. optional vote (either null or a Vote list structure)
        final Optional<Vote> vote;
        if (rlpInput.isEndOfCurrentList()) {
            // defensive: nothing more in list (shouldn't happen if encoder wrote round/seals)
            vote = Optional.empty();
            // we'll let following reads fail with informative logs if structure is wrong
        } else if (rlpInput.nextIsNull()) {
            rlpInput.skipNext();
            vote = Optional.empty();
        } else {
            // next element should be the Vote list
            vote = Optional.of(decodeVote(rlpInput));
        }

        // 4. round (int) — must exist according to encoder
        if (rlpInput.isEndOfCurrentList()) {
            throw new RLPException("FavreExtraData missing round number");
        }
        final int round = rlpInput.readInt();

        // 5. seals list
        final List<SECPSignature> seals =
                rlpInput.readList(rlp -> SignatureAlgorithmFactory.getInstance().decodeSignature(rlp.readBytes()));

        // 6. optional proposer (nullable, present if encoder wrote it)
        Address proposer = null;
        QuorumCertificate quorumCertificate = null;
        Bytes32 seed = null;
        if (!rlpInput.isEndOfCurrentList()) {
            if (rlpInput.nextIsNull()) {
                rlpInput.skipNext();
            } else {
                final Bytes addressBytes = rlpInput.readBytes();
                // prefer Address.wrap if available; otherwise use fromHexString
                // Address.wrap(Address) exists in newer Besu versions; use accordingly.
                proposer = Address.fromHexString(addressBytes.toHexString());
            }
        }
        if (!rlpInput.isEndOfCurrentList()) {
            if (rlpInput.nextIsNull()) {
                rlpInput.skipNext();
            } else {
                quorumCertificate = QuorumCertificate.readFrom(rlpInput);
            }
        }
        if (!rlpInput.isEndOfCurrentList()) {
            if (rlpInput.nextIsNull()) {
                rlpInput.skipNext();
            } else {
                seed = Bytes32.wrap(rlpInput.readBytes());
            }
        }

        rlpInput.leaveList();
        // Optional: log debug data to help find encoder/decoder mismatches
        log.debug(
                "Decoded FavreExtraData: vanityLen={}, validators={}, votePresent={}, round={}, seals={}, proposer={}",
                vanityData.size(),
                validators.size(),
                vote.isPresent(),
                round,
                seals.size(),
                proposer
        );

        return new FavreExtraData(vanityData, seals, vote, round, validators, proposer, publickeys, blsPublickeys, pops, quorumCertificate, seed);
    }

}
