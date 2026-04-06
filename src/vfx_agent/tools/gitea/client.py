"""Gitea REST API client."""

from __future__ import annotations

import os
from typing import Any

import httpx

from vfx_agent.config.schema import GiteaConfig


class GiteaClient:
    """Async HTTP client for the Gitea REST API."""

    def __init__(self, config: GiteaConfig):
        self._config = config
        self._base_url = config.base_url.rstrip("/")
        token = os.getenv(config.api_token_env, "")
        self._client = httpx.AsyncClient(
            base_url=f"{self._base_url}/api/v1",
            headers={
                "Authorization": f"token {token}" if token else "",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=httpx.Timeout(30.0, connect=10.0),
        )

    async def get(self, path: str, params: dict[str, Any] | None = None) -> dict:
        response = await self._client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    async def post(self, path: str, data: dict[str, Any]) -> dict:
        response = await self._client.post(path, json=data)
        response.raise_for_status()
        return response.json()

    async def patch(self, path: str, data: dict[str, Any]) -> dict:
        response = await self._client.patch(path, json=data)
        response.raise_for_status()
        return response.json()

    async def delete(self, path: str) -> bool:
        response = await self._client.delete(path)
        response.raise_for_status()
        return True

    # --- Repository operations ---

    async def list_repos(self, org: str | None = None) -> list[dict]:
        if org:
            return await self.get(f"/orgs/{org}/repos")
        return await self.get("/user/repos")

    async def create_repo(
        self,
        name: str,
        org: str | None = None,
        description: str = "",
        private: bool = False,
    ) -> dict:
        data = {
            "name": name,
            "description": description,
            "private": private,
            "auto_init": True,
            "default_branch": "main",
        }
        if org:
            return await self.post(f"/orgs/{org}/repos", data)
        return await self.post("/user/repos", data)

    async def get_repo(self, owner: str, repo: str) -> dict:
        return await self.get(f"/repos/{owner}/{repo}")

    async def delete_repo(self, owner: str, repo: str) -> bool:
        return await self.delete(f"/repos/{owner}/{repo}")

    # --- Pull request operations ---

    async def list_pulls(self, owner: str, repo: str, state: str = "open") -> list[dict]:
        return await self.get(f"/repos/{owner}/{repo}/pulls", {"state": state})

    async def create_pull(
        self,
        owner: str,
        repo: str,
        title: str,
        head: str,
        base: str = "main",
        body: str = "",
    ) -> dict:
        return await self.post(f"/repos/{owner}/{repo}/pulls", {
            "title": title,
            "head": head,
            "base": base,
            "body": body,
        })

    async def merge_pull(self, owner: str, repo: str, index: int) -> dict:
        return await self.post(f"/repos/{owner}/{repo}/pulls/{index}/merge", {
            "Do": "merge",
        })

    # --- Branch operations ---

    async def list_branches(self, owner: str, repo: str) -> list[dict]:
        return await self.get(f"/repos/{owner}/{repo}/branches")

    async def create_branch(
        self,
        owner: str,
        repo: str,
        branch_name: str,
        old_branch: str = "main",
    ) -> dict:
        return await self.post(f"/repos/{owner}/{repo}/branches", {
            "new_branch_name": branch_name,
            "old_branch_name": old_branch,
        })

    # --- File operations ---

    async def get_file_content(self, owner: str, repo: str, filepath: str, ref: str = "") -> dict:
        params = {"ref": ref} if ref else None
        return await self.get(f"/repos/{owner}/{repo}/contents/{filepath}", params)

    async def create_or_update_file(
        self,
        owner: str,
        repo: str,
        filepath: str,
        content: str,
        message: str,
        branch: str = "main",
        sha: str | None = None,
    ) -> dict:
        import base64
        data: dict[str, Any] = {
            "content": base64.b64encode(content.encode()).decode(),
            "message": message,
            "branch": branch,
        }
        if sha:
            data["sha"] = sha
        return await self.post(f"/repos/{owner}/{repo}/contents/{filepath}", data)

    async def close(self) -> None:
        await self._client.aclose()
