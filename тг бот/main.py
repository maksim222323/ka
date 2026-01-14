import asyncio
import time
from aiogram import Bot, Dispatcher, types, F
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardButton, InputMediaPhoto, InputMediaVideo
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# --- НАСТРОЙКИ ---
TOKEN = "7932221593:AAGCBvm4alRE73780-W4TNX8M_zF_GFD5TQ"
ADMIN_ID = 7349822653  
CHANNEL_ID = -1003576619630  
# -----------------

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

user_cooldowns = {}
COOLDOWN_TIME = 300  # 5 минут

class PostStates(StatesGroup):
    waiting_for_anonymity = State()

# 1. Команда /start
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "👋 Привет! Пришли мне текст, фото или видео, которые хочешь предложить в канал.\n\n"
        "⚠️ Ограничение: 1 пост в 5 минут."
    )

# 2. Прием контента (Текст, Фото, Видео)
@dp.message(F.chat.type == "private", (F.text | F.photo | F.video))
async def handle_user_post(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    current_time = time.time()

    # Проверка анти-спама
    if user_id in user_cooldowns:
        elapsed_time = current_time - user_cooldowns[user_id]
        if elapsed_time < COOLDOWN_TIME:
            remaining_time = int(COOLDOWN_TIME - elapsed_time)
            return await message.answer(f"⏳ Подожди {remaining_time // 60} мин. {remaining_time % 60} сек.")

    # Сохраняем данные сообщения в состояние
    file_id = None
    if message.photo:
        file_id = message.photo[-1].file_id
    elif message.video:
        file_id = message.video.file_id

    await state.update_data(
        content=message.text or message.caption or "",
        file_id=file_id,
        media_type=message.content_type,
        user_full_name=message.from_user.full_name,
        username=f"@{message.from_user.username}" if message.from_user.username else None
    )

    # Предлагаем выбор анонимности
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="👤 Публично", callback_data="choice_public"),
        InlineKeyboardButton(text="🕵️ Анонимно", callback_data="choice_anon")
    )

    await message.answer("Как опубликовать твой пост?", reply_markup=builder.as_markup())
    await state.set_state(PostStates.waiting_for_anonymity)

# 3. Обработка выбора анонимности и отправка админу
@dp.callback_query(F.data.startswith("choice_"), PostStates.waiting_for_anonymity)
async def process_anonymity_choice(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    user_id = callback.from_user.id
    user_cooldowns[user_id] = time.time() # Запускаем таймер тут

    is_anon = callback.data == "choice_anon"
    author_tag = "Анонимно" if is_anon else (data['username'] or data['user_full_name'])

    # Формируем текст для админа
    admin_caption = f"🔔 НОВОЕ ПРЕДЛОЖЕНИЕ\n👤 Автор: {author_tag}\n\n{data['content']}"

    builder = InlineKeyboardBuilder()
    # В callback_data передаем тип и режим, чтобы админ мог нажать "Опубликовать"
    builder.row(
        InlineKeyboardButton(text="✅ Опубликовать", callback_data=f"adm_pub_{'anon' if is_anon else 'pub'}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data="adm_rej")
    )

    if data['media_type'] == 'text':
        await bot.send_message(ADMIN_ID, admin_caption, reply_markup=builder.as_markup())
    elif data['media_type'] == 'photo':
        await bot.send_photo(ADMIN_ID, data['file_id'], caption=admin_caption, reply_markup=builder.as_markup())
    elif data['media_type'] == 'video':
        await bot.send_video(ADMIN_ID, data['file_id'], caption=admin_caption, reply_markup=builder.as_markup())

    await callback.message.edit_text("✅ Отправлено модератору. Ожидайте публикации!")
    await state.clear()

# 4. Обработка решения админа
@dp.callback_query(F.data.startswith("adm_"))
async def handle_moderation(callback: types.CallbackQuery):
    action = callback.data.split("_")[1]

    if action == "rej":
        await callback.message.edit_caption(caption="❌ Отклонено") if callback.message.caption else await callback.message.edit_text("❌ Отклонено")
        return await callback.answer("Отклонено")

    # Если "pub" (опубликовать)
    mode = callback.data.split("_")[2] # anon или pub

    # Извлекаем текст и автора из сообщения админа
    original_caption = callback.message.caption or callback.message.text
    try:
        # Убираем заголовок "НОВОЕ ПРЕДЛОЖЕНИЕ" и извлекаем остальное
        parts = original_caption.split("\n\n", 1)
        content_text = parts[1] if len(parts) > 1 else ""

        # Получаем автора из строки "👤 Автор: ..."
        author_line = original_caption.split("\n")[1]
        author_name = author_line.replace("👤 Автор: ", "")

        final_post_text = f"{content_text}\n\nпредложено({author_name})"

        if callback.message.photo:
            await bot.send_photo(CHANNEL_ID, callback.message.photo[-1].file_id, caption=final_post_text)
        elif callback.message.video:
            await bot.send_video(CHANNEL_ID, callback.message.video.file_id, caption=final_post_text)
        else:
            await bot.send_message(CHANNEL_ID, final_post_text)

        await callback.message.edit_caption(caption="✅ Опубликовано") if callback.message.caption else await callback.message.edit_text("✅ Опубликовано")

    except Exception as e:
        await callback.answer(f"Ошибка при публикации: {e}", show_alert=True)

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    print("Бот запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())