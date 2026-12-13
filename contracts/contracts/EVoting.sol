// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title EVoting
 * @notice VoteVault verifiable e-voting smart contract (Hardhat local chain 31337).
 *         Enforces on-chain election timers, EIP-712 authority vouchers bound to
 *         voterCommitment + wallet + ciphertextHash, nullifier double-vote protection,
 *         and immutable post-expiry result publishing.
 */
contract EVoting {
    enum ElectionState {
        Created,
        Open,
        Closed,
        Tallied
    }

    struct Position {
        string name;
        string[] candidates;
        bool exists;
        bool tallied;
        bytes32 tallyHash;
        uint256[] finalCounts;
    }

    struct Election {
        string title;
        ElectionState state;
        uint256 positionCount;
        bytes32 lastRecordHash;
        uint256 totalVotes;
        uint256 startTime;
        uint256 endTime;
        bytes32 tallyHash;
        uint256 winnerId;
        bool isTie;
        bool resultPublished;
        bool exists;
    }

    struct VoteReceipt {
        bool exists;
        uint256 positionId;
        bytes32 ciphertextHash;
        string offchainPointer;
        bytes32 recordHash;
        uint256 timestamp;
    }

    struct VoteVoucher {
        bytes32 voterCommitment;
        uint256 electionId;
        uint256 positionId;
        address wallet;
        bytes32 ciphertextHash;
        bytes32 nonce;
        uint256 expiry;
    }

    bytes32 private constant EIP712_DOMAIN_TYPEHASH = keccak256(
        "EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
    );
    bytes32 public constant VOTE_VOUCHER_TYPEHASH = keccak256(
        "VoteVoucher(bytes32 voterCommitment,uint256 electionId,uint256 positionId,address wallet,bytes32 ciphertextHash,bytes32 nonce,uint256 expiry)"
    );

    address public immutable electoralAuthority;
    address public authoritySigner;
    uint256 public electionCount;

    mapping(uint256 => Election) public elections;
    mapping(uint256 => mapping(uint256 => Position)) private positions;
    mapping(uint256 => mapping(bytes32 => bool)) public registeredVoters;
    mapping(uint256 => mapping(uint256 => mapping(bytes32 => bool))) public usedNullifiers;
    mapping(bytes32 => bool) public usedVoucherNonces;
    mapping(uint256 => mapping(bytes32 => VoteReceipt)) private receipts;

    event ElectionCreated(uint256 indexed electionId, string title);
    event PositionAdded(uint256 indexed electionId, uint256 indexed positionId, string name);
    event CandidateAdded(uint256 indexed electionId, uint256 indexed positionId, uint256 candidateIndex, string name);
    event VoterRegistered(uint256 indexed electionId, bytes32 indexed voterCommitment);
    event VotingOpened(uint256 indexed electionId, uint256 startTime, uint256 endTime);
    event VotingClosed(uint256 indexed electionId);
    event AuthoritySignerUpdated(address indexed previousSigner, address indexed newSigner);
    event VoteCast(
        uint256 indexed electionId,
        uint256 indexed positionId,
        bytes32 indexed nullifierHash,
        bytes32 ciphertextHash,
        string offchainPointer,
        bytes32 recordHash,
        bytes32 receiptCode
    );
    event TallyPublished(
        uint256 indexed electionId,
        uint256 indexed positionId,
        bytes32 tallyHash,
        uint256[] candidateCounts
    );
    event ResultPublished(
        uint256 indexed electionId,
        bytes32 tallyHash,
        uint256 winnerId,
        bool isTie
    );

    error OnlyElectoralAuthority();
    error NotAuthorized();
    error VoucherExpired();
    error AlreadyVoted();
    error ElectionClosed();
    error InvalidSignature();
    error WrongSender();
    error ResultAlreadyPublished();
    error ElectionNotFound();
    error PositionNotFound();
    error InvalidElectionState(ElectionState expected, ElectionState actual);
    error VoterNotRegistered();
    error VoterAlreadyRegistered();
    error InvalidCandidateCount();
    error EmptyInput();

    modifier onlyEA() {
        if (msg.sender != electoralAuthority) revert OnlyElectoralAuthority();
        _;
    }

    modifier electionExists(uint256 electionId) {
        if (!elections[electionId].exists) revert ElectionNotFound();
        _;
    }

    constructor() {
        electoralAuthority = msg.sender;
        authoritySigner = msg.sender;
    }

    function setAuthoritySigner(address newSigner) external onlyEA {
        if (newSigner == address(0)) revert EmptyInput();
        emit AuthoritySignerUpdated(authoritySigner, newSigner);
        authoritySigner = newSigner;
    }

    function domainSeparator() public view returns (bytes32) {
        return keccak256(
            abi.encode(
                EIP712_DOMAIN_TYPEHASH,
                keccak256(bytes("VoteVault")),
                keccak256(bytes("1")),
                block.chainid,
                address(this)
            )
        );
    }

    function _recoverVoucherSigner(VoteVoucher calldata voucher, bytes calldata signature)
        internal
        view
        returns (address)
    {
        if (signature.length != 65) revert InvalidSignature();
        bytes32 r;
        bytes32 s;
        uint8 v;
        assembly {
            r := calldataload(signature.offset)
            s := calldataload(add(signature.offset, 32))
            v := byte(0, calldataload(add(signature.offset, 64)))
        }
        if (v < 27) v += 27;
        if (v != 27 && v != 28) revert InvalidSignature();
        if (uint256(s) > 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0) {
            revert InvalidSignature();
        }
        bytes32 structHash = keccak256(
            abi.encode(
                VOTE_VOUCHER_TYPEHASH,
                voucher.voterCommitment,
                voucher.electionId,
                voucher.positionId,
                voucher.wallet,
                voucher.ciphertextHash,
                voucher.nonce,
                voucher.expiry
            )
        );
        bytes32 digest = keccak256(abi.encodePacked("\x19\x01", domainSeparator(), structHash));
        address recovered = ecrecover(digest, v, r, s);
        if (recovered == address(0)) revert InvalidSignature();
        return recovered;
    }

    function createElection(string calldata title) external onlyEA returns (uint256 electionId) {
        if (bytes(title).length == 0) revert EmptyInput();
        electionId = ++electionCount;
        elections[electionId] = Election({
            title: title,
            state: ElectionState.Created,
            positionCount: 0,
            lastRecordHash: keccak256(abi.encodePacked("GENESIS", electionId, block.chainid)),
            totalVotes: 0,
            startTime: 0,
            endTime: 0,
            tallyHash: bytes32(0),
            winnerId: 0,
            isTie: false,
            resultPublished: false,
            exists: true
        });
        emit ElectionCreated(electionId, title);
    }

    function addPosition(uint256 electionId, string calldata name)
        external
        onlyEA
        electionExists(electionId)
        returns (uint256 positionId)
    {
        Election storage e = elections[electionId];
        if (e.state != ElectionState.Created) {
            revert InvalidElectionState(ElectionState.Created, e.state);
        }
        if (bytes(name).length == 0) revert EmptyInput();

        positionId = ++e.positionCount;
        Position storage p = positions[electionId][positionId];
        p.name = name;
        p.exists = true;

        emit PositionAdded(electionId, positionId, name);
    }

    function addCandidate(uint256 electionId, uint256 positionId, string calldata name)
        external
        onlyEA
        electionExists(electionId)
    {
        Election storage e = elections[electionId];
        if (e.state != ElectionState.Created) {
            revert InvalidElectionState(ElectionState.Created, e.state);
        }
        Position storage p = positions[electionId][positionId];
        if (!p.exists) revert PositionNotFound();
        if (bytes(name).length == 0) revert EmptyInput();

        uint256 idx = p.candidates.length;
        p.candidates.push(name);
        emit CandidateAdded(electionId, positionId, idx, name);
    }

    function registerVoter(uint256 electionId, bytes32 voterCommitment)
        external
        onlyEA
        electionExists(electionId)
    {
        if (voterCommitment == bytes32(0)) revert EmptyInput();
        if (registeredVoters[electionId][voterCommitment]) revert VoterAlreadyRegistered();
        registeredVoters[electionId][voterCommitment] = true;
        emit VoterRegistered(electionId, voterCommitment);
    }

    function registerVotersBatch(uint256 electionId, bytes32[] calldata commitments)
        external
        onlyEA
        electionExists(electionId)
    {
        for (uint256 i = 0; i < commitments.length; i++) {
            bytes32 c = commitments[i];
            if (c != bytes32(0) && !registeredVoters[electionId][c]) {
                registeredVoters[electionId][c] = true;
                emit VoterRegistered(electionId, c);
            }
        }
    }

    function openVoting(uint256 electionId, uint256 durationSeconds) external onlyEA electionExists(electionId) {
        Election storage e = elections[electionId];
        if (e.state != ElectionState.Created) {
            revert InvalidElectionState(ElectionState.Created, e.state);
        }
        if (durationSeconds == 0) revert EmptyInput();
        e.state = ElectionState.Open;
        e.startTime = block.timestamp;
        e.endTime = block.timestamp + durationSeconds;
        emit VotingOpened(electionId, e.startTime, e.endTime);
    }

    function closeVoting(uint256 electionId) external onlyEA electionExists(electionId) {
        Election storage e = elections[electionId];
        if (e.state != ElectionState.Open) {
            revert InvalidElectionState(ElectionState.Open, e.state);
        }
        e.state = ElectionState.Closed;
        emit VotingClosed(electionId);
    }

    function castVote(
        bytes32 ciphertextHash,
        string calldata offchainPointer,
        VoteVoucher calldata voucher,
        bytes calldata signature
    ) external electionExists(voucher.electionId) returns (bytes32 receiptCode) {
        if (msg.sender == electoralAuthority) revert NotAuthorized();
        if (_recoverVoucherSigner(voucher, signature) != authoritySigner) revert InvalidSignature();
        if (msg.sender != voucher.wallet) revert WrongSender();
        if (ciphertextHash == bytes32(0) || ciphertextHash != voucher.ciphertextHash) revert InvalidSignature();
        if (block.timestamp > voucher.expiry) revert VoucherExpired();

        Election storage e = elections[voucher.electionId];
        if (e.state != ElectionState.Open || block.timestamp < e.startTime || block.timestamp > e.endTime) {
            revert ElectionClosed();
        }
        if (!positions[voucher.electionId][voucher.positionId].exists) revert PositionNotFound();
        if (voucher.voterCommitment == bytes32(0) || !registeredVoters[voucher.electionId][voucher.voterCommitment]) {
            revert NotAuthorized();
        }
        if (voucher.nonce == bytes32(0)) revert EmptyInput();

        bytes32 nullifierHash = keccak256(
            abi.encodePacked(voucher.voterCommitment, voucher.electionId, voucher.positionId)
        );
        if (usedVoucherNonces[voucher.nonce] || usedNullifiers[voucher.electionId][voucher.positionId][nullifierHash]) {
            revert AlreadyVoted();
        }

        usedVoucherNonces[voucher.nonce] = true;
        usedNullifiers[voucher.electionId][voucher.positionId][nullifierHash] = true;

        bytes32 newRecordHash = keccak256(
            abi.encodePacked(
                e.lastRecordHash,
                voucher.electionId,
                voucher.positionId,
                nullifierHash,
                ciphertextHash,
                block.timestamp
            )
        );
        e.lastRecordHash = newRecordHash;
        e.totalVotes += 1;

        receiptCode = keccak256(
            abi.encodePacked(newRecordHash, nullifierHash, msg.sender, block.number)
        );

        receipts[voucher.electionId][receiptCode] = VoteReceipt({
            exists: true,
            positionId: voucher.positionId,
            ciphertextHash: ciphertextHash,
            offchainPointer: offchainPointer,
            recordHash: newRecordHash,
            timestamp: block.timestamp
        });

        emit VoteCast(
            voucher.electionId,
            voucher.positionId,
            nullifierHash,
            ciphertextHash,
            offchainPointer,
            newRecordHash,
            receiptCode
        );
    }

    function publishResult(
        uint256 electionId,
        bytes32 tallyHash,
        uint256 winnerId,
        bool isTie
    ) external electionExists(electionId) {
        if (msg.sender != authoritySigner) revert NotAuthorized();
        Election storage e = elections[electionId];
        if (e.resultPublished) revert ResultAlreadyPublished();
        if (e.state == ElectionState.Created) revert ElectionClosed();
        if (e.state == ElectionState.Open && block.timestamp <= e.endTime) revert ElectionClosed();
        if (tallyHash == bytes32(0)) revert EmptyInput();

        e.tallyHash = tallyHash;
        e.winnerId = winnerId;
        e.isTie = isTie;
        e.resultPublished = true;
        e.state = ElectionState.Tallied;

        emit ResultPublished(electionId, tallyHash, winnerId, isTie);
    }

    function publishTally(
        uint256 electionId,
        uint256 positionId,
        bytes32 tallyHash,
        uint256[] calldata candidateCounts
    ) external onlyEA electionExists(electionId) {
        Election storage e = elections[electionId];
        if (e.state != ElectionState.Closed && e.state != ElectionState.Tallied) {
            revert InvalidElectionState(ElectionState.Closed, e.state);
        }
        Position storage p = positions[electionId][positionId];
        if (!p.exists) revert PositionNotFound();
        if (candidateCounts.length != p.candidates.length) revert InvalidCandidateCount();

        p.tallied = true;
        p.tallyHash = tallyHash;
        p.finalCounts = candidateCounts;
        e.state = ElectionState.Tallied;

        emit TallyPublished(electionId, positionId, tallyHash, candidateCounts);
    }

    function verifyReceipt(uint256 electionId, bytes32 receiptCode)
        external
        view
        electionExists(electionId)
        returns (
            bool exists,
            uint256 positionId,
            bytes32 ciphertextHash,
            string memory offchainPointer,
            bytes32 recordHash,
            uint256 timestamp
        )
    {
        VoteReceipt storage r = receipts[electionId][receiptCode];
        return (r.exists, r.positionId, r.ciphertextHash, r.offchainPointer, r.recordHash, r.timestamp);
    }

    function getPosition(uint256 electionId, uint256 positionId)
        external
        view
        electionExists(electionId)
        returns (
            string memory name,
            string[] memory candidates,
            bool tallied,
            bytes32 tallyHash,
            uint256[] memory finalCounts
        )
    {
        Position storage p = positions[electionId][positionId];
        if (!p.exists) revert PositionNotFound();
        return (p.name, p.candidates, p.tallied, p.tallyHash, p.finalCounts);
    }
}
