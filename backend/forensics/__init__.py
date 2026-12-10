"""M1 forensic infrastructure for M3 (GhostTrace / GhostBrain). See docs/FORENSIC_INTEGRATION.md.

Import paths:
    backend.forensics.reader       ForensicReader (read-only verified views)
    backend.forensics.models       ReleaseEvidence, AuditSnapshot, ChainVerification, statuses
    backend.forensics.vault        EvidenceVault, Actor, Evidence* errors
    backend.forensics.pdf_intake   extract_pdf_text, PdfLimits, PdfExtraction
    backend.forensics.incidents    IncidentStore
    backend.forensics.integration  ForensicContext, ForensicInputs, EvidencePort, GhostTraceAdapter,
                                   build_forensic_context, load_investigator, load_ghostbrain
"""
