"""Shared primitives for all Ghost Paper contracts.

Owner: Member 1. Changing anything here is a contract change: bump
SCHEMA_VERSION, regenerate JSON schemas and fixtures, and log it in
docs/DECISIONS.md.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0.0"
SchemaVersion = Literal["1.0.0"]

# ---- Problem-statement constants (single source of truth) ----
NUM_CENTRES = 500
NUM_OFFLINE_CENTRES = 100
NUM_TOPICS = 10
NUM_SETTERS = 40
QUESTIONS_PER_SETTER = 75
NUM_QUESTIONS = NUM_SETTERS * QUESTIONS_PER_SETTER  # 3000
QUESTIONS_PER_PAPER = 90
QUESTIONS_PER_TOPIC_PER_PAPER = 9
MAX_QUESTIONS_PER_SETTER_PER_PAPER = 6
CANDIDATES_PER_CENTRE = 3
NUM_CANDIDATE_PAPERS = NUM_CENTRES * CANDIDATES_PER_CENTRE  # 1500
ABILITY_LEVELS = (-1.0, 0.0, 1.0)
MAX_EXPECTED_SCORE_SPREAD = 0.5
NUM_TRUSTEES = 5
TRUSTEE_THRESHOLD = 3
MAX_OFFLINE_PAYLOAD_BYTES = 200
LEAK_MIN_ITEMS = 20
LEAK_MAX_ITEMS = 90
LEAK_MAX_SOURCE_PAPERS = 3
LEAK_MAX_WORD_EDIT_FRACTION = 0.10
LEAK_MAX_DECOY_FRACTION = 0.20

# ---- Identifier formats (synthetic, zero-padded) ----
ExamId = Annotated[str, Field(pattern=r"^EX-[A-Z0-9]{2,12}$", examples=["EX-DEMO2026"])]
TopicId = Annotated[str, Field(pattern=r"^T(0[1-9]|10)$", examples=["T01"])]
SetterId = Annotated[str, Field(pattern=r"^S(0[1-9]|[1-3][0-9]|40)$", examples=["S01"])]
QuestionId = Annotated[str, Field(pattern=r"^Q[0-9]{4}$", examples=["Q0001"])]
PaperId = Annotated[str, Field(pattern=r"^P[0-9]{4}$", examples=["P0001"])]
CentreId = Annotated[str, Field(pattern=r"^C[0-9]{3}$", examples=["C001"])]
TrusteeId = Annotated[int, Field(ge=1, le=NUM_TRUSTEES)]
Sha256Hex = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Base64Str = Annotated[str, Field(pattern=r"^[A-Za-z0-9+/]*={0,2}$")]
UtcTimestamp = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$",
                                     examples=["2026-12-10T09:00:00Z"])]


class ContractModel(BaseModel):
    """Base for every shared contract: strict, versioned, no unknown fields."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=False)

    schema_version: SchemaVersion = SCHEMA_VERSION
