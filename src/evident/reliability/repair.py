from __future__ import annotations

from evident.domain import CoverageReport, VerificationReport
from evident.inference.base import ChatMessage


def build_repair_feedback(
    coverage: CoverageReport,
    verification: VerificationReport | None,
    schema_errors: list[str],
) -> str:
    lines = [
        "Revise the complete JSON response using only observed evidence IDs.",
        "Do not invent citations or change the question.",
    ]
    if schema_errors:
        lines.append("Schema errors: " + "; ".join(schema_errors))
    if coverage.missing_evidence_ids:
        lines.append(
            "Account for each missing evidence item by citing it in a relevant claim "
            "or dismissing it with a specific reason: " + ", ".join(coverage.missing_evidence_ids)
        )
    if coverage.missing_claim_ids:
        lines.append(
            f"Add factual claims so all {len(coverage.missing_claim_ids)} missing required "
            "claim areas are supported by observed evidence."
        )
    if verification is not None:
        errors = [issue for issue in verification.issues if issue.severity == "error"]
        if errors:
            lines.append(
                "Verification errors: "
                + "; ".join(f"{issue.code}: {issue.message}" for issue in errors)
            )
    if len(lines) == 2:
        lines.append("No repair is needed.")
    return "\n".join(lines)


def append_repair_messages(
    messages: list[ChatMessage], raw_output: str, feedback: str
) -> list[ChatMessage]:
    return [
        *messages,
        ChatMessage(role="assistant", content=raw_output),
        ChatMessage(role="user", content=feedback),
    ]
