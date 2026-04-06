"""GiteaTool: Gitea repository and CI/CD management."""

from __future__ import annotations

from typing import Any

from vfx_agent.config.schema import GiteaConfig
from vfx_agent.core.types import ToolFunction, ToolResult
from vfx_agent.tools.base import BaseTool
from vfx_agent.tools.gitea.client import GiteaClient


class GiteaTool(BaseTool):
    """Manage Gitea repositories, pull requests, and CI/CD pipelines."""

    def __init__(self, config: GiteaConfig):
        self._config = config
        self._client = GiteaClient(config)
        self._default_org = config.default_org

    @property
    def name(self) -> str:
        return "gitea"

    @property
    def description(self) -> str:
        return "Manage Gitea repositories, pull requests, branches, and files"

    def get_schema(self) -> list[ToolFunction]:
        return [
            ToolFunction(
                name="gitea.list_repos",
                description="List repositories in an organization or for the current user",
                parameters={
                    "type": "object",
                    "properties": {
                        "org": {"type": "string", "description": "Organization name (optional)"},
                    },
                },
            ),
            ToolFunction(
                name="gitea.create_repo",
                description="Create a new repository",
                parameters={
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "Repository name"},
                        "org": {"type": "string", "description": "Organization (optional, uses default)"},
                        "description": {"type": "string", "description": "Repository description"},
                        "private": {"type": "boolean", "description": "Make repository private"},
                    },
                    "required": ["name"],
                },
            ),
            ToolFunction(
                name="gitea.get_repo",
                description="Get repository details",
                parameters={
                    "type": "object",
                    "properties": {
                        "owner": {"type": "string", "description": "Repository owner"},
                        "repo": {"type": "string", "description": "Repository name"},
                    },
                    "required": ["owner", "repo"],
                },
            ),
            ToolFunction(
                name="gitea.list_pulls",
                description="List pull requests for a repository",
                parameters={
                    "type": "object",
                    "properties": {
                        "owner": {"type": "string", "description": "Repository owner"},
                        "repo": {"type": "string", "description": "Repository name"},
                        "state": {"type": "string", "description": "PR state: open, closed, all"},
                    },
                    "required": ["owner", "repo"],
                },
            ),
            ToolFunction(
                name="gitea.create_pull",
                description="Create a pull request",
                parameters={
                    "type": "object",
                    "properties": {
                        "owner": {"type": "string", "description": "Repository owner"},
                        "repo": {"type": "string", "description": "Repository name"},
                        "title": {"type": "string", "description": "PR title"},
                        "head": {"type": "string", "description": "Source branch"},
                        "base": {"type": "string", "description": "Target branch (default: main)"},
                        "body": {"type": "string", "description": "PR description"},
                    },
                    "required": ["owner", "repo", "title", "head"],
                },
            ),
            ToolFunction(
                name="gitea.create_branch",
                description="Create a new branch",
                parameters={
                    "type": "object",
                    "properties": {
                        "owner": {"type": "string", "description": "Repository owner"},
                        "repo": {"type": "string", "description": "Repository name"},
                        "branch_name": {"type": "string", "description": "New branch name"},
                        "old_branch": {"type": "string", "description": "Source branch (default: main)"},
                    },
                    "required": ["owner", "repo", "branch_name"],
                },
            ),
            ToolFunction(
                name="gitea.create_file",
                description="Create or update a file in a repository",
                parameters={
                    "type": "object",
                    "properties": {
                        "owner": {"type": "string", "description": "Repository owner"},
                        "repo": {"type": "string", "description": "Repository name"},
                        "filepath": {"type": "string", "description": "File path in the repo"},
                        "content": {"type": "string", "description": "File content"},
                        "message": {"type": "string", "description": "Commit message"},
                        "branch": {"type": "string", "description": "Branch (default: main)"},
                    },
                    "required": ["owner", "repo", "filepath", "content", "message"],
                },
            ),
        ]

    async def execute(self, action: str, params: dict[str, Any]) -> ToolResult:
        handlers = {
            "list_repos": self._list_repos,
            "create_repo": self._create_repo,
            "get_repo": self._get_repo,
            "list_pulls": self._list_pulls,
            "create_pull": self._create_pull,
            "create_branch": self._create_branch,
            "create_file": self._create_file,
        }

        handler = handlers.get(action)
        if not handler:
            return ToolResult(success=False, output="", error=f"Unknown action: {action}")

        try:
            return await handler(params)
        except Exception as e:
            return ToolResult(success=False, output="", error=f"Gitea API error: {e}")

    async def _list_repos(self, params: dict[str, Any]) -> ToolResult:
        org = params.get("org", self._default_org)
        repos = await self._client.list_repos(org)
        lines = [f"- {r['full_name']} ({r.get('description', '')})" for r in repos]
        return ToolResult(
            success=True,
            output=f"Repositories ({len(repos)}):\n" + "\n".join(lines),
        )

    async def _create_repo(self, params: dict[str, Any]) -> ToolResult:
        result = await self._client.create_repo(
            name=params["name"],
            org=params.get("org", self._default_org),
            description=params.get("description", ""),
            private=params.get("private", False),
        )
        return ToolResult(
            success=True,
            output=f"Repository created: {result['full_name']}\nURL: {result['html_url']}",
            artifacts={"repo_url": result["html_url"], "clone_url": result["clone_url"]},
        )

    async def _get_repo(self, params: dict[str, Any]) -> ToolResult:
        repo = await self._client.get_repo(params["owner"], params["repo"])
        info = (
            f"Name: {repo['full_name']}\n"
            f"Description: {repo.get('description', 'N/A')}\n"
            f"Default Branch: {repo.get('default_branch', 'main')}\n"
            f"Stars: {repo.get('stars_count', 0)}\n"
            f"URL: {repo['html_url']}"
        )
        return ToolResult(success=True, output=info)

    async def _list_pulls(self, params: dict[str, Any]) -> ToolResult:
        pulls = await self._client.list_pulls(
            params["owner"], params["repo"],
            state=params.get("state", "open"),
        )
        lines = [f"- #{p['number']} {p['title']} ({p['state']})" for p in pulls]
        return ToolResult(
            success=True,
            output=f"Pull Requests ({len(pulls)}):\n" + "\n".join(lines),
        )

    async def _create_pull(self, params: dict[str, Any]) -> ToolResult:
        pr = await self._client.create_pull(
            owner=params["owner"],
            repo=params["repo"],
            title=params["title"],
            head=params["head"],
            base=params.get("base", "main"),
            body=params.get("body", ""),
        )
        return ToolResult(
            success=True,
            output=f"PR #{pr['number']} created: {pr['title']}\nURL: {pr['html_url']}",
            artifacts={"pr_number": pr["number"], "pr_url": pr["html_url"]},
        )

    async def _create_branch(self, params: dict[str, Any]) -> ToolResult:
        branch = await self._client.create_branch(
            owner=params["owner"],
            repo=params["repo"],
            branch_name=params["branch_name"],
            old_branch=params.get("old_branch", "main"),
        )
        return ToolResult(
            success=True,
            output=f"Branch '{branch['name']}' created from '{params.get('old_branch', 'main')}'",
        )

    async def _create_file(self, params: dict[str, Any]) -> ToolResult:
        result = await self._client.create_or_update_file(
            owner=params["owner"],
            repo=params["repo"],
            filepath=params["filepath"],
            content=params["content"],
            message=params["message"],
            branch=params.get("branch", "main"),
        )
        return ToolResult(
            success=True,
            output=f"File '{params['filepath']}' created/updated in {params['owner']}/{params['repo']}",
        )
