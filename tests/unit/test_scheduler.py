"""Tests for scheduler components."""

import json
from pathlib import Path

import pytest

from vfx_agent.scheduler.history import JobHistory


class TestJobHistory:
    def test_record_creates_file(self, tmp_path: Path):
        history = JobHistory(tmp_path / "history.jsonl")
        history.record("test-job", "success", output="done", duration_seconds=1.5)

        lines = (tmp_path / "history.jsonl").read_text().strip().split("\n")
        assert len(lines) == 1
        entry = json.loads(lines[0])
        assert entry["job"] == "test-job"
        assert entry["status"] == "success"
        assert entry["duration_s"] == 1.5

    def test_record_appends(self, tmp_path: Path):
        history = JobHistory(tmp_path / "history.jsonl")
        history.record("job-1", "success")
        history.record("job-2", "failure", error="boom")

        lines = (tmp_path / "history.jsonl").read_text().strip().split("\n")
        assert len(lines) == 2

    def test_query_all(self, tmp_path: Path):
        history = JobHistory(tmp_path / "history.jsonl")
        for i in range(5):
            history.record(f"job-{i}", "success")

        results = history.query(last_n=10)
        assert len(results) == 5

    def test_query_by_name(self, tmp_path: Path):
        history = JobHistory(tmp_path / "history.jsonl")
        history.record("alpha", "success")
        history.record("beta", "success")
        history.record("alpha", "failure")

        results = history.query(job_name="alpha")
        assert len(results) == 2
        assert all(r["job"] == "alpha" for r in results)

    def test_query_last_n(self, tmp_path: Path):
        history = JobHistory(tmp_path / "history.jsonl")
        for i in range(10):
            history.record(f"job-{i}", "success")

        results = history.query(last_n=3)
        assert len(results) == 3

    def test_query_empty(self, tmp_path: Path):
        history = JobHistory(tmp_path / "nonexistent.jsonl")
        results = history.query()
        assert results == []

    def test_truncates_long_output(self, tmp_path: Path):
        history = JobHistory(tmp_path / "history.jsonl")
        long_output = "x" * 5000
        history.record("job", "success", output=long_output)

        results = history.query()
        assert len(results[0]["output"]) == 2000
