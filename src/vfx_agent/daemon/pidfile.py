"""PID file management for daemon start/stop/status."""

from __future__ import annotations

import os
import signal
from pathlib import Path


class PIDFile:
    """Manages a PID file for the daemon process."""

    def __init__(self, path: str | Path):
        self._path = Path(path).expanduser()

    def write(self) -> None:
        """Write the current process PID to the file."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(str(os.getpid()))

    def read(self) -> int | None:
        """Read the PID from the file. Returns None if not found."""
        if not self._path.exists():
            return None
        try:
            return int(self._path.read_text().strip())
        except (ValueError, OSError):
            return None

    def is_running(self) -> bool:
        """Check if the daemon process is still running."""
        pid = self.read()
        if pid is None:
            return False
        try:
            os.kill(pid, 0)  # Signal 0 = check if process exists
            return True
        except (OSError, ProcessLookupError):
            return False

    def remove(self) -> None:
        """Remove the PID file."""
        if self._path.exists():
            self._path.unlink()

    def stop_process(self) -> bool:
        """Send SIGTERM to the daemon process. Returns True if signal was sent."""
        pid = self.read()
        if pid is None:
            return False
        try:
            os.kill(pid, signal.SIGTERM)
            return True
        except (OSError, ProcessLookupError):
            self.remove()
            return False
