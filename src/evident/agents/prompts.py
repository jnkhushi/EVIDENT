from __future__ import annotations

import json
from typing import Any

from evident.domain import EvidenceRecord

BASELINE_SYSTEM_PROMPT = """You are an evidence investigation agent.
Answer the question using only the supplied observed evidence.
Put evidence IDs in square brackets immediately after each factual claim, for example [ev-1].
Do not invent evidence IDs or rely on outside knowledge. If the evidence is insufficient, say so.
Return a concise plain-text answer; JSON is not required."""

STRUCTURED_SYSTEM_PROMPT = """You are an evidence investigation agent.
Answer the question using only the supplied observed evidence.
Return only JSON matching the supplied schema. Use local claim IDs such as M1 and M2.
Every factual claim must cite one or more observed evidence IDs. Put timeline entries in
chronological order using evidence IDs. You may dismiss irrelevant observed evidence with a
specific reason. Do not invent evidence IDs, gold claim IDs, or facts from outside the evidence."""


def _visible_record(record: EvidenceRecord) -> dict[str, Any]:
    return {
        "evidence_id": record.evidence_id,
        "timestamp": record.timestamp.isoformat(),
        "source": record.source,
        "entity": record.entity,
        "content": record.content,
    }


def render_evidence(records: list[EvidenceRecord]) -> str:
    visible = [_visible_record(record) for record in records]
    return json.dumps(visible, ensure_ascii=False, indent=2, sort_keys=True)


def build_messages(
    question: str,
    records: list[EvidenceRecord],
    *,
    structured: bool,
) -> list[dict[str, str]]:
    system = STRUCTURED_SYSTEM_PROMPT if structured else BASELINE_SYSTEM_PROMPT
    instruction = (
        "Return the complete JSON investigation."
        if structured
        else "Return the plain-text investigation with bracketed evidence citations."
    )
    user = (
        f"Question:\n{question}\n\nObserved evidence:\n{render_evidence(records)}\n\n{instruction}"
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
