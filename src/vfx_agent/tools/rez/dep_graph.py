"""Rez dependency graph analysis utilities."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PackageNode:
    """A node in the dependency graph."""
    name: str
    version: str = ""
    requires: list[str] = field(default_factory=list)
    variants: list[list[str]] = field(default_factory=list)


def parse_depends_output(output: str) -> dict[str, PackageNode]:
    """Parse `rez depends` output into a dependency graph.

    Args:
        output: Raw output from `rez depends` command.

    Returns:
        Dict mapping package names to PackageNode objects.
    """
    nodes: dict[str, PackageNode] = {}

    for line in output.strip().split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        # Parse lines like "package-1.0 -> dep1-2.0, dep2-3.0"
        if "->" in line:
            parts = line.split("->", 1)
            pkg_str = parts[0].strip()
            deps_str = parts[1].strip()

            name, version = _split_name_version(pkg_str)
            deps = [d.strip() for d in deps_str.split(",") if d.strip()]

            node = nodes.setdefault(name, PackageNode(name=name))
            node.version = version
            node.requires = deps
        else:
            name, version = _split_name_version(line)
            nodes.setdefault(name, PackageNode(name=name, version=version))

    return nodes


def _split_name_version(pkg_str: str) -> tuple[str, str]:
    """Split a package string like 'openexr-3.2.1' into (name, version)."""
    # Try splitting on last hyphen before a digit
    parts = pkg_str.rsplit("-", 1)
    if len(parts) == 2 and parts[1] and parts[1][0].isdigit():
        return parts[0], parts[1]
    return pkg_str, ""
