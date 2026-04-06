"""Tests for hook dispatcher."""

import pytest

from vfx_agent.hooks.dispatcher import _SafeDict


class TestSafeDict:
    def test_existing_key(self):
        d = _SafeDict({"name": "test"})
        assert "Hello {name}".format_map(d) == "Hello test"

    def test_missing_key(self):
        d = _SafeDict({"name": "test"})
        assert "Hello {missing}".format_map(d) == "Hello {missing}"

    def test_mixed_keys(self):
        d = _SafeDict({"repo": "studio/pkg"})
        result = "Push to {repo} by {user}".format_map(d)
        assert result == "Push to studio/pkg by {user}"
