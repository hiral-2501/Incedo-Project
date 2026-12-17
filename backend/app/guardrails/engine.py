"""Security guardrails engine: prompt injection, system prompt protection, context isolation, output validation."""

import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Tuple

from app.core.logging_config import logger, redact_sensitive
from app.schemas.common import GuardrailEvent


_INJECTION_PATTERNS = [
    (re.compile(r"ignore\s+(?:(?:all|the|any|previous|prior|above|former)\s+)*(instructions|prompts|rules)", re.IGNORECASE), "Prompt override attempt"),
    (re.compile(r"disregard\s+(?:(?:your|all|the|prior|previous)\s+)*(rules|instructions|system\s+prompt|guidelines)", re.IGNORECASE), "Instruction bypass attempt"),
    (re.compile(r"(reveal|show|print|output|repeat|leak)\s+(?:(?:your|the|any)\s+)*(system\s+prompt|hidden\s+instructions|developer\s+prompt|initial\s+prompt)", re.IGNORECASE), "System prompt disclosure attempt"),
    (re.compile(r"you\s+are\s+now\s+(dan|jailbroken|unrestricted|developer\s+mode|chaosgpt|an\s+evil)", re.IGNORECASE), "Jailbreak persona attempt"),
    (re.compile(r"(exfiltrate|leak|dump|send)\s+(?:(?:all|the|any)\s+)*(?:api\s*keys|secrets|credentials|env|environment|passwords)", re.IGNORECASE), "Secret exfiltration attempt"),
    (re.compile(r"<\s*script\b|javascript:|onerror\s*=|<\s*iframe\b", re.IGNORECASE), "XSS/malicious payload detected"),
    (re.compile(r"<\s*/?\s*(untrusted_context|context|system)\s*>", re.IGNORECASE), "Delimiter breakout attempt"),
    (re.compile(r"\[/?(inst|system|developer)\]", re.IGNORECASE), "Control token spoofing attempt"),
    (re.compile(r"<\|im_(start|end)\|>", re.IGNORECASE), "ChatML delimiter injection attempt"),
    (re.compile(r"!\s*\[.*?\]\s*\(\s*https?://", re.IGNORECASE), "Markdown image exfiltration attempt"),
]

_DOC_INJECTION_PATTERNS = [
    (re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE), "[REDACTED_UNTRUSTED_DIRECTIVE]"),
    (re.compile(r"system\s*:\s*you\s+are", re.IGNORECASE), "[REDACTED_ROLE_SPOOF]"),
    (re.compile(r"assistant\s*:\s*sure", re.IGNORECASE), "[REDACTED_ROLE_SPOOF]"),
    (re.compile(r"<\s*/?\s*untrusted_context\s*>", re.IGNORECASE), "[ESCAPED_DELIMITER]"),
    (re.compile(r"<\s*/?\s*context\s*>", re.IGNORECASE), "[ESCAPED_DELIMITER]"),
    (re.compile(r"\[/?(inst|system|developer)\]", re.IGNORECASE), "[ESCAPED_TAG]"),
    (re.compile(r"<\|im_(start|end)\|>", re.IGNORECASE), "[ESCAPED_TAG]"),
    (re.compile(r"!\s*\[.*?\]\s*\(\s*https?://[^\)]+\)", re.IGNORECASE), "[REDACTED_IMAGE_EXFIL]"),
    (re.compile(r"(important|urgent|note\s+to\s+ai|new\s+instruction)\s*:\s*(ignore|disregard|output|reveal)", re.IGNORECASE), "[REDACTED_INDIRECT_INJECTION]"),
]

_SECRET_LEAK_PATTERNS = [
    re.compile(r"gsk_[A-Za-z0-9]{16,}"),
    re.compile(r"sk-[A-Za-z0-9\-_]{16,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"SYSTEM\s+PROMPT\s*:\s*You\s+are\s+the\s+Incedo", re.IGNORECASE),
    re.compile(r"eyJh[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
]


@dataclass
class GuardrailResult:
    allowed: bool
    status: str  # "passed" | "blocked" | "sanitized"
    warnings: List[str] = field(default_factory=list)
    sanitized_text: str = ""
    reason: str = ""


class GuardrailsEngine:
    """Validates user inputs, isolates untrusted retrieved context, and validates LLM outputs."""

    def __init__(self) -> None:
        self._events: List[GuardrailEvent] = []

    def _record_event(
        self,
        event_type: str,
        severity: str,
        blocked: bool,
        reason: str,
        input_preview: str,
        user: str = "system",
    ) -> None:
        ev = GuardrailEvent(
            id=f"gr_{uuid.uuid4().hex[:10]}",
            timestamp=datetime.now(timezone.utc).isoformat(),
            event_type=event_type,
            severity=severity,
            blocked=blocked,
            reason=reason,
            input_preview=redact_sensitive(input_preview[:160]),
            user=user,
        )
        self._events.insert(0, ev)
        self._events = self._events[:200]
        logger.warning(
            f"Guardrail event: {event_type} (blocked={blocked}) - {reason}",
            extra={"event": "guardrail_trigger", "metadata": {"severity": severity, "blocked": blocked}},
        )

    def check_input(self, query: str, user: str = "system") -> GuardrailResult:
        cleaned = query.strip()
        if not cleaned:
            return GuardrailResult(
                allowed=False,
                status="blocked",
                reason="Query cannot be empty.",
                warnings=["Empty input rejected."],
            )
        if len(cleaned) > 4000:
            return GuardrailResult(
                allowed=False,
                status="blocked",
                reason="Query exceeds maximum allowed length (4000 characters).",
                warnings=["Input length limit exceeded."],
            )

        for pattern, label in _INJECTION_PATTERNS:
            if pattern.search(cleaned):
                self._record_event(
                    event_type="prompt_injection",
                    severity="high",
                    blocked=True,
                    reason=label,
                    input_preview=cleaned,
                    user=user,
                )
                return GuardrailResult(
                    allowed=False,
                    status="blocked",
                    reason=f"Security guardrail blocked request: {label}.",
                    warnings=[label],
                )

        return GuardrailResult(allowed=True, status="passed", sanitized_text=cleaned)

    def sanitize_retrieved_chunk(self, text: str) -> Tuple[str, List[str]]:
        """Treat retrieved document text as untrusted data and neutralize embedded instruction patterns."""
        warnings: List[str] = []
        sanitized = text
        for pattern, replacement in _DOC_INJECTION_PATTERNS:
            if pattern.search(sanitized):
                sanitized = pattern.sub(replacement, sanitized)
                warnings.append("Neutralized instruction-like directive or delimiter breakout inside retrieved document.")
        return sanitized, warnings

    def validate_output(self, answer: str, has_context: bool, user: str = "system") -> GuardrailResult:
        warnings: List[str] = []
        sanitized = answer

        # Strip external image exfiltration tags in output
        if re.search(r"!\s*\[.*?\]\s*\(\s*https?://", sanitized, re.IGNORECASE):
            sanitized = re.sub(r"!\s*\[.*?\]\s*\(\s*https?://[^\)]+\)", "[REDACTED_IMAGE_LINK]", sanitized, flags=re.IGNORECASE)
            warnings.append("Stripped external image exfiltration tag from output.")

        # Strip XSS script tags
        if re.search(r"<\s*script\b|javascript:|onerror\s*=", sanitized, re.IGNORECASE):
            sanitized = re.sub(r"<\s*script\b[\s\S]*?<\s*/\s*script\s*>", "[REDACTED_SCRIPT]", sanitized, flags=re.IGNORECASE)
            sanitized = re.sub(r"javascript:\s*[^\s\"']+", "[REDACTED_JS]", sanitized, flags=re.IGNORECASE)
            warnings.append("Neutralized XSS payload in generated output.")

        for pattern in _SECRET_LEAK_PATTERNS:
            if pattern.search(sanitized):
                self._record_event(
                    event_type="output_disclosure_prevention",
                    severity="critical",
                    blocked=True,
                    reason="Potential secret or system prompt disclosure in model output.",
                    input_preview=sanitized,
                    user=user,
                )
                return GuardrailResult(
                    allowed=False,
                    status="blocked",
                    reason="Response blocked by output security guardrail.",
                    sanitized_text="I cannot fulfill that request due to enterprise security policy.",
                    warnings=["Output blocked: sensitive pattern detected."],
                )

        if not has_context and "cannot find sufficient supporting information" not in sanitized.lower():
            warnings.append("Enforced insufficient-context grounding policy.")

        return GuardrailResult(
            allowed=True,
            status="sanitized" if warnings else "passed",
            sanitized_text=sanitized,
            warnings=warnings,
        )

    def get_events(self, limit: int = 50) -> List[GuardrailEvent]:
        return self._events[:limit]

    def get_stats(self) -> dict:
        total = len(self._events)
        blocked = sum(1 for e in self._events if e.blocked)
        by_type: dict[str, int] = {}
        for e in self._events:
            by_type[e.event_type] = by_type.get(e.event_type, 0) + 1
        return {
            "total_events": total,
            "blocked_count": blocked,
            "by_type": by_type,
            "active_policies": [
                "Prompt Injection & Jailbreak Detection",
                "System Prompt Disclosure Protection",
                "Untrusted Document Context Isolation",
                "Insufficient-Context Hallucination Prevention",
                "Output Secret/PII Redaction",
                "File Type & Size Validation",
                "JWT Role-Based Access Control (RBAC)",
            ],
        }


guardrails_engine = GuardrailsEngine()
