import asyncio
import os
import sqlite3
from urllib.parse import quote
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, CommandObject
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# --- НАСТРОЙКИ ---
TOKEN = "9103567571:AAH72bvDMWHDSZrvpgOEul67TgN9bbJQdFs"
ADMIN_ID = 6460833434

BASE_URL = "https://t.me" + "/"
CHANNEL_ID = "@ArsStarsTg"
CHANNEL_URL = BASE_URL + "ArsStarsTg"
REVIEWS_URL = BASE_URL + "feedbackStars23"
OWNER_USERNAME = "@arsynij228"
MANAGER_USERNAME = "@eee_iiilpe"

REWARD_STARS = 2
MIN_WITHDRAW = 25
# -----------------

bot = Bot(token=TOKEN)
dp = Dispatcher()

conn = sqlite3.connect("ars_stars_bot.db")
cursor = conn.cursor()
cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        referrer_id INTEGER,
        balance INTEGER DEFAULT 0,
        is_verified INTEGER DEFAULT 0,
        referrals_count INTEGER DEFAULT 0
    )
""")
conn.commit()

async def check_sub(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception:
        return False

def get_sub_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Подписаться на ArsStars", url=CHANNEL_URL)],
        [InlineKeyboardButton(text="✅ Проверить подписку", callback_data="check_sub")]
    ])

@dp.message(CommandStart())
async def cmd_start(message: types.Message, command: CommandObject):
    user_id = message.from_user.id
    args = command.args

    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()

    if not user:
        referrer_id = int(args) if args and args.isdigit() and int(args) != user_id else None
        cursor.execute("INSERT INTO users (user_id, referrer_id) VALUES (?, ?)", (user_id, referrer_id))
        conn.commit()

    if not await check_sub(user_id):
        await message.answer(
            "👋 Добро пожаловать в **ArsStars**!\n\n"
            "Чтобы начать зарабатывать бесплатные звезды, сначала подпишись на наш канал:",
            reply_markup=get_sub_keyboard(),
            parse_mode="Markdown"
        )
        return

    await process_referral_reward(user_id)
    await show_main_menu(message)

async def process_referral_reward(user_id: int):
    cursor.execute("SELECT referrer_id, is_verified FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    
    if row and row[1] == 0:
        cursor.execute("UPDATE users SET is_verified = 1 WHERE user_id = ?", (user_id,))
        if row[0]:
            cursor.execute(
                "UPDATE users SET balance = balance + ?, referrals_count = referrals_count + 1 WHERE user_id = ?", 
                (REWARD_STARS, row[0])
            )
            try:
                await bot.send_message(
                    row[0], 
                    f"🎉 **Ты получил {REWARD_STARS} звездочки за друга!**\n"
                    f"Твой друг подписался на @ArsStarsTg по твоей ссылке.\n"
                    f"Баланс пополнен на **+{REWARD_STARS} ⭐️**!",
                    parse_mode="Markdown"
                )
            except Exception:
                pass
        conn.commit()

@dp.callback_query(F.data == "check_sub")
async def verify_sub(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if await check_sub(user_id):
        await process_referral_reward(user_id)
        await callback.message.delete()
        await show_main_menu(callback.message)
    else:
        await callback.answer("❌ Вы еще не подписались на @ArsStarsTg!", show_alert=True)

async def show_main_menu(message: types.Message):
    user_id = message.chat.id
    cursor.execute("SELECT balance, referrals_count FROM users WHERE user_id = ?", (user_id,))
    balance, ref_count = cursor.fetchone()
    bot_info = await bot.get_me()
    ref_link = f"{BASE_URL}{bot_info.username}?start={user_id}"

    share_text = quote(f"Забирай бесплатные Telegram Stars за подписку на канал! Залетай по моей ссылке 👇\n{ref_link}")
    share_url = f"{BASE_URL}share/url?url={quote(ref_link)}&text={share_text}"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Переслать друзьям", url=share_url)],
        [InlineKeyboardButton(text=f"💸 Вывести ⭐️ (от {MIN_WITHDRAW} ⭐️)", callback_data="withdraw")],
        [
            InlineKeyboardButton(text="💬 Отзывы", url=REVIEWS_URL),
            InlineKeyboardButton(text="👨‍💻 Менеджер", url=BASE_URL + MANAGER_USERNAME.replace("@", ""))
        ],
        [InlineKeyboardButton(text="👑 Владелец", url=BASE_URL + OWNER_USERNAME.replace("@", ""))]
    ])

    text = (
        f"🌟 **ArsStars | Главное меню**\n\n"
        f"💰 Твой баланс: **{balance} ⭐️**\n"
        f"👥 Приглашено друзей: **{ref_count}**\n"
        f"🎁 Награда за друга: **{REWARD_STARS} ⭐️**\n"
        f"📥 Минимальный вывод: **{MIN_WITHDRAW} ⭐️**\n\n"
        f"🔗 **Твоя реферальная ссылка** (нажми, чтобы скопировать):\n"
        f"`{ref_link}`\n\n"
        f"_Нажми «Переслать друзьям» — ты получишь {REWARD_STARS} ⭐️ сразу, как только друг подпишется на @ArsStarsTg!_"
    )
    await message.answer(text, reply_markup=kb, parse_mode="Markdown")

@dp.callback_query(F.data == "withdraw")
async def request_withdraw(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    username = callback.from_user.username
    
    if not await check_sub(user_id):
        await callback.answer("❌ Для вывода нужно быть подписанным на @ArsStarsTg!", show_alert=True)
        return

    if not username:
        await callback.answer(
            "❌ У тебя не установлен @username!\nЗайди в настройки Telegram -> Имя пользователя, создай его и нажми кнопку снова.", 
            show_alert=True
        )
        return

    cursor.execute("SELECT balance FROM users WHERE user_id = ?", (user_id,))
    balance = cursor.fetchone()[0]

    if balance < MIN_WITHDRAW:
        await callback.answer(f"❌ Минимум для вывода: {MIN_WITHDRAW} ⭐️ (у тебя {balance} ⭐️)", show_alert=True)
        return

    cursor.execute("UPDATE users SET balance = 0 WHERE user_id = ?", (user_id,))
    conn.commit()

    await callback.message.answer(
        f"✅ Заявка на вывод **{balance} ⭐️** на аккаунт @{username} создана!\nОжидайте начисления.", 
        parse_mode="Markdown"
    )
    
    admin_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Отметить как выплаченное", callback_data=f"paid_{user_id}_{balance}")]
    ])

    try:
        await bot.send_message(
            ADMIN_ID,
            f"💸 **Заявка на вывод реферальных звезд!**\n"
            f"Кому отправить: @{username}\n"
            f"Сумма: **{balance} ⭐️**\n\n"
            f"_Отправь звезды через Fragment или подарком, затем нажми кнопку ниже:_",
            reply_markup=admin_kb,
            parse_mode="Markdown"
        )
    except Exception:
        pass
    await callback.answer()

@dp.callback_query(F.data.startswith("paid_"))
async def confirm_payout(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return

    _, target_user_id, amount = callback.data.split("_")
    
    await callback.message.edit_text(
        callback.message.text + "\n\n✅ **СТАТУС: ВЫПЛАЧЕНО**",
        parse_mode="Markdown"
    )
    
    try:
        await bot.send_message(
            int(target_user_id),
            f"🎉 **Выплата выполнена!**\nТебе отправлено **{amount} ⭐️**. Проверь баланс звезд в настройках Telegram!",
            parse_mode="Markdown"
        )
    except Exception:
        pass
    await callback.answer("Пользователь уведомлен о выплате!")

# --- МИНИ-ВЕБ-СЕРВЕР ДЛЯ RENDER (ЧТОБЫ НЕ БЫЛО ОШИБКИ ПОРТА) ---
async def handle_ping(request):
    return web.Response(text="Bot is running 24/7!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

async def main():
    await start_web_server()
    bot_info = await bot.get_me()
    print(f"✅ Бот @{bot_info.username} успешно запущен на Render!", flush=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
