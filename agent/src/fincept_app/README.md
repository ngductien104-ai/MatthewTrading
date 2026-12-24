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
| Danh mục, bàn phân tích, hồ sơ và cảnh báo IPS | tất cả, kèm hàng đợi chung | chỉ của mình | không |
| Khuyến nghị | tất cả, đăng, gỡ | chỉ khuyến nghị được bật cho khách | không |
| Bản tin trưa, chiều | có, thêm phần về khách | phần chung | không |
| Bản tin sáng, Quant, AI Chat | có | không | không |

Cấp quyền: mở danh mục của khách, bấm *Mời khách xem*, gửi link (một lần, hạn 7 ngày). Khách mở link thì chủ app nhận tin và duyệt trong
*Quyền xem*. Thu hồi có hiệu lực ở lệnh gọi kế tiếp. Đường API mới mặc định chỉ dành cho chủ app; `tests/test_fincept_app.py` quét mọi đường.

## Mã hoá

- Điện thoại tới máy này: mã hoá đầu cuối (ECDH P-256, AES-256-GCM, `seal.py`) bên trong HTTPS. Máy chủ trung gian chỉ thấy gói đã mã hoá, kích thước
  và thời điểm. Khoá mới mỗi lần app khởi động; khoá công khai đi theo nút của bot.
- Tin nhắn bot không chứa tên, tài khoản, số tiền, câu hỏi hay câu trả lời, vì tin nhắn bot nằm trên máy chủ Telegram.
- Với Tailscale Funnel, HTTPS mở ngay trên máy này. Với Cloudflare, mã nguồn trang tải qua máy chủ của họ, nên không chống được việc họ chủ động sửa trang.
- Trên đĩa máy này, sổ khách của website và `.fincept_app/` không được app mã hoá; cần bật BitLocker cho ổ đĩa.
- AI Chat gửi phần dữ liệu cần cho câu hỏi tới Claude (Anthropic) để trả lời.

## Bàn phân tích Portfolio

SECTORS, PERF/RISK, OPTIMIZE… không được viết lại. `/desk/` nạp thẳng file JS trong thư mục website ở chế độ chỉ xem của nó, nên website sửa công thức
thì app theo. `desk-shim.js` thay nguồn dữ liệu, nơi lưu trữ và ẩn các nút phải ghi vào kho website; `desk.py` chỉ cho đọc các file trong `FILES`.

- Lịch sử giá đọc từ kho EOD của website, phiên mới nhất lấy ở bảng giá; giá phiên trước lệch tham chiếu thì hỏi DataPro.
- P/E, P/B: `agent/data/vn_reference/valuation_ratios.csv`, chụp từ VNDIRECT MCP rồi nhân theo giá. **Phải chụp lại sau mỗi mùa báo cáo** (chỉ Claude gọi
  được VNDIRECT). Không dùng EPS của DataPro: sai với ngân hàng.
- Mục tiêu và chỉ số tự tạo lưu trong `desk.sqlite3`, riêng từng người xem, không chung với trình duyệt mở website.

## Khuyến nghị, IPS, bản tin

- **Khuyến nghị** đăng trong app nằm ở `.fincept_app/signals.json`. Khuyến nghị đăng trên website sau mốc `since` trong file đó cũng tự hiện; cũ hơn thì ẩn, kho website giữ nguyên.
  Mặc định chỉ chủ app thấy, bật từng cái thì khách thấy.
- **IPS**: câu hỏi, cách chấm và cách ghi là `server/ips.py` của website, nên app và website chung một hồ sơ. Đây là chỗ duy nhất app ghi vào kho website. Khách gửi được một lần, chủ app sửa
  được. Cảnh báo tính trên máy chủ bằng `ips-engine.js` và `portfolio-engine.js` của website qua Node (`ips_check.js`).
- **Bản tin** chạy trong app các ngày thứ Hai tới thứ Sáu: sáng 08:20, trưa 11:35, chiều 15:10; máy bật trễ thì chạy bù (tới 11:00, 14:00, 22:00). Ngày không có phiên thì bỏ bản trưa và chiều. Số do
  Python tính, Claude CLI chỉ viết lời và không có công cụ; câu nào có con số không nằm trong dữ liệu thì bị bỏ. Claude không nhận tên hay tài khoản khách. Bot chỉ báo "đã có bản tin".

News: app hỏi lại mỗi phút khi thẻ đang mở, đọc cả các nguồn đang bật trên website.

## Mã nguồn

| File | Việc |
|---|---|
| `sources.py` | Đọc DataPro và kho của website, chỉ đọc |
| `analytics.py` | Toàn cảnh, danh mục, theo dõi khuyến nghị, quét kỹ thuật |
| `desk.py`, `static/desk*` | Bàn phân tích Portfolio: chạy chính mã JS của website |
| `signals.py` | Khuyến nghị: đăng, bật cho khách, gỡ, gộp với website |
| `ips.py`, `ips_check.js` | Bảng hỏi IPS, hồ sơ rủi ro, cảnh báo |
| `briefs.py` | Bản tin sáng, trưa, chiều và đồng hồ chạy |
| `access.py` | Link mời, duyệt, thu hồi |
| `chat.py`, `query.py` | Phiên Claude CLI và công cụ tra cứu của nó |
| `seal.py` | Mã hoá đầu cuối |
| `app.py` | API, cầu sang QuantTrading, bot, đường hầm |

Dữ liệu chạy nằm ở `agent/.fincept_app/` (hội thoại, quyền truy cập) và không vào git.

Sửa hay nhập lại danh mục làm trên website. App so số phiên bản của sổ ở mỗi lần đọc và điện thoại hỏi mỗi phút, nên sổ mới hiện trong vòng một phút; quyền xem và IPS đi
theo khách. Sổ mới không còn khách nào thì khách đó vẫn vào được app nhưng không có danh mục.
