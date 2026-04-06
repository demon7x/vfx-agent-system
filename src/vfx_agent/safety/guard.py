"""CommandGuard: single enforcement point for command safety."""

from __future__ import annotations

from pathlib import Path
from typing import Awaitable, Callable

from vfx_agent.core.types import GuardResult, GuardVerdict
from vfx_agent.safety.audit import AuditLogger
from vfx_agent.safety.rules import RuleEngine, SafetyRuleSet


# Type for the async confirmation callback.
# Takes (command, reason) and returns True if user approves.
ConfirmCallback = Callable[[str, str], Awaitable[bool]]


async def _default_confirm(command: str, reason: str) -> bool:
    """Default confirmation that always denies (safe fallback)."""
    return False


class CommandGuard:
    """Validates commands before execution using safety rules.

    Every shell command must pass through this guard. The guard evaluates
    the command against safety rules and either allows, denies, or asks
    for user confirmation.
    """

    def __init__(
        self,
        rule_engine: RuleEngine,
        audit_logger: AuditLogger,
        confirm_callback: ConfirmCallback = _default_confirm,
    ):
        self._engine = rule_engine
        self._audit = audit_logger
        self._confirm = confirm_callback

    @classmethod
    def from_config(
        cls,
        rules_path: Path | str,
        audit_log_path: Path | str,
        default_policy: str = "confirm",
        confirm_callback: ConfirmCallback = _default_confirm,
    ) -> CommandGuard:
        """Create a CommandGuard from config file paths."""
        rules = SafetyRuleSet.from_yaml(rules_path)
        engine = RuleEngine(rules, default_policy=default_policy)
        audit = AuditLogger(audit_log_path)
        return cls(engine, audit, confirm_callback)

    async def check(self, command: str, context_id: str = "") -> GuardResult:
        """Check a command against safety rules.

        For CONFIRM verdicts, invokes the confirm callback and converts
        the verdict to ALLOW or DENY based on user response.

        Returns:
            GuardResult with final verdict after any user confirmation.
        """
        result = self._engine.evaluate(command)

        if result.verdict == GuardVerdict.DENY:
            self._audit.log(
                command=command,
                verdict="deny",
                reason=result.reason,
                context_id=context_id,
            )
            return result

        if result.verdict == GuardVerdict.ALLOW:
            self._audit.log(
                command=command,
                verdict="allow",
                reason=result.reason,
                context_id=context_id,
            )
            return result

        # CONFIRM: ask the user
        approved = await self._confirm(command, result.reason)
        final_verdict = GuardVerdict.ALLOW if approved else GuardVerdict.DENY
        self._audit.log(
            command=command,
            verdict="confirm",
            reason=result.reason,
            confirmed=approved,
            context_id=context_id,
        )
        return GuardResult(
            verdict=final_verdict,
            reason=result.reason,
            matched_pattern=result.matched_pattern,
        )
