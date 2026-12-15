"""
Единый адаптер для GigaChat API.
- OAuth2, кэш токена, SSL-сертификат Минцифры.
- Текст: /chat/completions (OpenAI-формат).
- Фото: загрузка в /files → attachments в /chat/completions.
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

    # ---------- Загрузка файла в GigaChat ----------
    async def upload_file(self, image_bytes: bytes, filename: str = "image.jpg") -> str:
        """
        Загружает изображение в хранилище GigaChat.
        Возвращает file_id, который потом передаётся в attachments.
        """
        token = await self._get_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        timeout = aiohttp.ClientTimeout(total=60)

        # Определяем MIME по сигнатуре (Telegram часто отдаёт octet-stream)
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

    # ---------- Удаление файла из хранилища ----------
    async def delete_file(self, file_id: str) -> None:
        """Удаляет файл из хранилища GigaChat (чтобы не копились)."""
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

    # ---------- Chat (текст) ----------
    async def chat(
        self,
        messages: list[dict[str, Any]],
        model: Optional[str] = None,
        temperature: float = 0.6,
        max_tokens: int = 1500,
    ) -> tuple[str, dict]:
        token = await self._get_token()
        model = model or settings.gigachat_model_text
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        url = f"{settings.gigachat_api_url}/chat/completions"
        timeout = aiohttp.ClientTimeout(total=60)
        async with self._new_session(timeout) as session:
            try:
                async with session.post(url, headers=headers, json=payload) as resp:
                    if resp.status == 401:
                        logger.warning("GigaChat 401, refreshing token")
                        async with self._lock:
                            self._access_token = None
                        token = await self._get_token()
                        headers["Authorization"] = f"Bearer {token}"
                        async with session.post(url, headers=headers, json=payload) as retry:
                            return await self._parse_response(retry)
                    return await self._parse_response(resp)
            except aiohttp.ClientError as e:
                logger.exception("GigaChat chat network error")
                raise AIAdapterError(f"Chat network error: {e}") from e

    async def _parse_response(self, resp: aiohttp.ClientResponse) -> tuple[str, dict]:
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
        usage = data.get("usage", {})
        logger.debug("GigaChat OK: usage=%s", usage)
        return content.strip(), usage

    # ---------- Chat с изображением (через attachments) ----------
    async def chat_with_image(
        self,
        text: str,
        image_bytes: bytes,
        model: Optional[str] = None,
    ) -> tuple[str, dict]:
        """
        Загружает изображение в GigaChat /files, затем отправляет
        сообщение с attachments=[file_id].
        """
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
            # Убираем файл из хранилища, чтобы не копился
            await self.delete_file(file_id)


adapter = GigaChatAdapter()