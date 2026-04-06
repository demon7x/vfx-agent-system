"""Pattern-matching rule engine for command safety evaluation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from vfx_agent.core.types import GuardResult, GuardVerdict


@dataclass
class SafetyRule:
    """A single safety rule with a regex pattern and reason."""
    pattern: re.Pattern[str]
    reason: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> SafetyRule:
        return cls(
            pattern=re.compile(data["pattern"]),
            reason=data.get("reason", ""),
        )


@dataclass
class SafetyRuleSet:
    """Collection of deny/allow/confirm rules."""
    deny: list[SafetyRule]
    allow: list[SafetyRule]
    confirm: list[SafetyRule]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SafetyRuleSet:
        def _parse_rules(items: list[dict] | None) -> list[SafetyRule]:
            if not items:
                return []
            return [SafetyRule.from_dict(item) for item in items]

        return cls(
            deny=_parse_rules(data.get("deny")),
            allow=_parse_rules(data.get("allow")),
            confirm=_parse_rules(data.get("confirm")),
        )

    @classmethod
    def from_yaml(cls, path: Path | str) -> SafetyRuleSet:
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        return cls.from_dict(data)


class RuleEngine:
    """Evaluate commands against safety rules.

    Evaluation order: DENY -> ALLOW -> CONFIRM -> default_policy.
    DENY rules always take precedence and cannot be overridden.
    """

    def __init__(self, rules: SafetyRuleSet, default_policy: str = "confirm"):
        self._rules = rules
        self._default_policy = GuardVerdict(default_policy)

    def evaluate(self, command: str) -> GuardResult:
        """Evaluate a command against the rule set.

        Returns:
            GuardResult with verdict, reason, and matched pattern.
        """
        # 1. Check DENY rules first (highest priority)
        for rule in self._rules.deny:
            if rule.pattern.search(command):
                return GuardResult(
                    verdict=GuardVerdict.DENY,
                    reason=rule.reason,
                    matched_pattern=rule.pattern.pattern,
                )

        # 2. Check ALLOW rules
        for rule in self._rules.allow:
            if rule.pattern.search(command):
                return GuardResult(
                    verdict=GuardVerdict.ALLOW,
                    reason=rule.reason,
                    matched_pattern=rule.pattern.pattern,
                )

        # 3. Check CONFIRM rules
        for rule in self._rules.confirm:
            if rule.pattern.search(command):
                return GuardResult(
                    verdict=GuardVerdict.CONFIRM,
                    reason=rule.reason,
                    matched_pattern=rule.pattern.pattern,
                )

        # 4. Fall through to default policy
        return GuardResult(
            verdict=self._default_policy,
            reason=f"No matching rule; default policy is '{self._default_policy.value}'",
        )
