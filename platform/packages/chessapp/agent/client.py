"""Thin HTTP clients for internal APIs (orchestration only — no chess logic)."""

from __future__ import annotations

import json
from typing import Any

import httpx

from .config import chessapp_api_url, opening_trainer_url


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        self.detail = detail
        super().__init__(f"HTTP {status}: {detail}")


def _format_json(data: Any) -> str:
    return json.dumps(data, indent=2, default=str)


async def _request(
    base: str,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: float = 120.0,
) -> Any:
    url = f"{base.rstrip('/')}{path}"
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout)) as client:
        res = await client.request(method, url, params=params, json=json_body)
    if res.status_code >= 400:
        detail = res.text
        try:
            j = res.json()
            if isinstance(j, dict) and j.get("detail"):
                detail = str(j["detail"])
        except Exception:
            pass
        raise ApiError(res.status_code, detail)
    if res.status_code == 204:
        return None
    return res.json()


class TrainerClient:
    def __init__(self, base: str | None = None):
        self.base = base or opening_trainer_url()

    async def get_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> Any:
        return await _request(self.base, method, path, params=params, json_body=json_body, timeout=timeout)

    async def call(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> str:
        return _format_json(await self.get_json(method, path, params=params, json_body=json_body, timeout=timeout))

    def client_params(self, client_id: str) -> dict[str, str]:
        return {"client_id": client_id.strip()}


class AnalyzerClient:
    def __init__(self, base: str | None = None):
        self.base = base or chessapp_api_url()

    async def get_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: float = 120.0,
    ) -> Any:
        return await _request(self.base, method, path, params=params, json_body=json_body, timeout=timeout)

    async def call(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: float = 600.0,
    ) -> str:
        data = await _request(self.base, method, path, params=params, json_body=json_body, timeout=timeout)
        return _format_json(data)

    async def resolve_user_id(self, client_id: str) -> int:
        data = await self.get_json(
            "GET",
            "/api/profile/user-id",
            params={"client_id": client_id.strip()},
        )
        return int(data["user_id"])
