# 🎣 FishMind AI — Контекст проекта

> Файл-«карта» проекта. Обновляется после каждого этапа разработки.
> Код — в файлах проекта; здесь — решения, структура и статус.
> Последнее обновление: <дата> | Версия: 1.0

---

## 1. Что это за проект

**FishMind AI** — Telegram-бот с AI-помощником для рыболовов (Россия).
Единый свободный чат: пользователь пишет текстом или отправляет фото,
AI-оркестратор сам определяет сценарий и отвечает.

**Ключевые документы (исходники):**
- `рыбалка тех задание.docx` — основное ТЗ (архитектура, согласие на ПД, платежи, админка).
- `FishMind_AI_svodny_document.docx` — сводная концепция (AI-сценарии, реклама, тарифы, MVP-план).

---

## 2. Зафиксированные решения (НЕ пересматриваем без причины)

| Вопрос | Решение | Обоснование |
|---|---|---|
| AI-провайдер | **GigaChat** (Сбер) | Выбор заказчика |
| Погодный API | **Open-Meteo** | Бесплатно, без ключа, есть геокодинг |
| Основной платёж | **ЮKassa** (через внешний сайт + webhook) | По ТЗ — основной канал |
| Telegram Stars | **Заготовка** (модуль есть, не активирован) | По решению заказчика — «пока не заморачиваемся» |
| Тариф | **FREE (0 ₽) / PRO (499 ₽ / 30 дней)** | По ТЗ |
| Бонус первой покупки | **+14 дней** (итого 44) | По ТЗ, поле `first_purchase_bonus_used` |
| Админка | **Внутри бота**, отдельная панель для `ADMIN_TELEGRAM_IDS` | По решению заказчика |
| Хостинг | **BotHost** (бот + PostgreSQL) | По ТЗ |
| Согласие на ПД | **Обязательно**, `REQUIRE_PERSONAL_DATA_CONSENT=True` | По ТЗ, п. 3 |
| Фото | Храним только `file_id` Telegram, файлы не качаем | Экономия + чистое удаление данных |
| Инфраструктура | Без Docker / Redis / Kubernetes / Alembic | По ТЗ |
| Структура | Один Python-проект, модульный монолит | По ТЗ и сводному документу |

---

## 3. Технологический стек

| Компонент | Технология |
|---|---|
| Язык | Python 3.12+ |
| IDE | Visual Studio Code (Windows) |
| Telegram | aiogram 3.15 |
| БД | PostgreSQL (BotHost) |
| ORM | SQLAlchemy 2 (async) |
| Драйвер | asyncpg |
| Конфиг | pydantic-settings |
| HTTP | aiohttp |
| Планировщик | APScheduler |
| FastAPI | webhook ЮKassa |
| AI | GigaChat API (OAuth2) |
| Погода | Open-Meteo |

---

## 4. Структура проекта (карта файлов)
fishmind_ai/
├── .env # секреты локально (в .gitignore)
├── .env.example # шаблон переменных
├── .gitignore
├── CONTEXT.md # ← этот файл
├── requirements.txt
├── README.md
├── run.py # точка входа
│
├── app/
│ ├── config.py # pydantic-settings, все настройки
│ ├── constants.py # enum-ы, дефолтные тексты, версии документов
│ │
│ ├── database/
│ │ ├── base.py # DeclarativeBase + миксины
│ │ ├── engine.py # async engine + sessionmaker
│ │ ├── models.py # ВСЕ модели
│ │ └── init_db.py # create_all + close
│ │
│ ├── middlewares/ # [этап 4]
│ ├── filters/ # [этап 4]
│ ├── states/ # [этап 11]
│ ├── keyboards/ # [этап 5]
│ ├── handlers/ # [этапы 6-14]
│ ├── services/ # бизнес-логика
│ │ ├── ai/ # [этап 8-9]
│ │ └── payments/ # [этап 13]
│ ├── utils/
│ │ ├── logger.py
│ │ ├── texts.py # [этап 7]
│ │ └── validators.py # [этап 7]
│ └── admin/
│ └── api.py # FastAPI webhook [этап 13]
│
├── sql/
│ └── schema_v1.sql # ручной DDL
│
└── storage/ # локальные файлы (не используется для фото)

---

## 5. Статус по этапам

| № | Этап | Статус | Файлы | Коммит |
|---|------|--------|-------|--------|
| 1 | Архитектура + requirements + gitignore | ✅ | структура, `requirements.txt`, `.gitignore` | ✅ |
| 2 | Конфиг, константы, логирование | ✅ | `.env`, `.env.example`, `config.py`, `constants.py`, `utils/logger.py` | ✅ |
| 3 | База данных: модели + init | ✅ | `database/base.py`, `engine.py`, `models.py`, `init_db.py`, `sql/schema_v1.sql` | ✅ |
| 4 | Middlewares + фильтры | ⏳ | `middlewares/*`, `filters/*` | — |
| 5 | Клавиатуры | ⏳ | `keyboards/*` | — |
| 6 | Согласие на ПД | ⏳ | `consent_service.py`, `start.py`, `consent.py` | — |
| 7 | Меню, профиль, удаление | ⏳ | `menu.py`, `profile.py`, `user_service.py` | — |
| 8 | AI-адаптер GigaChat + оркестратор | ⏳ | `services/ai/*` | — |
| 9 | AI-чат + история | ⏳ | `ai_chat.py`, `history.py`, `history_service.py` | — |
| 10 | Погода Open-Meteo | ⏳ | `weather_service.py` | — |
| 11 | Дневник (FSM) | ⏳ | `diary.py`, `diary_service.py`, `states/diary_states.py` | — |
| 12 | Тарифы, лимиты, подписка | ⏳ | `tariffs.py`, `limits_service.py`, `subscription_service.py` | — |
| 13 | ЮKassa + Stars (заготовка) + webhook | ⏳ | `payments.py`, `payments/*`, `admin/api.py` | — |
| 14 | Админ-панель, реклама, `run.py` | ⏳ | `admin.py`, `advertising_service.py`, `run.py` | — |

---

## 6. Схема БД (ключевые таблицы)

| Таблица | Назначение |
|---|---|
| `users` | Пользователи Telegram |
| `user_profiles` | Регион, опыт, предпочтения |
| `user_consents` | История согласий (accepted/rejected/revoked) — **не перезаписывается** |
| `subscriptions` | Тариф, срок, `first_purchase_bonus_used` |
| `payments` | Платежи (ЮKassa / Stars), `external_id` |
| `ai_usage` | Учёт каждого AI-запроса |
| `ai_conversations` / `ai_messages` | Диалоги и сообщения |
| `fishing_sessions` / `catches` | Дневник рыбалки |
| `fish_species` | Справочник рыб |
| `advertisers` / `ad_campaigns` / `ad_clicks` | Реклама (вариант А) |
| `prompt_templates` / `settings` | Промпты и настройки для админки |

Полный DDL — в `sql/schema_v1.sql`.

---

## 7. Переменные окружения (ключевые)

Задаются в `.env` локально и **в панели BotHost** в продакшене:

- `BOT_TOKEN`, `ADMIN_TELEGRAM_IDS`
- `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` (или `DB_URL`)
- `REQUIRE_PERSONAL_DATA_CONSENT`, `PRIVACY_POLICY_URL`, `PERSONAL_DATA_CONSENT_URL`, версии
- `GIGACHAT_CLIENT_ID`, `GIGACHAT_CLIENT_SECRET`, `GIGACHAT_MODEL_TEXT`, `GIGACHAT_MODEL_VISION`
- `PRO_PRICE_RUB=499`, `PRO_DURATION_DAYS=30`, `FIRST_PURCHASE_BONUS_DAYS=14`
- Лимиты FREE/PRO
- `YOOKASSA_SHOP_ID`, `YOOKASSA_SECRET_KEY`, `YOOKASSA_RETURN_URL`, `YOOKASSA_WEBHOOK_SECRET`
- `STARS_PRICE_PRO` (заготовка)
- `LOG_LEVEL`

Полный список — в `.env.example`.

---

## 8. Известные ограничения / TODO

- [ ] Telegram Stars — только заготовка, не активирован.
- [ ] PREMIUM — задел в `PlanType`, не используется.
- [ ] Реклама — только вариант А (управляемая ссылка); B/C — в будущем.
- [ ] Геокодинг Open-Meteo — базовый; для сложных водоёмов нужен уточняющий вопрос.
- [ ] APScheduler — «мягкие» задачи, не критичные (BotHost shared).
- [ ] Alembic не используется (по ТЗ); при изменении схемы — `sql/schema_v*.sql` вручную.

---

## 9. Как обновлять этот файл

После каждого этапа:
1. Отметить этап ✅ в таблице раздела 5.
2. Добавить/уточнить решения в разделе 2 (если появились новые).
3. Обновить карту файлов (раздел 4), если добавились новые.
4. Добавить пункты в «Известные ограничения» (раздел 8), если появились.
5. Обновить дату в шапке.

---

## 10. Полезные команды

```powershell
# Активировать venv (Windows)
.\.venv\Scripts\Activate.ps1

# Установить зависимости
pip install -r requirements.txt

# Запустить бота (после этапа 14)
python run.py

# Проверить синтаксис всех файлов
python -m compileall app

---

## 🔄 Дальнейший рабочий процесс

После **каждого** этапа я буду выдавать:

1. **Полный код новых файлов** (как раньше).
2. **Блок обновления `CONTEXT.md`** — что именно добавить/изменить (в виде diff-фрагментов, чтобы вы быстро вставили).
3. **Команду для коммита** (git add/commit) — с осмысленным сообщением.

Пример для этапа 4:

```powershell
git add app/middlewares/ app/filters/ CONTEXT.md
git commit -m "feat(middlewares): db session middleware, throttling, consent/admin filters"
### БД BotHost (актуальные параметры)
- Хост: node1.pghost.ru
- Порт: 16410
- БД: bothost_db_62d5b402807e
- Пользователь: bothost_db_62d5b402807e
- Пароль хранится ТОЛЬКО в .env (локально) и в панели BotHost (продакшен).
- В коде используется 5 переменных: DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME.
- Альтернатива — DB_URL с префиксом postgresql+asyncpg:// (поддержано в config.py).

### Безопасность
- .env добавлен в .gitignore, в репозиторий не попадает.
- На BotHost переменные задаются в панели Environment (галочка Secret для пароля).
│   ├── middlewares/
│   │   ├── db_middleware.py   # AsyncSession в data["session"]
│   │   └── throttling.py      # антифлуд (in-memory)
│   ├── filters/
│   │   ├── consent_filter.py  # HasConsentFilter
│   │   └── admin_filter.py    # IsAdminFilter
| 4 | Middlewares + фильтры | ✅ | middlewares/*, filters/* | ✅ |

---

## 🗂 Этап 5 — Клавиатуры (✅ завершён)

**Файлы:**
- `app/keyboards/common.py` — главное меню (Reply), отмена, «Назад» (Inline).
- `app/keyboards/consent.py` — экран согласия: 2 ссылки + «Принимаю» / «Не принимаю».
- `app/keyboards/profile.py` — настройки профиля + подтверждение удаления данных.
- `app/keyboards/diary.py` — меню дневника + отмена.
- `app/keyboards/tariffs.py` — тарифы + выбор способа оплаты (ЮKassa / Stars).
- `app/keyboards/admin.py` — меню админ-панели + «Назад».

**Ключевые callback_data (префиксы):**
- `consent:*` — согласие на ПД
- `profile:*` — действия профиля
- `diary:*` — действия дневника
- `tariff:*` — тарифы
- `pay:*` — оплата
- `admin:*` — админка

**Статус:** ✅ завершён. Коммит: `feat(keyboards): all keyboards for menus, profile, diary, tariffs, admin`.

---

## 🗂 Этап 6 — Согласие на обработку ПД (✅ завершён)

**Файлы:**
- `app/services/consent_service.py` — история согласий (accepted/rejected/revoked), проверка активного согласия, создание user+profile+subscription.
- `app/handlers/start.py` — `/start`: если требуется согласие и его нет — экран согласия; иначе — главное меню.
- `app/handlers/consent.py` — обработка кнопок «Принимаю» / «Не принимаю».

**Логика:**
- Каждое событие — **новый ряд** в `user_consents` (без перезаписи).
- Фиксируются: `consent_version`, `policy_version`, `consent_url`, `policy_url`, `created_at`.
- `REQUIRE_PERSONAL_DATA_CONSENT=False` → экран согласия не показывается (ТЗ п. 3.4).
- При «Не принимаю» — запись `rejected`, функции заблокированы (фильтр `HasConsentFilter` из этапа 4).

**Статус:** ✅ завершён. Коммит: `feat(consent): personal data consent flow (accepted/rejected/revoked)`.

---

## 📝 Памятка: ссылки на документы ПД

**Где задаются:**
- Локально — `.env`: `PRIVACY_POLICY_URL`, `PERSONAL_DATA_CONSENT_URL`, `PRIVACY_POLICY_VERSION`, `PERSONAL_DATA_CONSENT_VERSION`.
- Продакшен — панель BotHost → Environment (те же ключи).

**Где используются:**
- `app/keyboards/consent.py` — кнопки-ссылки на документы.
- `app/services/consent_service.py` — фиксирует URL и версию в момент принятия (ТЗ п. 3.5).

**Отключение согласия:**
- `REQUIRE_PERSONAL_DATA_CONSENT=False` в `.env` / BotHost.
- Технически экран согласия скрывается, но юридическая обязанность оператора ПД сохраняется (ТЗ п. 3.4).

---

## 🔄 Правка этапа 7 — `menu.py` (полный)

**Правило с этого момента:** при любом изменении файла выдаётся его полный код (без «замените функцию»).

**`app/handlers/menu.py`** — все хендлеры принимают `session: AsyncSession` из middleware. `menu_profile` делегирует в `app.handlers.profile.show_profile(message, session=session)`. Кнопки дневника/истории/тарифов — заглушки.

---

## 🗂 Этап 8 — AI: адаптер GigaChat, оркестратор, сценарии (✅ завершён)

**Файлы:**
- `app/services/ai/prompts.py` — базовый системный промпт + промпты по сценариям (`fishing_expert`, `tackle_expert`, `shopping_expert`, `photo_expert`, `education_expert`, `product_comparison`, `general`). Жёсткие ограничения достоверности (ТЗ п. 6.3, сводный документ раздел 4).
- `app/services/ai/scenarios.py` — `detect_scenario(text, has_photo)` по ключевым словам, приоритет: photo > comparison > shopping > tackle > education > fishing > general.
- `app/services/ai/adapter.py` — `GigaChatAdapter`: OAuth2 (`/oauth`), кэш токена в памяти (без Redis), `/chat/completions`, текст + изображение (base64), повтор при 401. Синглтон `adapter`.
- `app/services/ai/orchestrator.py` — `process_text(...)` и `process_photo(...)`: определяют сценарий, собирают системный промпт + контекст профиля, вызывают адаптер, возвращают `(scenario, answer)`.

**Ошибки:**
- `AIAdapterError` — сеть/авторизация/парсинг.
- `OrchestratorError` — обёртка для хендлеров.

**Зависимости:** `aiohttp` (уже в `requirements.txt`).
**Переменные `.env` / BotHost:** `GIGACHAT_CLIENT_ID`, `GIGACHAT_CLIENT_SECRET`, `GIGACHAT_MODEL_TEXT`, `GIGACHAT_MODEL_VISION`, `GIGACHAT_TOKEN_TTL`.

**Статус:** ✅ завершён (сервисный слой; подключение к Telegram — этап 9).

---

## 🗂 Этап 9 — AI-чат, история (✅ завершён)

**Файлы:**
- `app/services/history_service.py` — `get_or_create_active_conversation`, `add_message`, `list_conversations`, `get_conversation`, `get_recent_messages`, `delete_conversation`.
- `app/services/ai/limits.py` — упрощённая проверка лимитов на этапе 9: `check_limit`, `record_usage`, `get_user_plan`, `get_today_ai_count`, `get_daily_limit`. **Полный `limits_service` — этап 12.**
- `app/handlers/ai_chat.py` — `handle_text` (любой текст) + `handle_photo` (фото). Проверка лимита → сохранение user-сообщения → оркестратор → сохранение assistant-сообщения → `ai_usage`.
- `app/handlers/history.py` — список диалогов, просмотр, удаление, «Продолжить диалог».
- `run.py` — обновлён: подключены `history` и `ai_chat`.

**Ключевые правила:**
- `ai_chat` подключается **последним** (иначе перехватит кнопки меню).
- `handle_text` пропускает сообщения-кнопки главного меню (через `_is_main_menu_button`).
- Контекст LLM: последние 8 сообщений текста / 6 для фото.
- Лимит проверяется **до** запроса к AI; при ошибке провайдера запись `success=False` — не списывается как успешный (ТЗ п. 8.5).
- Ответ обрезается до 4000 символов (лимит Telegram).

**Заглушки:** лимиты FREE/PRO используются из `settings` (этап 12 сделает их изменяемыми через админку).

**Статус:** ✅ завершён.
## Исправление SSL GigaChat (PowerShell)

**Ошибка:** `Invoke-WebRequest : Не удается привязать параметр "WebSession"` — `curl` в PowerShell это псевдоним, нужно использовать `curl.exe`.

**Правильная команда:**
```powershell
curl.exe -k "https://gu-st.ru/content/lending/russian_trusted_root_ca_pem.crt" -w "`n" >> $(python -m certifi)

---

## 🐛 Исправление: ложное «лимит исчерпан»

**Причина:** `get_today_ai_count` считал все записи `ai_usage`, включая `success=false` (неудачные попытки из-за SSL-ошибки). Они «съедали» лимит.

**Решение:** в `limits.py` добавлено `AIUsage.success.is_(True)` — считаются только успешные запросы. Неудачные пишутся в `ai_usage` для аудита, но лимит не расходуют (ТЗ п. 8.5).

**Очистка старых записей:**
```sql
DELETE FROM ai_usage WHERE user_id = <ID> AND success = false AND created_at >= NOW() - INTERVAL '1 day';

---

## 🔑 GigaChat Auth — Authorization Key (этап 8+)

**Причина ошибки `Can't decode 'Authorization' header`:** для OAuth нужен готовый **Authorization Key** (Base64 из личного кабинета), а не перекодированные Client ID + Secret.

**Переменные `.env` / BotHost:**
- `GIGACHAT_AUTH_KEY` — основной (приоритет).
- `GIGACHAT_CLIENT_ID` + `GIGACHAT_CLIENT_SECRET` — fallback (BasicAuth с `.strip()`).
- `GIGACHAT_SCOPE` — по умолчанию `GIGACHAT_API_PERS` (для физлиц) / `GIGACHAT_API_CORP` (для юрлиц).

**Файлы:**
- `app/config.py` — добавлено `gigachat_auth_key`, `gigachat_scope`.
- `app/services/ai/adapter.py` — `_fetch_token`: приоритет Authorization Key, fallback BasicAuth. SSL-контекст `certs/russian_ca.crt`.

**Логи при успехе:** `GigaChat token refreshed, TTL=...`.

---

## 🗂 Этап 10 — Погодный сервис Open-Meteo (✅ завершён)

**Файлы:**
- `app/services/weather_service.py` — геокодинг (`geocode`), прогноз (`get_forecast`), кэш в памяти (TTL из `WEATHER_CACHE_TTL`), форматирование для AI (`format_forecast_for_ai`), обёртка `get_weather_for_request(city, date)`. Классы `GeoLocation`, `WeatherForecast`, `WeatherError`.
- `app/services/ai/orchestrator.py` — обновлён: для `fishing_expert` извлекает дату (`_extract_date`: сегодня/завтра/послезавтра, YYYY-MM-DD, DD.MM(.YYYY)) и место (`_extract_location`: после предлогов «под/в/на/около», fallback — регион профиля), запрашивает погоду, вставляет блок в системный промпт.
- Если погода недоступна — в промпт добавляется инструкция «честно скажи, не выдумывай».

**Переменные `.env` / BotHost:**
- `WEATHER_FORECAST_URL`, `WEATHER_GEOCODE_URL`, `WEATHER_CACHE_TTL` (уже есть в `.env.example`).

**Логика (ТЗ п. 7):**
- Погодные данные получаются **до** AI; AI не выдумывает погоду.
- Для `fishing_expert` без даты/места — AI уточняет у пользователя.
- Кэш в памяти (без Redis).

**Статус:** ✅ завершён.

---

## 🔄 Правка этапа 10 — полные файлы (weather_service, orchestrator, ai_chat)

**`app/services/weather_service.py`:**
- `_build_candidates(city)` — варианты написания (падежи, дефис/пробел).
- `geocode()` — перебирает кандидатов, логирует `Geocode OK` / `Geocode: city not found`.
- `get_forecast()` — логирует `Forecast OK` / `Forecast failed`.

**`app/services/ai/orchestrator.py`:**
- `_resolve_location()` возвращает `GeoLocation` (а не tuple).
- Если место не найдено — **детерминированный ответ** «Уточните место», без похода в AI.
- Если дата не указана — **детерминированный ответ** «Укажите дату».
- Если погода недоступна — **детерминированный ответ**, без AI.
- AI вызывается только когда место и дата подтверждены.

**`app/handlers/ai_chat.py`:**
- Импорт `markdown_to_html` из `app.utils.markdown`.
- Ответ AI проходит через `markdown_to_html(...)` перед `message.answer(...)`.
- `###`, `**`, `*` больше не отображаются как текст.

**Требуется:** файл `app/utils/markdown.py` (создан ранее).

---

## 🗂 Этап 14 (часть 1) — Админ-панель и белый список PRO (✅ завершён)

**Возможности:**
- Админ-панель доступна по команде `/admin` (только для ID из `ADMIN_TELEGRAM_IDS`).
- Раздел «Пользователи (PRO)» — просмотр списка текущих PRO.
- Добавление PRO по Telegram ID на 30 дней (кнопка «➕ Добавить PRO по ID»).
- Снятие PRO по Telegram ID (кнопка «➖ Убрать PRO по ID»).

**Логика:**
- `grant_pro_by_telegram_id(session, tg_id, days=30)` — выдает PRO, продлевает, если уже был.
- `revoke_pro_by_telegram_id(session, tg_id)` — переводит на FREE.
- `get_all_pro_users(session)` — список активных PRO.

**Файлы:**
- `app/handlers/admin.py` — роутер с FSM для добавления/удаления по ID.
- `app/keyboards/admin.py` — клавиатуры админки.
- `app/services/user_service.py` — функции `grant_pro...`, `revoke_pro...`.
- `run.py` — подключен `admin_mod.router`.

**Особенность:** пользователь должен хотя бы раз нажать `/start` (создать запись в БД), чтобы ему можно было выдать PRO.

---

## 🔄 Правка — полные файлы `config.py` и `user_service.py`

**`app/config.py`:**
- Добавлен `gigachat_scope` (default `GIGACHAT_API_PERS`) — на будущее для B2B/CORP.
- Структура не менялась, добавлено поле `gigachat_auth_key` (уже было).

**`app/services/user_service.py`:**
- Добавлен блок «УПРАВЛЕНИЕ PRO (БЕЛЫЙ СПИСОК ДЛЯ АДМИНА)»:
  - `grant_pro_by_telegram_id(session, telegram_id, days=30)` — выдаёт/продлевает PRO.
  - `revoke_pro_by_telegram_id(session, telegram_id)` — переводит на FREE.
  - `get_all_pro_users(session)` — список активных PRO (только не истёкшие, не deleted).
- Всё остальное (профиль, редактирование, `delete_all_user_data`) — без изменений.

**Логика продления:** если `expires_at > now` — прибавляем дни к текущей дате; иначе — от сегодня.

**Логи:** `grant_pro: telegram_id=... expires_at=...`, `revoke_pro: ... switched to FREE`.

---

## 🗂 Этап 14 — Полноценная админ-панель (✅)

**Изменения:**
1. **Бессрочный PRO:** `grant_pro_by_telegram_id` теперь ставит `expires_at = None`. `revoke_pro_by_telegram_id` переводит на FREE.
2. **Все пользователи:** `get_all_users()` возвращает последних 20 (с флагом `is_blocked`).
3. **Статистика:** `get_global_stats()` (всего юзеров, PRO, запросов, запросов за сегодня).
4. **Статистика по юзеру:** `get_user_stats()` (кол-во запросов, успешных, слов, последние 5 запросов).
5. **Модель User:** добавлено поле `is_blocked` (для отслеживания блокировки).

**Новые кнопки в админке:**
- 👥 Белый список (PRO) — просмотр, добавление, снятие.
- 👤 Все пользователи — список последних 20.
- 📊 Статистика — общие цифры.

**Файлы:**
- `app/database/models.py` — добавлено `User.is_blocked`.
- `app/services/user_service.py` — бессрочный PRO, `get_all_users`, `get_user_stats`, `get_global_stats`.
- `app/keyboards/admin.py` — новые кнопки.
- `app/handlers/admin.py` — полная логика.

---

## 🗂 Этап 14 (полная админка + стоимость GigaChat)

**Тарифы GigaChat для ИП/юрлиц (синхронно, ₽/1000 токенов):**
- Lite (GigaChat, GigaChat-2): 0.065 ₽
- Pro (GigaChat-Pro, GigaChat-2-Pro): 0.5 ₽
- Max (GigaChat-Max, GigaChat-2-Max): 0.65 ₽
- Источник: https://developers.sber.ru/docs/ru/gigachat/tariffs/legal-tariffs

**Изменения:**
- `adapter.py`: `chat()` и `chat_with_image()` возвращают `(text, usage)`.
- `orchestrator.py`: `process_text` / `process_photo` возвращают `(scenario, answer, usage)`.
- `ai_chat.py`: сохраняет `tokens_in`, `tokens_out` в `AIUsage`.
- `limits.py`: `record_usage` принимает `tokens_in`, `tokens_out`.
- `user_service.py`: `get_user_stats` считает токены и рубли (`cost_rub`), `get_global_stats` — общие токены.
- `keyboards/admin.py`: `admin_users_list_kb` (кнопки пользователей), `admin_user_detail_kb`.
- `handlers/admin.py`: карточка пользователя с запросами, токенами и стоимостью.

**Стоимость в карточке:** считается по тарифу Pro (0.5 ₽/1K), так как модель в `AIUsage` пока не сохраняется. Для точности по Lite/Max нужно добавить поле `model` в `AIUsage`.

---

## 🔄 Правка `user_service.py` — полный файл (этап 14)

**Исправлено:**
- `from sqlalchemy import case, delete, func, select, update` — добавлен `case`.
- `get_user_stats`: `func.case(...)` → `case((AIUsage.success.is_(True), 1), else_=0)`.
- `get_global_stats`: `func.sum(AIUsage.tokens_in) + func.sum(...)` обёрнуто в `func.coalesce(..., 0)`, чтобы не было `NULL` при отсутствии записей.

**Состав:**
- Чтение: `get_user`, `get_profile`, `get_subscription`, `get_all_users`.
- Редактирование: `set_region`, `set_experience`, `toggle_notifications`, `set_favorite_fish`, `set_preferred_methods`.
- Удаление: `delete_all_user_data`.
- PRO (бессрочный): `grant_pro_by_telegram_id` (`expires_at = None`), `revoke_pro_by_telegram_id`, `get_all_pro_users`.
- Статистика: `get_user_stats` (запросы + токены + `cost_rub` по тарифу Pro), `get_global_stats`.

**Тарифы GigaChat (₽ / 1000 токенов):** Lite 0.065, Pro 0.5, Max 0.65. Константа `PRICE_PER_1K_TOKENS`.

---

## 🗂 Этап 14 (Финал) — Полная админ-панель (✅)

**Реализовано:**
1. **Пользователи:** список кнопками, карточка с токенами/стоимостью, кнопка «Написать».
2. **PRO-белый список:** выдача/снятие бессрочного доступа.
3. **Статистика:** общие цифры, токены, запросы.
4. **Реклама (Вариант А):** добавление магазина/ссылки. Статистика кликов.
5. **Настройки:** просмотр промптов (редактирование — через FSM).
6. **Рассылка:** по аудиториям (all/pro/free), с отслеживанием блокировок (`is_blocked`).

**Файлы:**
- `app/services/advertising_service.py` — реклама.
- `app/services/settings_service.py` — настройки/промпты.
- `app/services/mailing_service.py` — рассылка с антифлудом.
- `app/keyboards/admin.py` — новые кнопки.
- `app/handlers/admin.py` — FSM для всех сценариев.

**Особенность рассылки:** при `TelegramForbiddenError` обновляется `User.is_blocked = True` (поле из модели).

---

## 🗂 Этап 14 (Финал) — Реклама, рассылка с фото, список рекламодателей

**Изменения в моделях:**
- `Advertiser.logo_file_id` (String, nullable) — file_id картинки для рассылки.
- `AdCampaign.keywords` (Text, JSON-список) — слова для совпадения с запросом.

**Сервисы:**
- `advertising_service.py`: `create_advertiser(name, url, keywords)`, `get_relevant_campaign(query_text)`, `record_ad_click`, `get_all_advertisers_with_stats`, `get_campaign_stats`.
- `mailing_service.py`: `send_mailing` с поддержкой `photo_file_id`, `button_text`, `button_url`. Inline-кнопка-ссылка.
- `keyboards/admin.py`: `admin_ads_menu_kb(advertisers)` (список кнопками), `admin_ad_detail_kb`, `admin_mailing_type_kb`.

**AI-чат:**
- После ответа AI в `handle_text` вызывается `get_relevant_campaign`. Если есть — отправляется второе сообщение с пометкой «Рекламное предложение» и inline-кнопкой `callback_data="ad:click:{id}"`.
- Хендлер `ad:click:` записывает клик в `AdClick`.

**Админка:**
- «📢 Реклама» → список рекламодателей кнопками → нажатие открывает статистику кликов (всего/сегодня).
- Добавление рекламодателя: имя → URL → ключевые слова через запятую.
- «📨 Рассылка»: выбор типа (текст/фото) → текст/фото → кнопка (опционально) → аудитория → отправка.

**SQL для BotHost (обязательно):**
```sql
ALTER TABLE advertisers ADD COLUMN IF NOT EXISTS logo_file_id VARCHAR(256);
ALTER TABLE ad_campaigns ADD COLUMN IF NOT EXISTS keywords TEXT;

---

## 🗂 Этап 14 — Управление рекламой (вкл/выкл/удалить) — ФИНАЛ

**`app/services/advertising_service.py`:**
- `get_campaign(campaign_id)` — получить кампанию по ID.
- `toggle_campaign_status(campaign_id)` — переключает `is_active` у кампании и магазина, возвращает новый статус.
- `delete_campaign(campaign_id)` — удаляет кампанию; если у магазина больше нет других кампаний, удаляет и его.

**`app/keyboards/admin.py`:**
- `admin_ads_menu_kb(advertisers)` — список рекламодателей с иконкой 🟢/🔴 (статус).
- `admin_ad_detail_kb(campaign_id, is_active)` — кнопки: ⏸ Выключить / ▶️ Включить, 🗑 Удалить, 🔄 Обновить, ◀️ К списку.
- `admin_ad_delete_confirm_kb(campaign_id)` — подтверждение удаления.

**`app/handlers/admin.py`:**
- `cb_ad_detail` — карточка кампании со статусом и статистикой.
- `cb_ad_toggle` — переключает статус.
- `cb_ad_delete_confirm` — запрос подтверждения.
- `cb_ad_delete` — удаление.

**Логика:**
- Выключенная кампания не показывается (фильтр `is_active=True` в `get_relevant_campaign`).
- При удалении кампании удаляется и магазин, если у него нет других кампаний.

---

## 📌 Отложенные задачи (зафиксировано)

**Админка (доделать позже):**
- Редактор промптов и текстов через бота (кнопка «⚙️ Настройки» — заглушка).
- Редактор лимитов FREE/PRO (сейчас в `.env`).
- Раздел «Ошибки интеграций» (AI/Погода/Платежи).
- Управление ссылками на документы ПД.
- Раздел «Платежи» (после подключения ЮKassa).

**Оплата (отложено до финала):**
- ЮKassa: создание платежа, webhook, выдача PRO.
- Telegram Stars (заготовка уже есть).

---

## 🗂 Этап 11 — Часовой пояс, Профиль, Дневник, Поддержка (✅)

**SQL-миграция (выполнить на BotHost):**
```sql
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS timezone VARCHAR(64);


---

## 🗂 Этап 11.5 — Дневник (фикс), Поддержка (ответ), История, Рыбы, Способы ловли, Тарифы, Платежи

**Исправления:**
- `diary.py`: `_safe_edit` (try/except) — кнопка «◀️ Назад» и «❌ Отмена» больше не падают с `message is not modified`.
- `support.py`: админу приходит обращение с inline-кнопкой «✉️ Ответить» (`support:reply:{user_id}`). Админ вводит ответ (FSM) → сообщение уходит пользователю.

**Новые функции:**
- `profile.py`: любимые рыбы (multi-select inline), способы ловли (multi-select inline), тариф (экран + заглушка оплаты), история платежей (список из `payments`).
- `user_service.py`: `add_favorite_fish`, `remove_favorite_fish`, `add_preferred_method`, `remove_preferred_method`, `get_payments`.
- `keyboards/profile.py`: `fish_kb`, `methods_kb`, `tariffs_kb`, `payments_back_kb`.

**История запросов:**
- `history.py`: полный код (список, просмотр, удаление, «Продолжить»).

**Файлы:**
- `app/handlers/diary.py`, `app/handlers/support.py`, `app/handlers/profile.py`, `app/handlers/history.py`
- `app/services/user_service.py`, `app/keyboards/profile.py`

---

## 💰 Тарифы и бонусы (зафиксировано для платежей)

**PRO 30 дней — 499 ₽**
- Дни: 30
- Бонус первой покупки: +14 дней (итого 44)
- Константы: `PRO_30D_PRICE=499`, `PRO_30D_DAYS=30`, `PRO_30D_BONUS_FIRST=14`
- Env: `PRO_PRICE_RUB`, `PRO_DURATION_DAYS`, `FIRST_PURCHASE_BONUS_DAYS`

**PRO 180 дней — 2500 ₽**
- Дни: 180
- Бонус первой покупки: +30 дней (итого 210)
- Выгода: 2994 − 2500 = 494 ₽ (≈16.5%) — функция `calc_6m_discount()`
- Константы: `PRO_180D_PRICE=2500`, `PRO_180D_DAYS=180`, `PRO_180D_BONUS_FIRST=30`
- Env: `PRO_6M_PRICE_RUB`, `PRO_6M_DURATION_DAYS`, `FIRST_PURCHASE_BONUS_6M_DAYS`

**Где отображается:**
- «👤 Мой профиль» → «⭐ Тариф» (`profile:tariff`)
- «⭐ Тарифы» в главном меню (`menu_tariffs`)

**При настройке платежей (ЮKassa):**
- Использовать `settings.pro_price_rub`, `settings.pro_6m_price_rub`.
- При успешной оплате: начислять `duration + bonus`, если `first_purchase_bonus_used == False`; затем ставить `first_purchase_bonus_used = True`.
- В `Payment.description` писать «PRO 30 дней» / «PRO 180 дней».

---

## 🐛 Исправление: фотоанализ GigaChat (invalid JSON syntax)

**Причина:** GigaChat не принимает изображения в формате OpenAI `image_url` с base64. Нужно загрузить файл в хранилище через `POST /files` и передать `id` в `attachments` сообщения.

**Решение в `adapter.py`:**
- `upload_file(image_bytes)` — `POST /files`, возвращает `file_id`.
- `chat_with_image` — загружает файл → `messages: [{role, content, attachments: [file_id]}]` → `chat()`.
- `delete_file(file_id)` — удаляет файл из хранилища после ответа (чтобы не копились).

**Модель Vision:** `GigaChat-2-Pro` или `GigaChat-2-Max` (в `.env`: `GIGACHAT_MODEL_VISION`).

**Логи при успехе:** `GigaChat file uploaded: <uuid> (image/jpeg)`.

**Файл:** `app/services/ai/adapter.py` — полный код обновлён.

---

## 🗂 Этап 12 — Уведомления (напоминания, погода, подписка)

**Новые файлы:**
- `app/services/notification_service.py`:
  - `send_fishing_reminders(bot)` — за 1 день до даты из `fishing_sessions` (08:00 локального времени).
  - `send_morning_weather(bot)` — прогноз погоды для региона профиля (08:00 локального времени).
  - `send_subscription_reminders(bot)` — за 3 дня до окончания PRO; при истечении — перевод на FREE + уведомление.
  - Учитывает `UserProfile.timezone` и `notifications_enabled`.
- `app/scheduler.py` — APScheduler, задача `hourly_notifications` (каждый час в :00).
- `run.py` — планировщик запускается вместе с ботом, останавливается при завершении.

**Логика:**
- Уведомления — только пользователям с `notifications_enabled=True`.
- Рассылка (админка) — всем (как было), без фильтра по `notifications_enabled`.
- Часовой пояс — из `user_profiles.timezone` (по умолчанию UTC).
- Подписка: `days_left == 3` → напоминание; `expires_at < now` → перевод на FREE + уведомление.

**Зависимость:** `tzdata` (для `zoneinfo` на BotHost).

**Тесты:**
- Дневник с датой «завтра» → утром напоминание.
- Профиль с регионом → утром прогноз.
- PRO с `expires_at` через 3 дня → напоминание.

---

## 🐛 Исправление: `ImportError: get_weather_for_request`

**Причина:** при последнем обновлении `weather_service.py` (нормализация падежей) функция-обёртка `get_weather_for_request` была потеряна.

**Решение:** добавлена в конец `weather_service.py`:

```python
async def get_weather_for_request(city: str, date: str) -> Optional[WeatherForecast]:
    loc = await geocode(city)
    if loc is None:
        return None
    return await get_forecast(loc, date)

---

## 🔔 Детальные уведомления + заметка о прокси

**Уведомления:**
- `UserProfile`: `weather_notifications_enabled`, `weather_notify_time`, `fishing_reminders_enabled`, `fishing_reminder_time`.
- Подписка — всегда вкл (не переключается).
- В профиле: «🔔 Уведомления» → детальное меню (`notifications_kb`).
- Выбор времени: `08:00`, `09:00`, `12:00`, `18:00`, `20:00`.
- `notification_service.py` учитывает новые поля при отправке.

**SQL-миграция:**
```sql
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS weather_notifications_enabled BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS weather_notify_time VARCHAR(5) NOT NULL DEFAULT '08:00';
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS fishing_reminders_enabled BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS fishing_reminder_time VARCHAR(5) NOT NULL DEFAULT '08:00';

---

## 🔄 Правка: убрана строка «Подписка: всегда вкл»

**`app/keyboards/profile.py`:** из `notifications_kb` удалена кнопка `profile:notif:sub_info`.

**`app/handlers/profile.py`:**
- из текста `cb_notif_menu` удалена строка «⏳ Окончание подписки: всегда вкл»;
- удалён хендлер `cb_notif_sub_info`.

**Подписка продолжает работать** (уведомления за 3 дня и при истечении — в `notification_service.py`), просто пользователю эта строка не показывается.
# 🛠 Этап 14.5 — Стоимость по моделям, TZ в админке, статистика недели/месяца

**SQL-миграция (BotHost):**
```sql
ALTER TABLE ai_usage ADD COLUMN IF NOT EXISTS model VARCHAR(64);

Изменения:

    models.py → AIUsage.model (String(64), nullable).

    adapter.py → _parse_response добавляет usage["model"] = data.get("model") or model.

    limits.py → record_usage(..., model: Optional[str] = None).

    ai_chat.py → передаёт model=usage.get("model") в record_usage.

    user_service.py:

        _calc_cost(tokens, model) — стоимость по модели (fallback Pro).

        get_user_stats — стоимость по моделям.

        get_global_stats — total_cost_rub, week_*, month_*.

    admin.py:

        cb_stats — стоимость за всё / 7 дней / 30 дней.

        cb_user_detail — время в TZ пользователя (ZoneInfo(profile.timezone)), строка «Часовой пояс».

---

## 🧠 Улучшение промптов и гибкая логика оркестратора

**Проблема:**
- Любой запрос про рыбалку уходил в жёсткую блокировку «место понял → укажите дату».
- AI выдумывал ареалы (карп в Карелии).

**Решение в `orchestrator.py`:**
- `_is_reference_question(text)` — справочные вопросы («водится ли», «ареал», «какая рыба») **не блокируются** и не требуют даты.
- `_wants_forecast(text)` — прогноз/подготовка определяются по ключевым словам («завтра», «прогноз», «клёв», «поеду» и т.п.) или явной дате.
- Погода запрашивается **только** если `wants_forecast` и есть место+дата.
- Для справочных вопросов в промпт добавляется инструкция «не требуй дату, отвечай фактами».

**Решение в `prompts.py`:**
- Добавлен блок «ПРО АРЕАЛЫ И ГЕОГРАФИЮ»: не выдумывать, честно говорить «не водится», предлагать альтернативы.
- Уточнено: дату/место требовать **только** для прогноза/подготовки, не для справочных вопросов.
- В `fishing_expert` — явное разделение: справочный вопрос vs прогноз на дату.

**Файлы (полные):** `app/services/ai/orchestrator.py`, `app/services/ai/prompts.py`.

---

## 🐛 Исправление: геокодинг через Nominatim (кириллица)

**Проблема:**
- Open-Meteo Geocoding плохо работает с русскими топонимами: «Карелия» → Karelia (Индия), «Миасс» → не найдено.

**Решение (`weather_service.py`):**
- `_geocode_nominatim(city)` — fallback через Nominatim (OpenStreetMap).
- В `geocode()`: если Open-Meteo вернул пусто **или** страна результата не Россия/СНГ (`_RU_COUNTRIES`) — идём в Nominatim.
- Кэш: `geo:{city}:nominatim`.

**Ожидаемый результат:**
- «Карелия» → Карелия (Россия), а не Индия.
- «Миасс» → Миасс (Челябинская область).
- «Санкт-Петербург» → СПб (Россия).

---

## 🐛 Убрал `_KNOWN_PLACES` — универсальное извлечение места

**Проблема:** ручной список городов не покрывает «любой населённый пункт». «Миасс» не был в списке.

**Решение в `orchestrator.py`:**
- `_KNOWN_PLACES` **удалён**.
- `_extract_location_candidates`:
  1. После предлогов «в/на/под/около/возле/рядом с» + опционально «городе/посёлке/деревне/селе/озере/реке/пруду/канале/заливе» → захват названия.
  2. Слова с заглавной буквы (кроме `_STOP_WORDS` и `ignore`).
- Геокодер (Open-Meteo + Nominatim) сам проверяет и находит любой город/деревню.

**Проверка:**
- «Я сейчас в городе Миасс, где рядом хорошая рыбалка» → «Миасс» извлекается → Nominatim находит Миасс (Челябинская область).
- «Хочу на рыбалку в деревне Ивановка» → «Ивановка» извлекается → геокодер ищет.

---

## 🐛 Исправление: «залипание» на Карелии + алиасы Череповца

**Проблема:** при явном упоминании места (Череповец), если геокодер не подтверждал, логика откатывалась к `profile.region` (Карелия).

**Решение:**
- `weather_service.py`:
  - Алиасы: `череповец/череповце/череповца` → «Череповец», `миасс/миассе` → «Миасс».
  - Nominatim: проверка страны (`_RU_COUNTRIES`) — не-РФ результат отбрасывается.
- `orchestrator.py`:
  - `_resolve_location_explicit` возвращает `(location, has_explicit_place)`.
  - Если `has_explicit=True`, но геокодер не подтвердил — **не откатываемся к профилю**, просим уточнить.
  - Профиль используется только если явного места в тексте нет (и это прогноз).

**Файлы (полные):** `app/services/weather_service.py`, `app/services/ai/orchestrator.py`.

---

## 🧠 Новый системный промпт (роль: прожжённый рыбак)

**Файл:** `app/services/ai/prompts.py` — полный код обновлён.

**Ключевые изменения:**
- Роль: «прожжённый рыбак-мужик», дружелюбный, с лёгким юмором, без пошлости.
- Ответы: чётко, конкретно, по делу, без воды.
- Место: если пользователь назвал место — использовать **только его**, не подменять регионом профиля.
- Ареалы: честно говорить «не водится», упоминать Красную книгу, различать «водится / встречается / не водится».
- Профиль: регион и любимые рыбы — подсказка, не жёсткая привязка; не навязывать любимые рыбы, если запрос про другую.
- Погода: только из переданных данных, не выдумывать.
- Справочные вопросы — без требования даты; прогноз — с уточнением места/даты.

---

## 🌊 Водоёмы рядом с местом (Overpass API)

**Проблема:** AI выдумывал водоёмы (Озеро Воже, Сегежа) для Череповца.

**Решение:**
- `weather_service.py`:
  - `get_waterbodies_near(lat, lon, radius_km=50)` — Overpass API (OSM), `natural=water`, `waterway=river`, `landuse=reservoir`, до 10 названий.
  - Универсально: для любого места (координаты из геокодера).
- `orchestrator.py`:
  - После `get_forecast` вызывается `get_waterbodies_near`.
  - Список добавляется в системный промпт: «Используй ТОЛЬКО эти названия водоёмов. Не выдумывай другие».

**Проверка:**
- «Череповец» → Overpass вернёт реальные водоёмы (Рыбинское, Шексна и т.д.).
- AI отвечает по реальным названиям.

**Файлы (полные):** `app/services/weather_service.py`, `app/services/ai/orchestrator.py`.

---

## 🌊 Водоёмы с расстоянием + запрет «нет погоды» при уточнении даты

**Проблемы:**
- AI писал «нет актуальной информации по погоде», когда мы ещё только уточняли дату.
- Не было расстояний от города до водоёмов.

**Решение:**
- `weather_service.py`:
  - `get_waterbodies_near` возвращает `list[tuple[str, float]]` — (название, расстояние_км) по Haversine.
  - Overpass: `out center tags` (координаты для way/relation).
- `orchestrator.py`:
  - В промпт передаются водоёмы с расстоянием: `Название — ~N км`.
  - При уточнении даты — явный запрет: «НЕ говори о погоде, только спроси дату».

**Файлы (полные):** `app/services/weather_service.py`, `app/services/ai/orchestrator.py`.

---

## 🐛 Overpass fallback + место из истории для погоды (полные файлы)

**Проблемы:**
- Overpass API таймаутил — публичный хост перегружен (AI-агенты).
- «Какая там завтра погода?» → «не удалось» — место не в тексте, история не использовалась.

**Решение:**
- `weather_service.py`:
  - `get_waterbodies_near` — 3 хоста (fallback: `overpass-api.de`, `overpass.private.coffee`, `overpass.kumi.systems`), таймаут 12 сек, проверка на HTML-ответ, `import asyncio`, `import json as _json`.
- `orchestrator.py`:
  - `_FORECAST_KEYWORDS` дополнены «какая погода», «какая там погода», «погода».
  - При `wants_forecast` и `resolved is None` — поиск места в истории (для «какая там погода»).

**Файлы (полные):** `app/services/weather_service.py`, `app/services/ai/orchestrator.py`.

---

## 🌐 GigaChat v2 + web_search, VK Maps Overpass, место из истории

**Проблемы:**
- Overpass таймаутил (публичные хосты перегружены).
- «Сколько км до Увильды» → считал от Петрозаводска (профиль).
- «Какие рядом места?» → Карелия (место не в тексте, история не использовалась).
- Нет интернет-поиска.

**Решение:**
- `weather_service.py`:
  - **VK Maps Overpass** (`https://maps.mail.ru/osm/tools/overpass/api/interpreter`) — российский хост, без лимитов .
  - Кэш `_OVERPASS_CACHE` (TTL 24 ч).
- `orchestrator.py`:
  - Предлог **«до»** в `_extract_location_candidates`.
  - Поиск места в истории для **любых** запросов (не только `wants_forecast`).
- `adapter.py`:
  - **GigaChat v2** (`/v2/chat/completions`) с `function_call: "auto"` и `functions: [{"name": "web_search"}]` [citation:8].
  - Fallback на v1 при ошибке v2.
  - `_parse_response_v2` — обрабатывает `content` как список или строку.

**Файлы (полные):** `weather_service.py`, `orchestrator.py`, `adapter.py`.

---

## 🐛 Откат v2, история только по последнему сообщению, Overpass retry

**Проблемы:**
- GigaChat v2 → 403 (v2 недоступен для нашего ключа).
- «Выг» из старой истории перебивал «Череповец».
- Overpass таймаутил.

**Решение:**
- `adapter.py`: откат на **v1** (`/chat/completions`), v2 убран.
- `orchestrator.py`: `_resolve_location_explicit` — поиск в истории **только в последнем сообщении пользователя** (`role == "user"`), не глубже.
- `weather_service.py`: Overpass — **retry 2 попытки** на хост, пауза 1–2 сек, таймаут VK Maps 20 сек.
- `orchestrator.py`: если Overpass вернул пусто — в промпт добавляется «НЕ выдумывай названия водоёмов».

**Файлы (полные):** `app/services/ai/adapter.py`, `app/services/weather_service.py`, `app/services/ai/orchestrator.py`.

---

## 🧠 Гибкий промпт: без привязки к профилю, шуточные отказы, безопасность

**Изменения:**
- `prompts.py`:
  - Профиль (регион, любимые рыбы) НЕ навязывается.
  - «Хочу на рыбалку» без места → уточнить «где и кого», предложить дату для прогноза.
  - Гибкая блокировка не-рыболовных вопросов: шуточно игнорировать (кирпич, авто, водка, «сколько лет»), но помогать с палаткой, шалашом, лодочным мотором, поломкой в дороге.
  - Безопасность: лёд, первая помощь (коротко + 112/МЧС, без медицины).
  - Жильё у водоёма → сервисы бронирования.
  - Факты/отзывы о местах — с пометкой «по отзывам».
- `orchestrator.py`:
  - Профиль НЕ подставляется как место (`resolved = explicit`, без `_resolve_location_profile`).
  - `_build_context` — только опыт (без региона и любимых рыб).
  - Если место не названо → `_clarify_where_message()`.
  - Если дата не указана → промпт: «Если скажешь дату — дам прогноз».
  - Место + дата → погода + водоёмы + расстояния + рекомендации.
  - Водоёмы не получены → «НЕ выдумывай, скажи пользователю».

**Файлы (полные):** `app/services/ai/prompts.py`, `app/services/ai/orchestrator.py`.