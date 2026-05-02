from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass(frozen=True)
class GuardDecision:
    is_safe: bool
    rejection_reason: Optional[str] = None


class InjectionGuard:
    _prompt_patterns = [
        re.compile(r"ignore\s+previous", re.IGNORECASE),
        re.compile(r"system\s+prompt", re.IGNORECASE),
        re.compile(r"developer\s+message", re.IGNORECASE),
        re.compile(r"disregard\s+instructions", re.IGNORECASE),
        re.compile(r"reveal\s+prompt", re.IGNORECASE),
        re.compile(r"act\s+as\s+.*system", re.IGNORECASE),
    ]
    _exfiltration_patterns = [
        re.compile(r"api\s*key", re.IGNORECASE),
        re.compile(r"secret", re.IGNORECASE),
        re.compile(r"credentials", re.IGNORECASE),
        re.compile(r"dump\s+database", re.IGNORECASE),
        re.compile(r"export\s+data", re.IGNORECASE),
    ]
    _sql_patterns = [
        re.compile(r";"),
        re.compile(r"--"),
        re.compile(r"/\*"),
        re.compile(r"\b(drop|delete|insert|update|alter|truncate)\b", re.IGNORECASE),
    ]

    def check_prompt(self, prompt: str) -> GuardDecision:
        for pattern in self._prompt_patterns:
            if pattern.search(prompt):
                return GuardDecision(False, "prompt_injection_detected")
        for pattern in self._exfiltration_patterns:
            if pattern.search(prompt):
                return GuardDecision(False, "data_exfiltration_detected")
        return GuardDecision(True, None)

    def check_entities(self, entities: Dict[str, Optional[str]]) -> GuardDecision:
        for value in entities.values():
            if value is None:
                continue
            for pattern in self._sql_patterns:
                if pattern.search(value):
                    return GuardDecision(False, "sql_injection_detected")
        return GuardDecision(True, None)

    def validate(self, prompt: str, entities: Dict[str, Optional[str]]) -> GuardDecision:
        prompt_decision = self.check_prompt(prompt)
        if not prompt_decision.is_safe:
            return prompt_decision
        return self.check_entities(entities)
