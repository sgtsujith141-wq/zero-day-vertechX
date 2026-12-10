"""Examination lifecycle (persistent, explicit transitions).

DRAFT -> GENERATED -> SELECTED -> FROZEN -> DISTRIBUTED -> RELEASE_READY -> RELEASED -> CLOSED

Creation order (no circular dependencies):
  DRAFT        exam + release time T registered; time epoch public key obtained
  GENERATED    papers + bank + fairness report ingested and gated; allocation committed
  SELECTED     superintendent choices + committed fallback resolved
  FROZEN       packages encrypted (need only ReleaseContext + time_pub), shares deposited,
               Merkle leaves bind package hashes, root signed (and anchored if a chain is up)
  DISTRIBUTED  bundles (package + proof + signed root) staged to centres
  RELEASE_READY >= 3 valid trustee signatures over (exam, root, T)
  RELEASED     first token issued (requires time factor => T has passed on the time service)
  CLOSED       no further releases
Packages never reference the root; the root references package hashes; approvals
reference the root. Each artefact depends only on earlier ones.
"""

from __future__ import annotations

from enum import Enum


class ExamState(str, Enum):
    DRAFT = "DRAFT"
    GENERATED = "GENERATED"
    SELECTED = "SELECTED"
    FROZEN = "FROZEN"
    DISTRIBUTED = "DISTRIBUTED"
    RELEASE_READY = "RELEASE_READY"
    RELEASED = "RELEASED"
    CLOSED = "CLOSED"


ORDER = list(ExamState)
TRANSITIONS = {ORDER[i]: ORDER[i + 1] for i in range(len(ORDER) - 1)}


def can_transition(current: ExamState, target: ExamState) -> bool:
    return TRANSITIONS.get(current) == target


def at_least(current: ExamState, minimum: ExamState) -> bool:
    return ORDER.index(current) >= ORDER.index(minimum)


class CentreStatus(str, Enum):
    REGISTERED = "REGISTERED"
    ALLOCATED = "ALLOCATED"
    SELECTED = "SELECTED"
    SELECTED_FALLBACK = "SELECTED_FALLBACK"
    FROZEN = "FROZEN"
    STAGED = "STAGED"
    RELEASED_ONLINE = "RELEASED_ONLINE"
    RELEASED_OFFLINE = "RELEASED_OFFLINE"
