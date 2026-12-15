"""
Дневник рыбалки: добавление (FSM), список, просмотр, удаление.
Исправлено: edit_text обёрнут в try/except (message is not modified).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.keyboards.diary import (
    diary_cancel_kb,
    diary_delete_confirm_kb,
    diary_list_kb,
    diary_menu_kb,
    diary_skip_kb,
    diary_view_kb,
)
from app.services.diary_service import (
    create_session,
    delete_session,
    get_session,
    list_sessions,
)
from app.services.user_service import get_user


logger = logging.getLogger(__name__)
router = Router(name="diary")


class DiaryStates(StatesGroup):
    date = State()
    waterbody = State()
    method = State()
    bait = State()
    notes = State()


async def _safe_edit(call: CallbackQuery, text: str, reply_markup=None) -> None:
    """edit_text с игнорированием ошибки 'message is not modified'."""
    try:
        await call.message.edit_text(text, reply_markup=reply_markup)
    except Exception:
        pass


@router.message(F.text == "📔 Дневник")
async def cmd_diary(message: Message, session: AsyncSession) -> None:
    user = await get_user(session, message.from_user.id)
    if not user:
        await message.answer("Нажмите /start, чтобы начать.")
        return
    await message.answer(
        "📔 <b>Дневник рыбалки</b>\n\nВыберите действие:",
        reply_markup=diary_menu_kb(),
    )


@router.callback_query(F.data == "diary:back")
async def cb_diary_back(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _safe_edit(
        call,
        "📔 <b>Дневник рыбалки</b>\n\nВыберите действие:",
        diary_menu_kb(),
    )
    await call.answer()


@router.callback_query(F.data == "diary:cancel")
async def cb_diary_cancel(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await _safe_edit(
        call,
        "📔 <b>Дневник рыбалки</b>\n\nВыберите действие:",
        diary_menu_kb(),
    )
    await call.answer()


# ---------- Добавление ----------
@router.callback_query(F.data == "diary:add")
async def cb_diary_add(call: CallbackQuery, state: FSMContext) -> None:
    await _safe_edit(
        call,
        "📅 Введите дату рыбалки (например: 2026-12-15 или 15.12.2026):",
        diary_cancel_kb(),
    )
    await state.set_state(DiaryStates.date)
    await call.answer()


@router.message(DiaryStates.date)
async def process_date(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    dt = None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y"):
        try:
            dt = datetime.strptime(text, fmt)
            break
        except ValueError:
            continue
    if dt is None:
        await message.answer("Не понял дату. Введите как 2026-12-15 или 15.12.2026:")
        return
    await state.update_data(trip_date=dt.replace(tzinfo=timezone.utc).isoformat())
    await message.answer("🌊 Введите название водоёма (например: «Ладожское озеро»):")
    await state.set_state(DiaryStates.waterbody)


@router.message(DiaryStates.waterbody)
async def process_waterbody(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer("Название не может быть пустым.")
        return
    await state.update_data(waterbody=text[:256])
    await message.answer(
        "🎣 Способ ловли (или нажмите «Пропустить»):",
        reply_markup=diary_skip_kb(),
    )
    await state.set_state(DiaryStates.method)


@router.message(DiaryStates.method)
async def process_method(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    await state.update_data(method=text[:64] if text else None)
    await message.answer(
        "🪱 Приманка / наживка (или «Пропустить»):",
        reply_markup=diary_skip_kb(),
    )
    await state.set_state(DiaryStates.bait)


@router.callback_query(F.data == "diary:skip")
async def cb_diary_skip(call: CallbackQuery, state: FSMContext) -> None:
    current = await state.get_state()
    if current == DiaryStates.method.state:
        await state.update_data(method=None)
        await _safe_edit(call, "🪱 Приманка / наживка (или «Пропустить»):", diary_skip_kb())
        await state.set_state(DiaryStates.bait)
    elif current == DiaryStates.bait.state:
        await state.update_data(bait=None)
        await _safe_edit(call, "📝 Заметки (или «Пропустить»):", diary_skip_kb())
        await state.set_state(DiaryStates.notes)
    elif current == DiaryStates.notes.state:
        await state.update_data(notes=None)
        await _finish_diary(call, state)
    await call.answer()


@router.message(DiaryStates.bait)
async def process_bait(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    await state.update_data(bait=text[:256] if text else None)
    await message.answer(
        "📝 Заметки (или «Пропустить»):",
        reply_markup=diary_skip_kb(),
    )
    await state.set_state(DiaryStates.notes)


@router.message(DiaryStates.notes)
async def process_notes(message: Message, state: FSMContext, session: AsyncSession) -> None:
    text = (message.text or "").strip()
    await state.update_data(notes=text or None)
    await _finish_diary_message(message, state, session)


async def _finish_diary_message(message: Message, state: FSMContext, session: AsyncSession) -> None:
    data = await state.get_data()
    user = await get_user(session, message.from_user.id)
    if not user:
        await message.answer("Нажмите /start")
        await state.clear()
        return
    trip_date = datetime.fromisoformat(data["trip_date"])
    await create_session(
        session=session,
        user_id=user.id,
        trip_date=trip_date,
        waterbody_name=data["waterbody"],
        method=data.get("method"),
        bait_used=data.get("bait"),
        notes=data.get("notes"),
    )
    await message.answer("✅ Запись добавлена в дневник.")
    await message.answer("📔 <b>Дневник рыбалки</b>", reply_markup=diary_menu_kb())
    await state.clear()


async def _finish_diary(call: CallbackQuery, state: FSMContext) -> None:
    from app.database.engine import db
    async with await db.get_session() as session:
        data = await state.get_data()
        user = await get_user(session, call.from_user.id)
        if not user:
            await _safe_edit(call, "Нажмите /start")
            await state.clear()
            return
        trip_date = datetime.fromisoformat(data["trip_date"])
        await create_session(
            session=session,
            user_id=user.id,
            trip_date=trip_date,
            waterbody_name=data["waterbody"],
            method=data.get("method"),
            bait_used=data.get("bait"),
            notes=data.get("notes"),
        )
        await session.commit()
    await _safe_edit(call, "✅ Запись добавлена в дневник.", diary_menu_kb())
    await state.clear()


# ---------- Список ----------
@router.callback_query(F.data == "diary:list")
async def cb_diary_list(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    sessions = await list_sessions(session, user.id)
    if not sessions:
        await _safe_edit(call, "📖 Записей пока нет. Добавьте первую!", diary_menu_kb())
        await call.answer()
        return
    await _safe_edit(
        call,
        "📖 <b>Ваши записи</b>\nВыберите запись:",
        diary_list_kb(sessions),
    )
    await call.answer()


@router.callback_query(F.data.startswith("diary:view:"))
async def cb_diary_view(call: CallbackQuery, session: AsyncSession) -> None:
    session_id = int(call.data.split(":")[2])
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    s = await get_session(session, session_id, user.id)
    if not s:
        await call.answer("Запись не найдена", show_alert=True); return

    catches_text = ""
    if s.catches:
        lines = []
        for c in s.catches:
            lines.append(f"• {c.fish_species} — {c.weight_grams or '—'} г, {c.quantity} шт.")
        catches_text = "\n\n🐟 <b>Улов:</b>\n" + "\n".join(lines)

    text = (
        f"📅 <b>{s.trip_date.strftime('%d.%m.%Y')}</b>\n"
        f"🌊 {s.waterbody_name}\n"
        f"🎣 Способ: {s.method or '—'}\n"
        f"🪱 Приманка: {s.bait_used or '—'}\n"
        f"📝 Заметки: {s.notes or '—'}"
        f"{catches_text}"
    )
    await _safe_edit(call, text[:4000], diary_view_kb(session_id))
    await call.answer()


@router.callback_query(F.data.startswith("diary:delete:"))
async def cb_diary_delete(call: CallbackQuery) -> None:
    session_id = int(call.data.split(":")[2])
    await _safe_edit(
        call,
        "⚠️ Удалить эту запись?",
        diary_delete_confirm_kb(session_id),
    )
    await call.answer()


@router.callback_query(F.data.startswith("diary:delete_confirm:"))
async def cb_diary_delete_confirm(call: CallbackQuery, session: AsyncSession) -> None:
    session_id = int(call.data.split(":")[2])
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    ok = await delete_session(session, session_id, user.id)
    await call.answer("Удалено" if ok else "Не найдено")
    sessions = await list_sessions(session, user.id)
    if not sessions:
        await _safe_edit(call, "📖 Записей пока нет.", diary_menu_kb())
        return
    await _safe_edit(
        call,
        "📖 <b>Ваши записи</b>\nВыберите запись:",
        diary_list_kb(sessions),
    )