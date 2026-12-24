# QuantTrading: Telegram Mini App

Chọn một nhóm agent (swarm preset) hoặc một agent, chọn model Claude và mức suy nghĩ, rồi đọc báo cáo ngay trong
Telegram. Mọi thứ chạy trên máy này bằng `claude -p` (gói Claude của anh), dữ liệu lấy từ DataPro và VNDIRECT MCP.

## Chạy

1. Bấm đúp `QuantTrading.bat` ở gốc repo. Máy phải bật và cửa sổ phải mở thì app mới dùng được.
2. Trên Telegram mở bot, bấm Start (lần đầu), rồi bấm nút **QuantTrading** cạnh ô nhập tin.

URL tunnel đổi mỗi lần khởi động; nút menu tự cập nhật, còn nút trong tin nhắn cũ sẽ hết tác dụng.

## Cấu hình (`agent/.env`)

| Biến | Ý nghĩa |
|---|---|
| `QUANT_TELEGRAM_TOKEN` | token bot |
| `QUANT_OWNER_ID` | id Telegram của người duy nhất được dùng app |
| `QUANT_PARALLEL` | số agent chạy cùng lúc, mặc định 2 (máy 8 GB RAM) |
| `QUANT_PUBLIC_URL` | URL HTTPS cố định trỏ về cổng 8820; để trống thì dùng Cloudflare quick tunnel. Máy này dùng Tailscale Funnel, đường `/qt` (gõ trong PowerShell: `tailscale funnel --bg --https=8443 --set-path=/qt http://127.0.0.1:8820`) |

## Cách một phiên chạy

- Tab **Hỏi**: câu hỏi tự do (`POST /api/ask`) cho một nhóm, hoặc cho 1–4 agent lẻ ở bất kỳ nhóm nào. Từ 2 agent trở lên có
  thêm bước tổng hợp. Câu hỏi đứng đầu nhiệm vụ của mọi agent; ô nhập của preset còn trống thì lấy theo câu hỏi.
- Tab **Nhóm agent**: điền đề bài theo từng ô của preset và xem prompt (`POST /api/runs`).
- File đính kèm: tối đa 8 file, 25 MB một file, lưu trong thư mục của phiên. Agent đọc tại máy, không gửi sang OCR bên ngoài.
- Mỗi bước là một tiến trình Claude riêng. Prompt hệ thống = `STANDARDS.md` + vai trò + `system_prompt` trong YAML
  + bảng đổi tên công cụ (`prompts.py`). Sửa preset hoặc STANDARDS là app nhận ngay, không cần khởi động lại.
- Preset phân tích doanh nghiệp chạy Phase 0 trước; thiếu `FACTS.md` thì cổng đóng và phiên dừng.
- Bước lỗi hoặc hết quota: bấm "Chạy tiếp từ bước dở", các bước đã xong được giữ nguyên.
- Báo cáo nhận khối ```` ```stats ```` và ```` ```chart ```` (đường, nến, cột, thanh, tỷ trọng, khoảng, ma trận). Agent học cú pháp ở
  `src/skills/report-visuals/SKILL.md`; `visuals.py` kiểm lỗi và nạp file số; `static/charts.js` vẽ. Khối hỏng không làm hỏng phiên.
- Giao diện: nút bảng màu ở trang Hỏi và trong báo cáo (Theo Telegram, Sáng, Tối, Fincept Terminal), nhớ trên từng máy.
- Phiên xong thì báo cáo cuối được chép vào vault Obsidian, thư mục `45_QuantTrading/`, thêm một dòng ở `QuantTrading_MOC`
  và link tới MOC của mã được hỏi (`vault.py`). Lỗi khi lưu hiện ở trang phiên và được thử lại ở lần khởi động sau.
- Agent chạy ở permission mode `auto`, không commit, không push. Phiên lưu ở `agent/.quant_app/runs/` (không vào git).

## Bảo mật

URL nằm trên Internet nhưng mọi API đòi `initData` do Telegram ký, còn hạn 24 giờ và đúng `QUANT_OWNER_ID`.
Lộ token bot là lộ quyền chạy app: vào @BotFather, `/revoke`, rồi thay token trong `.env`.

Test: `cd agent && ../.venv/Scripts/python.exe -m pytest tests/test_quant_app.py`
