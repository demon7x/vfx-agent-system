"""Job execution history store (JSONL)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class JobHistory:
    """Append-only JSONL history of scheduled job executions."""

    def __init__(self, path: str | Path):
        self._path = Path(path).expanduser()
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        job_name: str,
        status: str,
        output: str = "",
        duration_seconds: float = 0.0,
        error: str = "",
    ) -> None:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "job": job_name,
            "status": status,
            "duration_s": round(duration_seconds, 2),
            "output": output[:2000],  # truncate for storage
            "error": error[:1000] if error else "",
        }
        with open(self._path, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def query(self, job_name: str | None = None, last_n: int = 10) -> list[dict[str, Any]]:
        """Read recent job history entries."""
        if not self._path.exists():
            return []

        entries = []
        with open(self._path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    if job_name is None or entry.get("job") == job_name:
                        entries.append(entry)
                except json.JSONDecodeError:
                    continue

        return entries[-last_n:]
