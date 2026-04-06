"""RezTool: Rez package management operations."""

from __future__ import annotations

from typing import Any

from vfx_agent.config.schema import RezConfig
from vfx_agent.core.types import ToolFunction, ToolResult
from vfx_agent.tools.base import BaseTool
from vfx_agent.tools.shell.tool import ShellTool
from vfx_agent.tools.rez.package_gen import generate_package_py


class RezTool(BaseTool):
    """Manage Rez packages: create, build, release, search, inspect."""

    def __init__(self, config: RezConfig, shell: ShellTool):
        self._config = config
        self._shell = shell
        self._packages_path = config.packages_path
        self._release_path = config.release_path

    @property
    def name(self) -> str:
        return "rez"

    @property
    def description(self) -> str:
        return "Manage Rez packages: build, release, create, search, inspect dependencies"

    def get_schema(self) -> list[ToolFunction]:
        return [
            ToolFunction(
                name="rez.create_package",
                description="Create a new rez package with package.py",
                parameters={
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Package name"},
                        "version": {"type": "string", "description": "Package version"},
                        "requires": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Rez package dependencies",
                        },
                        "description": {"type": "string", "description": "Package description"},
                        "build_command": {"type": "string", "description": "Build command (default: cmake)"},
                    },
                    "required": ["name", "version"],
                },
            ),
            ToolFunction(
                name="rez.build",
                description="Build a rez package in the specified directory",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Path to the package directory"},
                        "install": {"type": "boolean", "description": "Install after build"},
                        "clean": {"type": "boolean", "description": "Clean build first"},
                    },
                    "required": ["path"],
                },
            ),
            ToolFunction(
                name="rez.release",
                description="Release a rez package to the release path",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Path to the package directory"},
                    },
                    "required": ["path"],
                },
            ),
            ToolFunction(
                name="rez.search",
                description="Search for rez packages",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Package name or pattern to search"},
                    },
                    "required": ["query"],
                },
            ),
            ToolFunction(
                name="rez.env",
                description="Show or create a rez environment",
                parameters={
                    "type": "object",
                    "properties": {
                        "packages": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Packages to resolve",
                        },
                    },
                    "required": ["packages"],
                },
            ),
            ToolFunction(
                name="rez.depends",
                description="Show dependency graph for a package",
                parameters={
                    "type": "object",
                    "properties": {
                        "package": {"type": "string", "description": "Package name"},
                    },
                    "required": ["package"],
                },
            ),
        ]

    async def execute(self, action: str, params: dict[str, Any]) -> ToolResult:
        handlers = {
            "create_package": self._create_package,
            "build": self._build,
            "release": self._release,
            "search": self._search,
            "env": self._env,
            "depends": self._depends,
        }

        handler = handlers.get(action)
        if not handler:
            return ToolResult(success=False, output="", error=f"Unknown action: {action}")

        return await handler(params)

    async def _create_package(self, params: dict[str, Any]) -> ToolResult:
        name = params["name"]
        version = params["version"]
        requires = params.get("requires", [])
        description = params.get("description", "")
        build_command = params.get("build_command", "cmake")

        # Generate package.py content
        package_py = generate_package_py(
            name=name,
            version=version,
            requires=requires,
            description=description,
            build_command=build_command,
        )

        # Create package directory
        pkg_dir = f"{self._packages_path}/{name}/{version}"
        mkdir_result = await self._shell.execute("run", {
            "command": f"mkdir -p {pkg_dir}",
        })
        if not mkdir_result.success:
            return mkdir_result

        # Write package.py
        pkg_file = f"{pkg_dir}/package.py"
        write_result = await self._shell.execute("run", {
            "command": f"cat > {pkg_file} << 'PKGEOF'\n{package_py}\nPKGEOF",
        })
        if not write_result.success:
            return write_result

        return ToolResult(
            success=True,
            output=f"Package created at {pkg_dir}\n\npackage.py:\n{package_py}",
            artifacts={"package_dir": pkg_dir, "package_py": pkg_file},
        )

    async def _build(self, params: dict[str, Any]) -> ToolResult:
        path = params["path"]
        install = params.get("install", False)
        clean = params.get("clean", False)

        cmd = "rez build"
        if install:
            cmd += " --install"
        if clean:
            cmd += " --clean"

        return await self._shell.execute("run", {
            "command": cmd,
            "working_dir": path,
        })

    async def _release(self, params: dict[str, Any]) -> ToolResult:
        path = params["path"]
        return await self._shell.execute("run", {
            "command": "rez release",
            "working_dir": path,
        })

    async def _search(self, params: dict[str, Any]) -> ToolResult:
        query = params["query"]
        return await self._shell.execute("run", {
            "command": f"rez search {query}",
        })

    async def _env(self, params: dict[str, Any]) -> ToolResult:
        packages = params["packages"]
        pkg_str = " ".join(packages)
        return await self._shell.execute("run", {
            "command": f"rez env {pkg_str} -- echo 'Environment resolved successfully'",
        })

    async def _depends(self, params: dict[str, Any]) -> ToolResult:
        package = params["package"]
        return await self._shell.execute("run", {
            "command": f"rez depends {package}",
        })
