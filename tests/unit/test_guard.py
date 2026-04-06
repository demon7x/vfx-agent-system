"""Tests for safety guard system."""

import asyncio
import json
import tempfile
from pathlib import Path

import pytest

from vfx_agent.core.types import GuardVerdict
from vfx_agent.safety.audit import AuditLogger
from vfx_agent.safety.guard import CommandGuard
from vfx_agent.safety.rules import RuleEngine, SafetyRule, SafetyRuleSet


@pytest.fixture
def sample_rules() -> SafetyRuleSet:
    return SafetyRuleSet(
        deny=[
            SafetyRule.from_dict({
                "pattern": r'rm\s+(-[a-zA-Z]*f[a-zA-Z]*\s+|.*--no-preserve-root)',
                "reason": "Forced recursive deletion blocked",
            }),
            SafetyRule.from_dict({
                "pattern": r'rm\s+-[a-zA-Z]*r[a-zA-Z]*\s+/',
                "reason": "Recursive deletion of absolute path blocked",
            }),
            SafetyRule.from_dict({
                "pattern": r'(mkfs|fdisk|dd\s+if=)',
                "reason": "Disk-level operations blocked",
            }),
        ],
        allow=[
            SafetyRule.from_dict({"pattern": r'ls|cat|head|tail'}),
            SafetyRule.from_dict({"pattern": r'git\s+(status|log|diff)'}),
            SafetyRule.from_dict({"pattern": r'rez\s+(build|env|search)'}),
            SafetyRule.from_dict({"pattern": r'mkdir\s+'}),
        ],
        confirm=[
            SafetyRule.from_dict({
                "pattern": r'rm\s+',
                "reason": "File deletion requires confirmation",
            }),
            SafetyRule.from_dict({
                "pattern": r'pip\s+install',
                "reason": "Package installation requires confirmation",
            }),
        ],
    )


@pytest.fixture
def engine(sample_rules: SafetyRuleSet) -> RuleEngine:
    return RuleEngine(sample_rules, default_policy="confirm")


class TestRuleEngine:
    def test_deny_rm_rf(self, engine: RuleEngine):
        result = engine.evaluate("rm -rf /some/path")
        assert result.verdict == GuardVerdict.DENY

    def test_deny_rm_force(self, engine: RuleEngine):
        result = engine.evaluate("rm -f important_file")
        assert result.verdict == GuardVerdict.DENY

    def test_deny_dd(self, engine: RuleEngine):
        result = engine.evaluate("dd if=/dev/zero of=/dev/sda")
        assert result.verdict == GuardVerdict.DENY

    def test_deny_mkfs(self, engine: RuleEngine):
        result = engine.evaluate("mkfs.ext4 /dev/sda1")
        assert result.verdict == GuardVerdict.DENY

    def test_allow_ls(self, engine: RuleEngine):
        result = engine.evaluate("ls -la /tmp")
        assert result.verdict == GuardVerdict.ALLOW

    def test_allow_git_status(self, engine: RuleEngine):
        result = engine.evaluate("git status")
        assert result.verdict == GuardVerdict.ALLOW

    def test_allow_git_log(self, engine: RuleEngine):
        result = engine.evaluate("git log --oneline")
        assert result.verdict == GuardVerdict.ALLOW

    def test_allow_rez_build(self, engine: RuleEngine):
        result = engine.evaluate("rez build --install")
        assert result.verdict == GuardVerdict.ALLOW

    def test_allow_mkdir(self, engine: RuleEngine):
        result = engine.evaluate("mkdir -p /tmp/test")
        assert result.verdict == GuardVerdict.ALLOW

    def test_confirm_rm_simple(self, engine: RuleEngine):
        result = engine.evaluate("rm some_file.txt")
        assert result.verdict == GuardVerdict.CONFIRM

    def test_confirm_pip_install(self, engine: RuleEngine):
        result = engine.evaluate("pip install requests")
        assert result.verdict == GuardVerdict.CONFIRM

    def test_default_policy_for_unknown(self, engine: RuleEngine):
        result = engine.evaluate("some_unknown_command --flag")
        assert result.verdict == GuardVerdict.CONFIRM  # default_policy

    def test_deny_overrides_allow(self, engine: RuleEngine):
        """DENY takes priority even if an ALLOW pattern also matches."""
        # "rm -rf /tmp" matches both deny (rm -rf /) and allow (nothing here)
        result = engine.evaluate("rm -rf /tmp/cache")
        assert result.verdict == GuardVerdict.DENY

    def test_deny_has_reason(self, engine: RuleEngine):
        result = engine.evaluate("rm -rf /data")
        assert result.verdict == GuardVerdict.DENY
        assert result.reason != ""

    def test_default_policy_allow(self, sample_rules: SafetyRuleSet):
        engine = RuleEngine(sample_rules, default_policy="allow")
        result = engine.evaluate("some_unknown_command")
        assert result.verdict == GuardVerdict.ALLOW


class TestSafetyRuleSet:
    def test_from_yaml(self, tmp_path: Path):
        rules_file = tmp_path / "rules.yaml"
        rules_file.write_text("""
deny:
  - pattern: 'rm -rf'
    reason: "Dangerous"
allow:
  - pattern: 'ls'
confirm:
  - pattern: 'pip install'
    reason: "Needs confirmation"
""")
        rules = SafetyRuleSet.from_yaml(rules_file)
        assert len(rules.deny) == 1
        assert len(rules.allow) == 1
        assert len(rules.confirm) == 1

    def test_from_yaml_empty(self, tmp_path: Path):
        rules_file = tmp_path / "rules.yaml"
        rules_file.write_text("{}")
        rules = SafetyRuleSet.from_yaml(rules_file)
        assert len(rules.deny) == 0
        assert len(rules.allow) == 0
        assert len(rules.confirm) == 0


class TestAuditLogger:
    def test_log_creates_file(self, tmp_path: Path):
        log_file = tmp_path / "audit.jsonl"
        logger = AuditLogger(log_file)
        logger.log(command="ls", verdict="allow")

        lines = log_file.read_text().strip().split("\n")
        assert len(lines) == 1
        entry = json.loads(lines[0])
        assert entry["command"] == "ls"
        assert entry["verdict"] == "allow"
        assert "ts" in entry

    def test_log_appends(self, tmp_path: Path):
        log_file = tmp_path / "audit.jsonl"
        logger = AuditLogger(log_file)
        logger.log(command="ls", verdict="allow")
        logger.log(command="rm foo", verdict="confirm", confirmed=True)

        lines = log_file.read_text().strip().split("\n")
        assert len(lines) == 2
        entry2 = json.loads(lines[1])
        assert entry2["confirmed"] is True

    def test_log_creates_parent_dirs(self, tmp_path: Path):
        log_file = tmp_path / "subdir" / "deep" / "audit.jsonl"
        logger = AuditLogger(log_file)
        logger.log(command="test", verdict="allow")
        assert log_file.exists()


class TestCommandGuard:
    @pytest.fixture
    def guard(self, sample_rules: SafetyRuleSet, tmp_path: Path) -> CommandGuard:
        engine = RuleEngine(sample_rules)
        audit = AuditLogger(tmp_path / "audit.jsonl")
        return CommandGuard(engine, audit)

    @pytest.mark.asyncio
    async def test_deny_command(self, guard: CommandGuard):
        result = await guard.check("rm -rf /data")
        assert result.verdict == GuardVerdict.DENY

    @pytest.mark.asyncio
    async def test_allow_command(self, guard: CommandGuard):
        result = await guard.check("ls -la")
        assert result.verdict == GuardVerdict.ALLOW

    @pytest.mark.asyncio
    async def test_confirm_approved(self, sample_rules: SafetyRuleSet, tmp_path: Path):
        async def approve(cmd: str, reason: str) -> bool:
            return True

        engine = RuleEngine(sample_rules)
        audit = AuditLogger(tmp_path / "audit.jsonl")
        guard = CommandGuard(engine, audit, confirm_callback=approve)

        result = await guard.check("rm some_file.txt")
        assert result.verdict == GuardVerdict.ALLOW

    @pytest.mark.asyncio
    async def test_confirm_rejected(self, sample_rules: SafetyRuleSet, tmp_path: Path):
        async def reject(cmd: str, reason: str) -> bool:
            return False

        engine = RuleEngine(sample_rules)
        audit = AuditLogger(tmp_path / "audit.jsonl")
        guard = CommandGuard(engine, audit, confirm_callback=reject)

        result = await guard.check("rm some_file.txt")
        assert result.verdict == GuardVerdict.DENY

    @pytest.mark.asyncio
    async def test_default_confirm_denies(self, guard: CommandGuard):
        """Default callback denies (safe fallback)."""
        result = await guard.check("rm some_file.txt")
        assert result.verdict == GuardVerdict.DENY

    @pytest.mark.asyncio
    async def test_audit_logged(self, sample_rules: SafetyRuleSet, tmp_path: Path):
        audit_path = tmp_path / "audit.jsonl"
        engine = RuleEngine(sample_rules)
        audit = AuditLogger(audit_path)
        guard = CommandGuard(engine, audit)

        await guard.check("ls -la")
        await guard.check("rm -rf /data")

        lines = audit_path.read_text().strip().split("\n")
        assert len(lines) == 2
