"""
Единый адаптер для GigaChat API.
- OAuth2: получаем access_token по client_id/client_secret.
- Кэшируем токен до истечения TTL.
- Поддерживает текст и изображения (multimodal).
- Возвращает текст ответа или бросает AIAdapterError.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any, Optional

import aiohttp

from app.config import settings


logger = logging.getLogger(__name__)


class AIAdapterError(Exception):
    """Ошибка AI-адаптера (сеть, авторизация, лимиты, парсинг)."""


class GigaChatAdapter:
    """
    Асинхронный клиент GigaChat.
    Токен кэшируется в памяти (без Redis, по ТЗ).
    """

    def __init__(self) -> None:
        self._access_token: Optional[str] = None
        self._token_expires_at: float = 0.0
        self._lock = asyncio.Lock()

    # ---------- OAuth ----------
    async def _fetch_token(self) -> str:
        """Получает новый access_token по client_id/client_secret."""
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "RqUID": str(uuid.uuid4()),
        }
        data = {
            "scope": "GIGACHAT_API_PERS",
            "grant_type": "client_credentials",
        }
        auth = aiohttp.BasicAuth(
            settings.gigachat_client_id, settings.gigachat_client_secret
        )

        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            try:
                async with session.post(
                    settings.gigachat_auth_url, headers=headers, data=data, auth=auth
                ) as resp:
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
        # expires_at — миллисекунды Unix (по документации GigaChat)
        if expires_at:
            self._token_expires_at = expires_at / 1000.0
        else:
            self._token_expires_at = time.time() + settings.gigachat_token_ttl

        logger.info("GigaChat token refreshed, TTL=%ss", int(self._token_expires_at - time.time()))
        return token

    async def _get_token(self) -> str:
        """Возвращает валидный токен (обновляет при необходимости)."""
        async with self._lock:
            now = time.time()
            # Обновляем за 60 секунд до истечения
            if self._access_token is None or now >= (self._token_expires_at - 60):
                await self._fetch_token()
            return self._access_token  # type: ignore[return-value]

    # ---------- Chat ----------
    async def chat(
        self,
        messages: list[dict[str, Any]],
        model: Optional[str] = None,
        temperature: float = 0.6,
        max_tokens: int = 1500,
    ) -> str:
        """
        Отправляет запрос в GigaChat /chat/completions.
        messages — в формате OpenAI: [{"role": "user", "content": "..."}].
        Для изображений content — список [{"type":"text",...},{"type":"image_url",...}].
        """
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
        async with aiohttp.ClientSession(timeout=timeout) as session:
            try:
                async with session.post(url, headers=headers, json=payload) as resp:
                    if resp.status == 401:
                        # Токен протух — обновим и повторим один раз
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

    async def _parse_response(self, resp: aiohttp.ClientResponse) -> str:
        if resp.status != 200:
            body = await resp.text()
            logger.error("GigaChat chat failed: %s %s", resp.status, body[:500])
            raise AIAdapterError(f"Chat failed: {resp.status}")

        data = await resp.json()
        try:
            choices = data["choices"]
            content = choices[0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            logger.error("GigaChat parse error: %s; payload=%s", e, str(data)[:500])
            raise AIAdapterError(f"Parse error: {e}") from e

        # usage (для учёта токенов)
        usage = data.get("usage", {})
        logger.debug(
            "GigaChat OK: prompt=%s completion=%s total=%s",
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
            usage.get("total_tokens"),
        )
        return content.strip()

    async def chat_with_image(
        self,
        text: str,
        image_bytes: bytes,
        model: Optional[str] = None,
    ) -> str:
        """
        Мультимодальный запрос: текст + изображение.
        GigaChat принимает изображение в base64.
        """
        import base64

        model = model or settings.gigachat_model_vision
        b64 = base64.b64encode(image_bytes).decode("ascii")
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": text},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                    },
                ],
            }
        ]
        return await self.chat(messages=messages, model=model)


# Глобальный синглтон
adapter = GigaChatAdapter()