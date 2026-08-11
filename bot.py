import asyncio
import logging
import os
from html import escape
from io import BytesIO

from dotenv import load_dotenv
import qrcode

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from database import DB

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
SHOP_NAME = os.getenv("SHOP_NAME", "Key Store")
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "@your_support")
GROUP_USERNAME = os.getenv("GROUP_USERNAME", "@your_group")

ADMIN_IDS = {
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
}

BANK_ID = os.getenv("BANK_ID", "VCB")
ACCOUNT_NO = os.getenv("ACCOUNT_NO", "0000000000")
ACCOUNT_NAME = os.getenv("ACCOUNT_NAME", "NGUYEN VAN A")

db = DB("shop.db")
dp = Dispatcher()


def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🛍️ Mua Key/Acc", callback_data="buy"),
            InlineKeyboardButton(text="💳 Nạp Tiền", callback_data="deposit"),
        ],
        [
            InlineKeyboardButton(text="💎 Cá Nhân", callback_data="profile"),
            InlineKeyboardButton(text="🏆 Top Nạp", callback_data="topup_top"),
        ],
        [
            InlineKeyboardButton(text="🧾 Lịch Sử Nạp", callback_data="history"),
            InlineKeyboardButton(text="👨‍💻 Hỗ Trợ", callback_data="support"),
        ],
    ])


def back_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Quay Lại", callback_data="home")]
    ])


def games_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔥 Free Fire", callback_data="game:ff")],
        [InlineKeyboardButton(text="⚔️ Liên Quân", callback_data="game:lq")],
        [InlineKeyboardButton(text="⬅️ Quay Lại", callback_data="home")],
    ])


def format_money(amount: int) -> str:
    return f"{amount:,}".replace(",", ".") + "đ"


def product_menu(products):
    rows = []
    for p in products:
        stock = db.stock_count(p["id"])
        rows.append([
            InlineKeyboardButton(
                text=f"{p['name']} • {format_money(p['price'])} • Kho: {stock}",
                callback_data=f"product:{p['id']}"
            )
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Quay Lại", callback_data="buy")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def make_qr(amount: int, content: str) -> BytesIO:
    # VietQR-compatible payload URL. The QR itself is generated locally.
    url = (
        f"https://img.vietqr.io/image/{BANK_ID}-{ACCOUNT_NO}-compact2.png"
        f"?amount={amount}&addInfo={content}&accountName={ACCOUNT_NAME.replace(' ', '%20')}"
    )
    # Instead of downloading the image, encode the transfer URL in a QR.
    img = qrcode.make(url)
    bio = BytesIO()
    img.save(bio, format="PNG")
    bio.seek(0)
    return bio


@dp.message(CommandStart())
async def start(message: Message):
    db.ensure_user(message.from_user.id, message.from_user.full_name)
    await message.answer(
        f"🛍️ <b>{escape(SHOP_NAME)}</b>\n\n"
        f"Chào <b>{escape(message.from_user.full_name)}</b> 👋\n"
        "Chọn chức năng bên dưới:",
        reply_markup=main_menu()
    )


@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.answer()
    await call.message.edit_text(
        f"🛍️ <b>{escape(SHOP_NAME)}</b>\n\nChọn chức năng bên dưới:",
        reply_markup=main_menu()
    )


@dp.callback_query(F.data == "buy")
async def buy(call: CallbackQuery):
    await call.answer()
    await call.message.edit_text(
        "🛍️ <b>Mua Key/Acc</b>\n\n👇 Chọn game:",
        reply_markup=games_menu()
    )


@dp.callback_query(F.data.startswith("game:"))
async def game(call: CallbackQuery):
    await call.answer()
    game_code = call.data.split(":")[1]
    products = db.products(game_code)
    title = "🔥 Free Fire" if game_code == "ff" else "⚔️ Liên Quân"
    await call.message.edit_text(
        f"📂 <b>{title}</b>\n\n"
        "👇 Nhấn sản phẩm bạn muốn mua:",
        reply_markup=product_menu(products)
    )


@dp.callback_query(F.data.startswith("product:"))
async def product(call: CallbackQuery):
    await call.answer()
    pid = int(call.data.split(":")[1])
    p = db.product(pid)
    if not p:
        return await call.message.edit_text("❌ Không tìm thấy sản phẩm.", reply_markup=back_menu())

    stock = db.stock_count(pid)
    await call.message.edit_text(
        f"📦 <b>{escape(p['name'])}</b>\n"
        f"💰 Giá: <b>{format_money(p['price'])}</b>\n"
        f"📊 Kho: <b>{stock}</b>\n\n"
        "Nhấn <b>Mua ngay</b> để thanh toán bằng số dư.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛒 Mua ngay", callback_data=f"buy_now:{pid}")],
            [InlineKeyboardButton(text="⬅️ Quay Lại", callback_data=f"game:{p['game_code']}")],
        ])
    )


@dp.callback_query(F.data.startswith("buy_now:"))
async def buy_now(call: CallbackQuery):
    await call.answer()
    pid = int(call.data.split(":")[1])
    result = db.buy(call.from_user.id, pid)
    if result["status"] == "no_user":
        return await call.message.edit_text("❌ Không tìm thấy tài khoản.")
    if result["status"] == "no_stock":
        return await call.message.edit_text(
            "❌ Sản phẩm đã hết hàng.",
            reply_markup=back_menu()
        )
    if result["status"] == "insufficient":
        return await call.message.edit_text(
            f"❌ Số dư không đủ.\n\n"
            f"💰 Giá: {format_money(result['price'])}\n"
            f"💎 Số dư: {format_money(result['balance'])}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Nạp Tiền", callback_data="deposit")],
                [InlineKeyboardButton(text="⬅️ Menu", callback_data="home")],
            ])
        )

    await call.message.edit_text(
        f"✅ <b>Mua hàng thành công!</b>\n\n"
        f"📦 Sản phẩm: <b>{escape(result['product_name'])}</b>\n"
        f"💰 Đã trừ: <b>{format_money(result['price'])}</b>\n"
        f"💎 Số dư còn: <b>{format_money(result['balance'])}</b>\n\n"
        f"🔑 <b>Key của bạn:</b>\n<code>{escape(result['key'])}</code>\n\n"
        "⚠️ Không chia sẻ key cho người khác.",
        reply_markup=main_menu()
    )


@dp.callback_query(F.data == "profile")
async def profile(call: CallbackQuery):
    await call.answer()
    u = db.user(call.from_user.id)
    await call.message.edit_text(
        f"💎 <b>Cá Nhân</b>\n\n"
        f"👤 ID: <code>{call.from_user.id}</code>\n"
        f"💰 Số dư: <b>{format_money(u['balance'])}</b>\n"
        f"🛒 Đã mua: <b>{u['purchases']}</b>\n"
        f"💳 Tổng nạp: <b>{format_money(u['total_topup'])}</b>",
        reply_markup=back_menu()
    )


@dp.callback_query(F.data == "topup_top")
async def topup_top(call: CallbackQuery):
    await call.answer()
    rows = db.topup_top(10)
    text = "🏆 <b>TOP NẠP TIỀN</b>\n\n"
    if not rows:
        text += "Chưa có dữ liệu."
    else:
        for i, row in enumerate(rows, 1):
            text += f"{i}. {escape(row['name'])} — <b>{format_money(row['total_topup'])}</b>\n"
    await call.message.edit_text(text, reply_markup=back_menu())


@dp.callback_query(F.data == "history")
async def history(call: CallbackQuery):
    await call.answer()
    rows = db.deposit_history(call.from_user.id, 10)
    text = "🧾 <b>LỊCH SỬ NẠP</b>\n\n"
    if not rows:
        text += "Chưa có giao dịch."
    else:
        for row in rows:
            text += (
                f"#{row['id']} • {format_money(row['amount'])} • "
                f"<b>{escape(row['status'])}</b>\n"
            )
    await call.message.edit_text(text, reply_markup=back_menu())


@dp.callback_query(F.data == "deposit")
async def deposit(call: CallbackQuery):
    await call.answer()
    await call.message.edit_text(
        "💳 <b>NẠP TIỀN</b>\n\n"
        "Nhấn nút bên dưới để tạo yêu cầu nạp tiền.\n"
        "Sau khi chuyển khoản, admin sẽ duyệt và cộng số dư.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💵 Tạo yêu cầu nạp", callback_data="deposit_create")],
            [InlineKeyboardButton(text="⬅️ Quay Lại", callback_data="home")],
        ])
    )


@dp.callback_query(F.data == "deposit_create")
async def deposit_create(call: CallbackQuery):
    await call.answer()
    # The user enters the amount through a simple command to keep this starter stable.
    await call.message.edit_text(
        "💵 <b>Tạo yêu cầu nạp</b>\n\n"
        "Gửi số tiền muốn nạp theo cú pháp:\n"
        "<code>/nap 100000</code>\n\n"
        "Ví dụ: /nap 200000",
        reply_markup=back_menu()
    )


@dp.message(Command("nap"))
async def nap(message: Message):
    db.ensure_user(message.from_user.id, message.from_user.full_name)
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        return await message.answer("❌ Dùng: <code>/nap 100000</code>")
    amount = int(parts[1])
    if amount < 1000:
        return await message.answer("❌ Số tiền tối thiểu là 1.000đ.")

    deposit_id = db.create_deposit(message.from_user.id, amount)
    content = f"NAP{deposit_id}"
    qr = make_qr(amount, content)

    await message.answer_photo(
        BufferedInputFile(qr.read(), filename="qr.png"),
        caption=(
            f"💳 <b>YÊU CẦU NẠP #{deposit_id}</b>\n\n"
            f"🏦 Ngân hàng: <b>{escape(BANK_ID)}</b>\n"
            f"💳 STK: <code>{escape(ACCOUNT_NO)}</code>\n"
            f"👤 Chủ TK: <b>{escape(ACCOUNT_NAME)}</b>\n"
            f"💰 Số tiền: <b>{format_money(amount)}</b>\n"
            f"📝 Nội dung CK: <code>{content}</code>\n\n"
            "Sau khi chuyển khoản, chờ admin duyệt."
        )
    )

    for admin_id in ADMIN_IDS:
        try:
            await message.bot.send_message(
                admin_id,
                f"🔔 <b>CÓ YÊU CẦU NẠP TIỀN</b>\n\n"
                f"ID: #{deposit_id}\n"
                f"User: <code>{message.from_user.id}</code>\n"
                f"Số tiền: <b>{format_money(amount)}</b>\n\n"
                f"Duyệt: <code>/duyet {deposit_id}</code>"
            )
        except Exception:
            pass


@dp.callback_query(F.data == "support")
async def support(call: CallbackQuery):
    await call.answer()
    await call.message.edit_text(
        f"👨‍💻 <b>HỖ TRỢ</b>\n\n"
        f"Admin: {escape(SUPPORT_USERNAME)}\n"
        f"Nhóm cập nhật: {escape(GROUP_USERNAME)}",
        reply_markup=back_menu()
    )


def is_admin(message: Message) -> bool:
    return message.from_user.id in ADMIN_IDS


@dp.message(Command("products"))
async def admin_products(message: Message):
    if not is_admin(message):
        return
    rows = db.all_products()
    text = "📦 <b>DANH SÁCH SẢN PHẨM</b>\n\n"
    for p in rows:
        text += (
            f"ID <code>{p['id']}</code> | {escape(p['name'])} | "
            f"{format_money(p['price'])} | Kho: {db.stock_count(p['id'])}\n"
        )
    await message.answer(text)


@dp.message(Command("addkey"))
async def admin_addkey(message: Message):
    if not is_admin(message):
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) != 3 or not parts[1].isdigit():
        return await message.answer("Dùng: <code>/addkey PRODUCT_ID KEY</code>")
    pid = int(parts[1])
    if not db.product(pid):
        return await message.answer("❌ Product ID không tồn tại.")
    db.add_key(pid, parts[2].strip())
    await message.answer(f"✅ Đã thêm key vào sản phẩm ID {pid}.")


@dp.message(Command("duyet"))
async def admin_approve(message: Message):
    if not is_admin(message):
        return
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        return await message.answer("Dùng: <code>/duyet DEPOSIT_ID</code>")
    dep_id = int(parts[1])
    result = db.approve_deposit(dep_id)
    if result["status"] == "not_found":
        return await message.answer("❌ Không tìm thấy yêu cầu.")
    if result["status"] == "already":
        return await message.answer("⚠️ Yêu cầu này đã được xử lý.")
    await message.answer(
        f"✅ Đã duyệt #{dep_id}\n"
        f"👤 User: <code>{result['user_id']}</code>\n"
        f"💰 Cộng: <b>{format_money(result['amount'])}</b>"
    )
    try:
        await message.bot.send_message(
            result["user_id"],
            f"✅ <b>NẠP TIỀN THÀNH CÔNG</b>\n\n"
            f"💰 Đã cộng: <b>{format_money(result['amount'])}</b>\n"
            f"💎 Số dư mới: <b>{format_money(result['balance'])}</b>"
        )
    except Exception:
        pass


@dp.message(Command("addbalance"))
async def admin_addbalance(message: Message):
    if not is_admin(message):
        return
    parts = message.text.split()
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        return await message.answer("Dùng: <code>/addbalance USER_ID AMOUNT</code>")
    user_id, amount = int(parts[1]), int(parts[2])
    result = db.add_balance(user_id, amount)
    await message.answer(
        f"✅ Đã cộng {format_money(amount)} cho <code>{user_id}</code>.\n"
        f"Số dư mới: <b>{format_money(result)}</b>"
    )


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Thiếu BOT_TOKEN trong file .env")
    logging.basicConfig(level=logging.INFO)
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
