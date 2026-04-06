"""Tests for daemon PID file management."""

import os

import pytest

from vfx_agent.daemon.pidfile import PIDFile


class TestPIDFile:
    def test_write_and_read(self, tmp_path):
        pidfile = PIDFile(tmp_path / "test.pid")
        pidfile.write()

        pid = pidfile.read()
        assert pid == os.getpid()

    def test_read_nonexistent(self, tmp_path):
        pidfile = PIDFile(tmp_path / "nonexistent.pid")
        assert pidfile.read() is None

    def test_is_running_current_process(self, tmp_path):
        pidfile = PIDFile(tmp_path / "test.pid")
        pidfile.write()
        assert pidfile.is_running() is True

    def test_is_running_no_file(self, tmp_path):
        pidfile = PIDFile(tmp_path / "nonexistent.pid")
        assert pidfile.is_running() is False

    def test_is_running_dead_pid(self, tmp_path):
        pidfile = PIDFile(tmp_path / "test.pid")
        # Write a PID that is very unlikely to be running
        (tmp_path / "test.pid").write_text("999999999")
        assert pidfile.is_running() is False

    def test_remove(self, tmp_path):
        pidfile = PIDFile(tmp_path / "test.pid")
        pidfile.write()
        assert (tmp_path / "test.pid").exists()

        pidfile.remove()
        assert not (tmp_path / "test.pid").exists()

    def test_remove_nonexistent(self, tmp_path):
        pidfile = PIDFile(tmp_path / "nonexistent.pid")
        pidfile.remove()  # Should not raise
