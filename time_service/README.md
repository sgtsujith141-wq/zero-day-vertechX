# time_service — Owner: Member 1

**Status: not implemented (Phase 2).** Independently operated time-release service. Publishes a
commitment to the 32-byte time factor for T in advance and reveals the factor only when its own
trusted clock reaches T. It holds no trustee shares, centre credentials or ciphertext.
See docs/THREAT_MODEL.md for its trust assumptions.
