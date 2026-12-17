"""
Единый адаптер для GigaChat API.
- OAuth2, кэш токена, SSL-сертификат Минцифры.
- Текст: /chat/completions (v2 с web_search, fallback v1).
- Фото: загрузка в /files → attachments.
- Возвращает usage с моделью.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import ssl
import time
import uuid
from pathlib import Path
from typing import Any, Optional

import aiohttp

from app.config import settings


logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
CA_CERT_PATH = _PROJECT_ROOT / "certs" / "russian_ca.crt"


def _make_ssl_context() -> ssl.SSLContext:
    if CA_CERT_PATH.exists():
        logger.info("Using custom CA bundle: %s", CA_CERT_PATH)
        return ssl.create_default_context(cafile=str(CA_CERT_PATH))
    logger.warning("CA bundle not found at %s", CA_CERT_PATH)
    return ssl.create_default_context()


class AIAdapterError(Exception):
    pass


class GigaChatAdapter:
    def __init__(self) -> None:
        self._access_token: Optional[str] = None
        self._token_expires_at: float = 0.0
        self._lock = asyncio.Lock()
        self._ssl_ctx: ssl.SSLContext = _make_ssl_context()

    def _new_session(self, timeout: aiohttp.ClientTimeout) -> aiohttp.ClientSession:
        return aiohttp.ClientSession(
            timeout=timeout,
            connector=aiohttp.TCPConnector(ssl=self._ssl_ctx),
        )

    async def _fetch_token(self) -> str:
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "RqUID": str(uuid.uuid4()),
        }
        data = {"scope": settings.gigachat_scope, "grant_type": "client_credentials"}
        if settings.gigachat_auth_key.strip():
            headers["Authorization"] = f"Basic {settings.gigachat_auth_key.strip()}"
        else:
            headers["Authorization"] = "Basic " + base64.b64encode(
                f"{settings.gigachat_client_id.strip()}:{settings.gigachat_client_secret.strip()}".encode()
            ).decode()

        timeout = aiohttp.ClientTimeout(total=30)
        async with self._new_session(timeout) as session:
            try:
                async with session.post(settings.gigachat_auth_url, headers=headers, data=data) as resp:
                    if resp.status != 200:
                        body = await resp.text()
                        logger.error("GigaChat auth failed: %s %s", resp.status, body[:300])
                        raise AIAdapterError(f"Auth failed: {resp.status}")
                    payload = await resp.json()
            except aiohttp.ClientError as e:
                logger.exception("GigaChat auth network error")
                raise AIAdapterError(f"Auth network error: {e}") from e

        token = payload.get("access_token")
        expires_at = payload.get("expires_at")
        if not token:
            raise AIAdapterError("No access_token in response")
        self._access_token = token
        self._token_expires_at = expires_at / 1000.0 if expires_at else time.time() + settings.gigachat_token_ttl
        logger.info("GigaChat token refreshed, TTL=%ss", int(self._token_expires_at - time.time()))
        return token

    async def _get_token(self) -> str:
        async with self._lock:
            now = time.time()
            if self._access_token is None or now >= (self._token_expires_at - 60):
                await self._fetch_token()
            return self._access_token  # type: ignore[return-value]

    async def upload_file(self, image_bytes: bytes, filename: str = "image.jpg") -> str:
        token = await self._get_token()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        timeout = aiohttp.ClientTimeout(total=60)

        mime = "image/jpeg"
        if image_bytes[:8] == b"\x89PNG\r\n\x1a\n":
            mime = "image/png"
            filename = "image.png"

        form = aiohttp.FormData()
        form.add_field("file", image_bytes, filename=filename, content_type=mime)
        form.add_field("purpose", "general")

        url = f"{settings.gigachat_api_url}/files"
        async with self._new_session(timeout) as session:
            try:
                async with session.post(url, headers=headers, data=form) as resp:
                    if resp.status != 200:
                        body = await resp.text()
                        logger.error("GigaChat upload failed: %s %s", resp.status, body[:500])
                        raise AIAdapterError(f"Upload failed: {resp.status}")
                    data = await resp.json()
            except aiohttp.ClientError as e:
                logger.exception("GigaChat upload network error")
                raise AIAdapterError(f"Upload network error: {e}") from e

        file_id = data.get("id")
        if not file_id:
            raise AIAdapterError("No file id in upload response")
        logger.info("GigaChat file uploaded: %s (%s)", file_id, mime)
        return file_id

    async def delete_file(self, file_id: str) -> None:
        token = await self._get_token()
        headers = {"Authorization": f"Bearer {token}"}
        url = f"{settings.gigachat_api_url}/files/{file_id}/delete"
        timeout = aiohttp.ClientTimeout(total=15)
        async with self._new_session(timeout) as session:
            try:
                async with session.post(url, headers=headers) as resp:
                    if resp.status not in (200, 204):
                        logger.warning("GigaChat delete file failed: %s", resp.status)
            except Exception:
                logger.exception("GigaChat delete file error")

    async def chat(
        self,
        messages: list[dict[str, Any]],
        model: Optional[str] = None,
        temperature: float = 0.6,
        max_tokens: int = 1500,
    ) -> tuple[str, dict]:
        token = await self._get_token()
        model = model or settings.gigachat_model_text

        # Пробуем v2 с web_search, fallback на v1
        payload_v2 = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
            "function_call": "auto",
            "functions": [{"name": "web_search"}],
        }
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        url_v2 = f"{settings.gigachat_api_url}/v2/chat/completions"
        timeout = aiohttp.ClientTimeout(total=60)

        async with self._new_session(timeout) as session:
            try:
                async with session.post(url_v2, headers=headers, json=payload_v2) as resp:
                    if resp.status == 200:
                        return await self._parse_response_v2(resp)
                    logger.warning("GigaChat v2 failed: %s, fallback to v1", resp.status)
            except aiohttp.ClientError:
                logger.warning("GigaChat v2 network error, fallback to v1")

            # Fallback v1
            payload_v1 = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": False,
            }
            url_v1 = f"{settings.gigachat_api_url}/chat/completions"
            try:
                async with session.post(url_v1, headers=headers, json=payload_v1) as resp:
                    if resp.status == 401:
                        logger.warning("GigaChat 401, refreshing token")
                        async with self._lock:
                            self._access_token = None
                        token = await self._get_token()
                        headers["Authorization"] = f"Bearer {token}"
                        async with session.post(url_v1, headers=headers, json=payload_v1) as retry:
                            return await self._parse_response(retry, model)
                    return await self._parse_response(resp, model)
            except aiohttp.ClientError as e:
                logger.exception("GigaChat chat network error")
                raise AIAdapterError(f"Chat network error: {e}") from e

    async def _parse_response_v2(self, resp: aiohttp.ClientResponse) -> tuple[str, dict]:
        data = await resp.json()
        try:
            # v2: choices[0].message.content может быть списком или строкой
            msg = data["choices"][0]["message"]
            content = msg.get("content")
            if isinstance(content, list):
                content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
            if not content:
                content = msg.get("text", "")
        except (KeyError, IndexError, TypeError) as e:
            logger.error("GigaChat v2 parse error: %s; payload=%s", e, str(data)[:500])
            raise AIAdapterError(f"Parse error: {e}") from e
        usage = data.get("usage", {}) or {}
        usage["model"] = data.get("model") or ""
        return content.strip(), usage

    async def _parse_response(self, resp: aiohttp.ClientResponse, model: str) -> tuple[str, dict]:
        if resp.status != 200:
            body = await resp.text()
            logger.error("GigaChat chat failed: %s %s", resp.status, body[:500])
            raise AIAdapterError(f"Chat failed: {resp.status}")
        data = await resp.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            logger.error("GigaChat parse error: %s; payload=%s", e, str(data)[:500])
            raise AIAdapterError(f"Parse error: {e}") from e
        usage = data.get("usage", {}) or {}
        usage["model"] = data.get("model") or model
        return content.strip(), usage

    async def chat_with_image(
        self,
        text: str,
        image_bytes: bytes,
        model: Optional[str] = None,
    ) -> tuple[str, dict]:
        file_id = await self.upload_file(image_bytes)
        try:
            model = model or settings.gigachat_model_vision
            messages = [
                {
                    "role": "user",
                    "content": text,
                    "attachments": [file_id],
                }
            ]
            return await self.chat(messages=messages, model=model)
        finally:
            await self.delete_file(file_id)


adapter = GigaChatAdapter()