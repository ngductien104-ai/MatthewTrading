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
| Bản tin sáng, trưa, chiều | có, thêm phần về khách | phần chung | không |
| AI Chat, QuantTrading | có | không | không |
| Dự Báo | mọi câu hỏi, vẽ và gửi | chỉ câu của mình | không |
| Xsigma Chat | mọi phòng | chỉ phòng của mình | không |

Cấp quyền: mở danh mục của khách, bấm *Mời khách xem*, gửi link (một lần, hạn 7 ngày). Khách mở link thì chủ app nhận tin và duyệt trong
*Quyền xem*. Thu hồi có hiệu lực ở lệnh gọi kế tiếp.

Khách mới chưa có danh mục trong sổ: *Khách trên app* → *Link cho khách mới*. Link dùng chung, vào ngay, tối đa 200 người; họ tự nhập danh mục (`own.py`), không lẫn vào sổ của website và chưa
có hồ sơ IPS. Đổi hay tắt link chỉ chặn người mới. Ai bị thu hồi thì không vào lại bằng link này được.

Đường API mới mặc định chỉ dành cho chủ app; `tests/test_fincept_app.py` quét mọi đường.

## Mã hoá

- Điện thoại tới máy này: mã hoá đầu cuối (ECDH P-256, AES-256-GCM, `seal.py`) bên trong HTTPS. Máy chủ trung gian chỉ thấy gói đã mã hoá, kích thước
  và thời điểm. Khoá riêng nằm ở `.fincept_app/seal.key` (Windows mã hoá theo tài khoản người dùng), giữ nguyên qua các lần khởi động; xoá file này là đổi khoá và mọi nút cũ hết dùng được. Khoá công khai đi theo nút của bot.
- Tin nhắn bot không chứa tên, tài khoản, số tiền, câu hỏi hay câu trả lời, vì tin nhắn bot nằm trên máy chủ Telegram.
- Với Tailscale Funnel, HTTPS mở ngay trên máy này. Với Cloudflare, mã nguồn trang tải qua máy chủ của họ, nên không chống được việc họ chủ động sửa trang.
- Trên đĩa máy này, sổ khách của website và `.fincept_app/` không được app mã hoá; cần bật BitLocker cho ổ đĩa.
- AI Chat gửi phần dữ liệu cần cho câu hỏi tới Claude (Anthropic) để trả lời. Xsigma Chat không gửi gì tới Claude, trừ khi chủ app bấm *Hỏi Claude* trong phòng: khi đó ba câu hỏi gần nhất của khách được chép sang AI Chat để chủ app xem lại rồi mới gửi.

- AI Chat đã mở dữ liệu khách thì cả cuộc trò chuyện đó mất quyền ra web (`guard.py`, Claude CLI gọi trước mỗi công cụ). Chỗ nào không chắc là dữ liệu công khai thì tính là dữ liệu khách.

## Canh và nhật ký

- Tác vụ Windows *FinceptTerminal Watch* chạy `watch.py` 5 phút một lần: hai app, đường vào từ Internet, ổ đĩa chứa sổ khách, và DataPro trong giờ giao dịch. Hỏng hai lượt liền thì bot báo chủ app, chạy lại thì báo tiếp.
  Máy tắt thì không gửi được gì; tin chỉ đến khi máy bật lại.
- Tác vụ Windows *FinceptTerminal Review* chạy `review.py` lúc 15:20 và 20:30: đọc báo cáo mới trong vault (chỉ đọc), rút mốc ngày và mốc giá vào `.fincept_app/reviews.json`, so với giá đóng cửa DataPro rồi nhắn
  riêng chủ app. Mỗi mốc nhắn một lần (mốc ngày: trước 3 ngày và đúng ngày). Báo cáo về tài khoản khách chỉ báo số lượng. Bản dễ đọc: `so-su-kien.md`. Vàng, crypto, tỷ giá chưa so giá được, chỉ nhắc theo ngày.
  Bỏ qua MOC, tin tức, bản tin, CSKH và bản nháp của từng ghế khi thư mục đã có bản kết luận.
- Nhật ký: `.fincept_app/app.log` và `.quant_app/app.log`, quá 2 MB thì xoay sang `.1.log`.

## Bàn phân tích Portfolio

SECTORS, PERF/RISK, OPTIMIZE… không được viết lại. `/desk/` nạp thẳng file JS trong thư mục website ở chế độ chỉ xem của nó, nên website sửa công thức
thì app theo. `desk-shim.js` thay nguồn dữ liệu, nơi lưu trữ và ẩn các nút phải ghi vào kho website; `desk.py` chỉ cho đọc các file trong `FILES`.

- Lịch sử giá đọc từ kho EOD của website, phiên mới nhất lấy ở bảng giá; giá phiên trước lệch tham chiếu thì hỏi DataPro.
- P/E, P/B: `agent/data/vn_reference/valuation_ratios.csv`, chụp từ VNDIRECT MCP rồi nhân theo giá. **Phải chụp lại sau mỗi mùa báo cáo** (chỉ Claude gọi
  được VNDIRECT). Không dùng EPS của DataPro: sai với ngân hàng.
- Mục tiêu và chỉ số tự tạo lưu trong `desk.sqlite3`, riêng từng người xem, không chung với trình duyệt mở website.

## Dự Báo

- Thẻ đầu tiên của app. Người hỏi chọn mã, khung nến và kỳ (nến 15 phút: 1 phiên, 1 tuần; nến 1 ngày: 1 tuần, 1 tháng, 3 tháng) và **Con người** hoặc **Quant AI**.
- **Con người**: bot báo chủ app, chủ app mở câu hỏi, vẽ trên biểu đồ (đường xu hướng, kênh giá, hỗ trợ, kháng cự, bars pattern), viết nhận định rồi gửi. Bản nháp giữ trên máy đang vẽ. Gửi rồi vẫn sửa được.
- **Quant AI** (`quantcast.py`): dải giá theo biến động của mã nhân với phân vị đo trên 140 mã, và xác suất chạm từng mốc. Mô hình không đoán hướng: khi kiểm chứng 2018–2026, mọi mô hình
  đoán tăng giảm đều chỉ đúng 47–53%. Dải 80% chứa giá thật 80–82% số lần khi chấm trên 2022–2026. Đo lại: `python -m src.fincept_app.quantcast`.
  Khung 15 phút: dải 80% chứa giá thật 80,0% (1 phiên) và 79,4% (1 tuần) khi học tới hết 2024 rồi chấm 2025–2026 trên 123 mã; từng tháng riêng lẻ dao động 66–91%.
- **Nến 15 phút** (`bars15.py`) gộp từ nến 5 phút của DataPro, có từ khoảng giữa 2022 (VN30F1M từ 11/2017), chỉ cho chứng khoán Việt Nam. Dữ liệu trễ hơn nến ngày (hay gặp ở mã HNX) thì app báo và không dự báo.
  Khung ngày dùng toàn bộ lịch sử DataPro có. Hội đồng nhận sẵn các file `gia_*.csv` chung cho cả năm agent.
- **AI Technical Agent** (`panel.py`): chỉ chủ app chạy được; khách thấy mục này nhưng không chọn được, máy chủ cũng từ chối. App giao preset `technical_analysis_panel` cho QuantTrading
  (cần `QuantTrading.bat` đang chạy, dùng tài khoản Claude đã đăng nhập trên máy, không cần API key). Agent cuối ghi `forecast.json` vào `.quant_app/casts/<id>/` và tự chạy `panel.py` để kiểm;
  app kiểm lại lần nữa rồi mới vẽ. Phần trăm kịch bản là đánh giá của agent, chưa kiểm chứng trên quá khứ.
- Ý tưởng dự báo phân vị lấy từ mô-đun GluonTS của AI Quant Lab, mã viết lại từ đầu: mã của Fincept Terminal là AGPL, đưa vào app cho khách dùng thì phải công khai mã. Đừng chép mã từ đó sang.
- **Miễn phí 1 tháng, rồi Pro** (`plans.py`): tháng miễn phí tính từ câu hỏi đầu tiên của từng khách. Hết hạn thì không hỏi thêm được (máy chủ chặn), dự báo cũ vẫn xem được. Khách bấm Nâng cấp Pro thì bot báo chủ app;
  chủ app bật Pro 1, 3, 6 hoặc 12 tháng ở trang Khách trên app. App không thu tiền. Thu hồi rồi mời lại không được thêm tháng miễn phí.
- Mỗi khách tối đa 30 câu Quant AI và 10 câu Con người trong 24 giờ. Dữ liệu ở `.fincept_app/forecasts/`.

## Xsigma Chat

- Khách không có AI riêng. Khách nhắn trong thẻ *Xsigma Chat*, chủ app đọc ở *AI Chat → Khách nhắn* và tự trả lời. **Không** nối khách vào Claude Code của chủ app: điều khoản Anthropic không cho dùng gói
  đăng ký cá nhân để phục vụ người khác.
- Gửi kèm được: biểu đồ một mã, danh mục của chính khách đó, báo cáo QuantTrading (chỉ chủ app). Câu trả lời của Claude chuyển bằng nút *Gửi khách*; khối `chart` và `stats` trong tin vẫn là hình tương tác.
- Trả lời từng tin và gửi ảnh: cả hai bên, khách tối đa 30 ảnh trong 24 giờ (dán Ctrl+V hoặc *Gửi kèm → Ảnh*), JPG/PNG/WebP; máy chủ vẽ lại thành WebP nên mất thông tin ẩn trong file gốc, lưu ở `.fincept_app/xchat/<khách>/`.
- Báo cáo là bản chụp lúc gửi, khách không đọc được kho QuantTrading. Biểu đồ và danh mục chỉ lưu mã, người xem tự lấy số mới theo quyền của họ.
- Bot chỉ báo có tin mới, không kèm tên hay nội dung; đang mở phòng thì không nhắc, chưa đọc thì không nhắc dồn trong 10 phút. Khách tối đa 10 tin một phút.
- *Thu hồi* xoá hẳn nội dung và báo cáo của tin đó trên máy. Thu hồi quyền của khách thì khách mất phòng, chủ app vẫn đọc lại được.

## Hướng dẫn cho khách mới

Lần đầu mở app, khách được dẫn qua từng thẻ trên màn hình thật (`TOUR` và `tour()` trong `static/app.js`); nút **?** mở lại. "Đã xem" nhớ trên từng máy. Khách vào từ tin nhắn hay bản tin của bot thì để
lần mở sau. Bảng hỏi IPS chờ hướng dẫn đóng rồi mới hiện. Đổi bố cục một thẻ thì kiểm tra lại ô `at` của bước tương ứng: không thấy chỗ cần chỉ thì bước đó chỉ còn sáng thẻ ở thanh dưới.

## Khuyến nghị, IPS, bản tin

- **Khuyến nghị** đăng trong app nằm ở `.fincept_app/signals.json`. Khuyến nghị đăng trên website sau mốc `since` trong file đó cũng tự hiện; cũ hơn thì ẩn, kho website giữ nguyên.
  Mặc định chỉ chủ app thấy, bật từng cái thì khách thấy.
- **IPS**: câu hỏi, cách chấm và cách ghi là `server/ips.py` của website, nên app và website chung một hồ sơ. Đây là chỗ duy nhất app ghi vào kho website. Khách gửi được một lần, chủ app sửa
  được. Cảnh báo tính trên máy chủ bằng `ips-engine.js` và `portfolio-engine.js` của website qua Node (`ips_check.js`).
- **Bản tin** chạy trong app các ngày thứ Hai tới thứ Sáu: sáng 08:20, trưa 11:35, chiều 15:10; máy bật trễ thì chạy bù (tới 11:00, 14:00, 22:00). Ngày không có phiên thì bỏ bản trưa và chiều. Số do
  Python tính, Claude CLI chỉ viết lời và không có công cụ; câu nào có con số không nằm trong dữ liệu thì bị bỏ. Claude không nhận tên hay tài khoản khách. Bot chỉ báo "đã có bản tin".
  Bản sáng kèm bài nhận định thị trường website đã lấy (`market_view` trong `bulletin.json`), giữ nguyên lời và ghi nguồn; chỉ nhận bài đăng đúng ngày.

News: app hỏi lại mỗi phút khi thẻ đang mở, đọc cả các nguồn đang bật trên website.

## Mã nguồn

| File | Việc |
|---|---|
| `sources.py` | Đọc DataPro và kho của website, chỉ đọc |
| `analytics.py` | Toàn cảnh, danh mục, theo dõi khuyến nghị, quét kỹ thuật |
| `desk.py`, `static/desk*` | Bàn phân tích Portfolio: chạy chính mã JS của website |
| `signals.py` | Khuyến nghị: đăng, bật cho khách, gỡ, gộp với website |
| `forecasts.py`, `plans.py`, `panel.py`, `bars15.py`, `quantcast.py`, `quantcast.json`, `static/board.js` | Thẻ Dự Báo, mô hình vùng giá, biểu đồ vẽ được |
| `ips.py`, `ips_check.js` | Bảng hỏi IPS, hồ sơ rủi ro, cảnh báo |
| `briefs.py` | Bản tin sáng, trưa, chiều và đồng hồ chạy |
| `access.py` | Link mời, link dùng thử, duyệt, thu hồi |
| `own.py` | Danh mục khách mới tự nhập |
| `xchat.py` | Xsigma Chat: phòng của từng khách, báo cáo gửi kèm |
| `chat.py`, `query.py` | Phiên Claude CLI và công cụ tra cứu của nó |
| `review.py` | Sổ sự kiện rút từ báo cáo và nhắc xem lại |
| `seal.py` | Mã hoá đầu cuối |
| `app.py` | API, cầu sang QuantTrading, bot, đường hầm |

Dữ liệu chạy nằm ở `agent/.fincept_app/` (hội thoại, quyền truy cập) và không vào git.

Sửa hay nhập lại danh mục làm trên website. App so số phiên bản của sổ ở mỗi lần đọc và điện thoại hỏi mỗi phút, nên sổ mới hiện trong vòng một phút; quyền xem và IPS đi
theo khách. Sổ mới không còn khách nào thì khách đó vẫn vào được app nhưng không có danh mục.
