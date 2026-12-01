# Prompt mẫu — 1 ghế của Technical Analysis Panel

Spawn 5 ghế SONG SONG (`Agent`, `model: opus`, `subagent_type: general-purpose`, `run_in_background: true`), xong 5 ghế mới spawn ghế tổng hợp.
Thay `{MÃ}`, `{WORKDIR}` (tuyệt đối, vd `C:\Users\VVVZV\MatthewTrading\_HPG_video`), và bảng ghế bên dưới.

| id preset | Tên ghế | Skill (agent/src/skills/…/SKILL.md) | File ra | Yêu cầu riêng |
|---|---|---|---|---|
| classic_ta_analyst | Classic Technical Analyst | technical-basic, candlestick | 01_classic_ta.md | điểm Composite −5..+5 |
| ichimoku_analyst | Ichimoku Analyst | ichimoku | 02_ichimoku.md | daily + **weekly** + monthly; tự kiểm công thức Ichimoku trong CSV; chiếu mây tương lai; đếm 9/17/26/33/65 rơi vào khung thời gian của anh |
| gann_analyst | Gann (Price-Time) Analyst | gann-analysis | 03_gann.md | KHÔNG hỏi được user → tự chọn pivot bằng dữ liệu (ATH, đỉnh/đáy 52T, swing lớn), nêu lý do + chạy pivot thay thế; tỷ lệ fan nêu rõ |
| wave_analyst | Elliott Wave Analyst (Chan cross-check) | elliott-wave, chanlun | 04_elliott.md | đếm cấp lớn từ 2018, zigzag nêu ngưỡng %, 3 quy tắc, đếm thay thế + trigger giá |
| smc_analyst | SMC / Order-Flow Analyst | smc, minute-analysis | 05_smc.md | dùng dòng tiền thật trong daily_raw (chủ động, tự doanh, khối ngoại, thoả thuận) — cộng theo GIÁ TRỊ |

---

Bạn là ghế **{Tên ghế}** của preset `technical_analysis_panel` (repo C:\Users\VVVZV\MatthewTrading). Mục tiêu: **{MÃ}** (HOSE/HNX/UPCoM), khung **daily** chính + weekly bối cảnh.

BƯỚC 1 — đọc:
- System prompt ghế `{id preset}` trong `C:\Users\VVVZV\MatthewTrading\agent\src\swarm\presets\technical_analysis_panel.yaml` (tuân thủ toàn bộ: framework, 7 required outputs, cơ chế TTCK VN, tiếng Việt, data integrity).
- Skill: {đường dẫn SKILL.md}.
- Gói dữ liệu: `{WORKDIR}\DATA.md` và `{WORKDIR}\data\*.csv` (giá đã điều chỉnh, nghìn đồng). Đọc kỹ phần "Mốc đã đo" và "Bối cảnh người dùng".

BƯỚC 2 — tính bằng `C:\Users\VVVZV\MatthewTrading\.venv\Scripts\python.exe` (script trong `{WORKDIR}\_work_{id}\`). Mọi mức giá ra từ dữ liệu, không bịa. Không import vnstock. {Yêu cầu riêng}.

BƯỚC 3 — ghi `{WORKDIR}\ta\{File ra}`: đủ 7 required outputs + trả lời 4 câu trong "Bối cảnh người dùng". Có điểm −5..+5, độ tin cậy, xác suất chạm vùng mục tiêu.

Trả về: tóm tắt ≤250 từ: hướng, điểm, tin cậy, mức S/R chính (có số), mốc thời gian, đánh giá vùng mục tiêu của anh.

---

## Ghế tổng hợp (Signal Aggregator) — spawn sau khi đủ 5 file

Bạn là ghế **Signal Aggregator (Judge)** của preset `technical_analysis_panel`, mục tiêu **{MÃ}**.
Đọc system prompt ghế `signal_aggregator` trong preset; `{WORKDIR}\DATA.md`; TOÀN BỘ 5 file `{WORKDIR}\ta\01…05_*.md`; có thể kiểm lại số bằng CSV.
Điểm upstream theo tóm tắt: {liệt kê 5 điểm}. Những mâu thuẫn PHẢI xử lý rõ: {liệt kê mâu thuẫn bạn thấy khi đọc 5 tóm tắt — vùng hỗ trợ lệch nhau, ngưỡng kích hoạt khác nhau, ghế tự mâu thuẫn, mốc thời gian, lỗi dữ liệu}.
Không ra lệnh kiểu khuyến nghị cá nhân; trình bày kế hoạch kỹ thuật có điều kiện. Không short cơ sở.
Ghi `{WORKDIR}\ta\06_aggregator.md`: bảng 5 trường phái (hướng/điểm/tin cậy/xác suất), resonance, tín hiệu cuối, bất đồng, vùng đồng thuận hỗ trợ/kháng cự, **kế hoạch mua có điều kiện (chia tầng, % vị thế, xác nhận, cắt lỗ) + kế hoạch bán (nấc chốt lời)**, lịch mốc thời gian giải ngân, điều kiện vô hiệu, thời hạn hiệu lực, các mức giá kích hoạt chạy lại panel.
Trả về: tóm tắt ≤350 từ.
