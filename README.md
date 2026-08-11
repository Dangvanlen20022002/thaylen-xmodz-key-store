# Telegram Key Store Bot

Bộ khung bot bán Key/Acc bằng Python + aiogram 3 + SQLite.

## Có sẵn

- Menu chính giống kiểu bot trong ảnh
- 🛍️ Mua Key/Acc
- 🎮 Chọn game
- 📦 Chọn sản phẩm, xem giá + tồn kho
- 💰 Số dư cá nhân
- 💳 Nạp tiền bằng QR chuyển khoản
- 🧾 Lịch sử giao dịch
- 👨‍💻 Hỗ trợ
- 🔑 Tự giao key khi tài khoản có đủ số dư và kho còn key
- Admin thêm key vào kho
- Admin duyệt tiền nạp

## Chạy

1. Cài Python 3.10+
2. Copy `.env.example` thành `.env`
3. Điền `BOT_TOKEN`, `ADMIN_IDS` và thông tin ngân hàng.
4. Cài thư viện:

```bash
pip install -r requirements.txt
```

5. Chạy:

```bash
python bot.py
```

Bot dùng polling nên chưa cần domain/server HTTPS.

## Admin

- `/products` — xem danh sách sản phẩm
- `/addkey PRODUCT_ID KEY` — thêm 1 key vào kho
- `/duyet DEPOSIT_ID` — duyệt giao dịch nạp tiền
- `/addbalance USER_ID AMOUNT` — cộng số dư thủ công

Ví dụ:

```text
/addkey 3 MIGUL-LITE-XXXX-XXXX
```

`PRODUCT_ID` xem bằng `/products`.

## Thanh toán

Bản này dùng quy trình nạp tiền có admin duyệt để dễ triển khai và tránh tự xác nhận giao dịch sai. QR được tạo từ thông tin ngân hàng trong `.env`.

Nếu muốn tự động cộng tiền theo giao dịch ngân hàng, cần nối thêm API/webhook của nhà cung cấp thanh toán phù hợp; không nên hard-code thông tin đăng nhập ngân hàng vào bot.
