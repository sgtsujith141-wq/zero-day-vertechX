// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title GhostLedger — online integrity anchor for Ghost Paper (Member 1)
/// @notice Stores ONLY 32-byte commitments: frozen assignment Merkle roots, exam commitments,
///         release epochs and audit-checkpoint digests. Never questions, answers, shares, keys,
///         credentials, tokens or personal data. Offline decryption never depends on this contract.
/// @dev A single local chain operated by one party is a demonstration, not independent governance.
contract GhostLedger {
    struct RootRecord {
        bytes32 root;
        bytes32 examCommitment;
        uint64 releaseEpoch;
        uint32 version;
        address anchoredBy;
        uint64 anchoredAt;
    }

    address public immutable owner;
    mapping(address => bool) public anchors;
    mapping(bytes32 => RootRecord) private roots;                         // examKey => record
    mapping(bytes32 => mapping(uint64 => bytes32)) private checkpoints;  // chainKey => seq => digest

    event AnchorAuthorized(address indexed anchor, bool allowed);
    event RootAnchored(bytes32 indexed examKey, bytes32 root, bytes32 examCommitment, uint64 releaseEpoch,
                       uint32 version, address indexed by);
    event CheckpointAnchored(bytes32 indexed chainKey, uint64 indexed sequence, bytes32 digest, address indexed by);
    event VerificationRecorded(bytes32 indexed examKey, bytes32 subject, bool ok, address indexed by);

    error NotOwner();
    error NotAnchor();
    error AlreadyAnchored();
    error ZeroValue();

    constructor() {
        owner = msg.sender;
    }

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    modifier onlyAnchor() {
        if (!anchors[msg.sender]) revert NotAnchor();
        _;
    }

    function setAnchor(address anchor, bool allowed) external onlyOwner {
        anchors[anchor] = allowed;
        emit AnchorAuthorized(anchor, allowed);
    }

    /// @notice Write-once: a frozen root can never be replaced or overwritten.
    function anchorRoot(bytes32 examKey, bytes32 root, bytes32 examCommitment, uint64 releaseEpoch, uint32 version)
        external onlyAnchor
    {
        if (root == bytes32(0) || examKey == bytes32(0)) revert ZeroValue();
        if (roots[examKey].root != bytes32(0)) revert AlreadyAnchored();
        roots[examKey] = RootRecord(root, examCommitment, releaseEpoch, version, msg.sender, uint64(block.timestamp));
        emit RootAnchored(examKey, root, examCommitment, releaseEpoch, version, msg.sender);
    }

    /// @notice Write-once audit checkpoint (chain head digest at a sequence number).
    function anchorCheckpoint(bytes32 chainKey, uint64 sequence, bytes32 digest) external onlyAnchor {
        if (digest == bytes32(0)) revert ZeroValue();
        if (checkpoints[chainKey][sequence] != bytes32(0)) revert AlreadyAnchored();
        checkpoints[chainKey][sequence] = digest;
        emit CheckpointAnchored(chainKey, sequence, digest, msg.sender);
    }

    function recordVerification(bytes32 examKey, bytes32 subject, bool ok) external onlyAnchor {
        emit VerificationRecorded(examKey, subject, ok, msg.sender);
    }

    function getRoot(bytes32 examKey) external view returns (RootRecord memory) {
        return roots[examKey];
    }

    function verifyRoot(bytes32 examKey, bytes32 root) external view returns (bool) {
        return root != bytes32(0) && roots[examKey].root == root;
    }

    function getCheckpoint(bytes32 chainKey, uint64 sequence) external view returns (bytes32) {
        return checkpoints[chainKey][sequence];
    }
}
