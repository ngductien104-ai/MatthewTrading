# FinceptTerminal: Telegram Mini App

Đưa website Fincept Terminal vào Telegram: Dashboard, News, Portfolio, Trading Signals, QuantTrading và AI Chat (Claude).

## Chạy

Bấm đúp `FinceptTerminal.bat` ở gốc repo. Trong `agent/.env` cần `FINCEPT_TELEGRAM_TOKEN` và `FINCEPT_OWNER_ID`
(không có thì lấy `QUANT_OWNER_ID`). Thẻ Quant cần `QuantTrading.bat` đang chạy, vì hai app dùng chung một engine.

Địa chỉ cố định lấy từ `FINCEPT_PUBLIC_URL` trong `agent/.env`; máy này dùng Tailscale Funnel:
`tailscale funnel --bg --https=8443 http://127.0.0.1:8830`. Bỏ trống thì app mở đường hầm Cloudflare miễn phí, địa chỉ đổi mỗi lần khởi động.

## Ai xem được gì

| | Chủ app | Khách đã duyệt | Người khác |
|---|---|---|---|
| Thị trường, tin tức, trang từng mã | có | có, không kèm số khách đang giữ | không |
| Danh mục | tất cả | chỉ của mình | không |
| Tín hiệu, Quant, AI Chat | có | không | không |

Cấp quyền: mở danh mục của khách, bấm *Mời khách xem*, gửi link (một lần, hạn 7 ngày). Khách mở link thì chủ app nhận tin và duyệt trong
*Quyền xem*. Thu hồi có hiệu lực ở lệnh gọi kế tiếp. Đường API mới mặc định chỉ dành cho chủ app; `tests/test_fincept_app.py` quét mọi đường.

## Mã hoá

- Điện thoại tới máy này: mã hoá đầu cuối (ECDH P-256, AES-256-GCM, `seal.py`) bên trong HTTPS. Máy chủ trung gian chỉ thấy gói đã mã hoá, kích thước
  và thời điểm. Khoá mới mỗi lần app khởi động; khoá công khai đi theo nút của bot.
- Tin nhắn bot không chứa tên, tài khoản, số tiền, câu hỏi hay câu trả lời, vì tin nhắn bot nằm trên máy chủ Telegram.
- Với Tailscale Funnel, HTTPS mở ngay trên máy này. Với Cloudflare, mã nguồn trang tải qua máy chủ của họ, nên không chống được việc họ chủ động sửa trang.
- Trên đĩa máy này, sổ khách của website và `.fincept_app/` không được app mã hoá; cần bật BitLocker cho ổ đĩa.
- AI Chat gửi phần dữ liệu cần cho câu hỏi tới Claude (Anthropic) để trả lời.

## Mã nguồn

| File | Việc |
|---|---|
| `sources.py` | Đọc DataPro và kho của website, chỉ đọc |
| `analytics.py` | Toàn cảnh, danh mục, theo dõi khuyến nghị, quét kỹ thuật |
| `access.py` | Link mời, duyệt, thu hồi |
| `chat.py`, `query.py` | Phiên Claude CLI và công cụ tra cứu của nó |
| `seal.py` | Mã hoá đầu cuối |
| `app.py` | API, cầu sang QuantTrading, bot, đường hầm |

Dữ liệu chạy nằm ở `agent/.fincept_app/` (hội thoại, quyền truy cập) và không vào git.

Phát hành khuyến nghị và sửa danh mục vẫn làm trên website; app đọc lại trong vòng một phút.
