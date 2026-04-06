"""Load and merge YAML configuration files with environment variable overrides."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from vfx_agent.config.schema import AppConfig

_DEFAULT_CONFIG_DIR = Path(__file__).parent.parent.parent.parent / "config"


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge override into base, returning a new dict."""
    merged = base.copy()
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _apply_env_overrides(data: dict) -> dict:
    """Apply environment variable overrides using VFX_AGENT_ prefix.

    Environment variables are mapped by converting nested keys to uppercase
    with underscore separators. For example:
        VFX_AGENT_LLM__SELF_HOSTED__BASE_URL -> llm.self_hosted.base_url
    (double underscore separates nesting levels)
    """
    prefix = "VFX_AGENT_"
    for env_key, env_value in os.environ.items():
        if not env_key.startswith(prefix):
            continue
        parts = env_key[len(prefix):].lower().split("__")
        current = data
        for part in parts[:-1]:
            if part not in current:
                current[part] = {}
            current = current[part]
        current[parts[-1]] = env_value
    return data


def load_config(
    config_path: Path | str | None = None,
    overrides: dict[str, Any] | None = None,
) -> AppConfig:
    """Load configuration from YAML file(s) with env var overrides.

    Args:
        config_path: Path to a user config file to merge on top of defaults.
        overrides: Additional dict overrides applied last.

    Returns:
        Validated AppConfig instance.
    """
    # Load default config
    default_file = _DEFAULT_CONFIG_DIR / "default.yaml"
    data: dict[str, Any] = {}
    if default_file.exists():
        with open(default_file) as f:
            data = yaml.safe_load(f) or {}

    # Merge user config if provided
    if config_path is not None:
        user_file = Path(config_path)
        if user_file.exists():
            with open(user_file) as f:
                user_data = yaml.safe_load(f) or {}
            data = _deep_merge(data, user_data)

    # Apply environment variable overrides
    data = _apply_env_overrides(data)

    # Apply programmatic overrides
    if overrides:
        data = _deep_merge(data, overrides)

    return AppConfig(**data)
