# Requirements

Source: official VertechX 14.0 problem statement — *GHOST PAPER: Secure, Resilient and Traceable
Examination Ecosystem for Fair Assessment, Controlled Information Disclosure and Intelligent Leak
Attribution.* IDs are referenced by `docs/TESTING.md` and `tests/requirements_matrix.py`.

## Scale and question bank
| ID | Requirement |
|---|---|
| R01 | 500 examination centres |
| R02 | 100 centres offline at release time |
| R03 | 3,000 questions across 10 topics |
| R04 | 40 setters contributing exactly 75 questions each |

## Paper composition and fairness
| ID | Requirement |
|---|---|
| R05 | 90 unique questions per paper; exactly 9 per topic; 1 mark each |
| R06 | Maximum 6 questions from any one setter per paper |
| R07 | Distinct papers |
| R08 | Rasch P(correct) = 1/(1+exp(−(θ−b))); max expected-score spread 0.5 marks across papers at θ = −1, 0, +1 |
| R09 | Difficulty-balanced papers; controlled setter exposure |
| R10 | (Approved architecture) 1,500 candidates, 3 per centre; blind selection of 1; 500 assignments frozen before distribution; unselected contents never exposed to centre authorities |

## Release security
| ID | Requirement |
|---|---|
| R11 | Five independent release trustees; at least three approvals required |
| R12 | Valid centre credentials required |
| R13 | Time-bound: even all trustees and all centres colluding cannot decrypt before T, under declared trust assumptions |
| R14 | Complete offline release payload ≤ 200 bytes |
| R15 | Secure retrieval during connectivity failure |
| R16 | Token components authenticated (signed preloaded commitments) and bound to exam, centre and selected paper |
| R26 | Established libraries only: AES-256-GCM, X25519, HKDF, Shamir 3-of-5, SHA-256, Ed25519 |
| R27 | Local clock check alone is insufficient; time release depends on an independent secret |

## Integrity and accountability
| ID | Requirement |
|---|---|
| R17 | Verifiable assignment integrity |
| R18 | Trustworthy accountability |
| R25 | Protected answer metadata separated from distributed paper data |

## Leak intelligence
| ID | Requirement |
|---|---|
| R19 | Investigate leaks containing 20–90 questions |
| R20 | Partial and altered leaks; up to 10% word edits |
| R21 | Fabricated items; up to 20% decoys |
| R22 | Setter-memory leaks |
| R23 | Mixed-source leaks from up to three papers |
| R24 | Evidence-based attribution with uncertainty reporting |

## Reporting
| ID | Requirement |
|---|---|
| R28 | Dashboard and compliance report covering every requirement |
