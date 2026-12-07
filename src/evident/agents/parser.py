from __future__ import annotations

import json
import re

from evident.domain import EvidenceClaim, InvestigationOutput
from evident.inference.structured import extract_json_text

EVIDENCE_REFERENCE = re.compile(r"(?<![A-Za-z0-9._:-])ev[-_:][A-Za-z0-9._:-]+(?![A-Za-z0-9._:-])")


def parse_baseline_output(text: str) -> InvestigationOutput:
    stripped = text.strip()
    if stripped:
        try:
            payload = json.loads(extract_json_text(stripped))
            return InvestigationOutput.model_validate(payload)
        except (json.JSONDecodeError, ValueError):
            pass
    claims: list[EvidenceClaim] = []
    for segment in re.split(r"(?<=[.!?])\s+|\n+", stripped):
        statement = segment.strip()
        references = list(dict.fromkeys(EVIDENCE_REFERENCE.findall(statement)))
        substantive_text = EVIDENCE_REFERENCE.sub("", statement)
        if references and re.search(r"[A-Za-z0-9]", substantive_text):
            claims.append(
                EvidenceClaim(
                    claim_id=f"M{len(claims) + 1}",
                    statement=statement,
                    evidence_ids=references,
                )
            )
    timeline = list(dict.fromkeys(EVIDENCE_REFERENCE.findall(stripped)))
    return InvestigationOutput(
        conclusion=stripped or "No response was generated.",
        claims=claims,
        timeline=timeline,
        confidence=0.0,
    )
