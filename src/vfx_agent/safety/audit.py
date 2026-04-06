"""JSONL audit logger for command execution tracking."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class AuditLogger:
    """Append-only JSONL audit log for all command executions."""

    def __init__(self, log_path: Path | str):
        self._log_path = Path(log_path).expanduser()
        self._ensure_log_dir()

    def _ensure_log_dir(self) -> None:
        self._log_path.parent.mkdir(parents=True, exist_ok=True)

    def log(
        self,
        command: str,
        verdict: str,
        reason: str = "",
        confirmed: bool | None = None,
        context_id: str = "",
        extra: dict[str, Any] | None = None,
    ) -> None:
        """Write a single audit entry to the log file."""
        entry: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "user": os.getenv("USER", "unknown"),
            "command": command,
            "verdict": verdict,
            "reason": reason,
            "context_id": context_id,
        }
        if confirmed is not None:
            entry["confirmed"] = confirmed
        if extra:
            entry.update(extra)

        with open(self._log_path, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
