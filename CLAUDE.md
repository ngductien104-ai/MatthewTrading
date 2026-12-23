# MatthewTrading — hướng dẫn cho AI agent

Fork của vibe-trading cho **thị trường chứng khoán Việt Nam** (HOSE/HNX/UPCOM):
skill phân tích, preset swarm, backtest, bản tin thị trường hằng ngày.
Ngôn ngữ làm việc: tiếng Việt.

---

## 🇻🇳 Nguồn dữ liệu: DataPro + VNDIRECT MCP (KHÔNG dùng vnstock)

> **Đọc trước khi viết bất kỳ dòng code lấy dữ liệu VN nào.**

Gói vnstock đã **huỷ ngày 13/11/2026** (xác thực ngừng từ 10/11/2026). Không
`import vnstock` / `vnstock_data` / `vnstock_ta` / `vnstock_news` ở bất kỳ đâu;
MCP `vnstock` và các tool `vn_*` đã gỡ. Còn hai nguồn sự thật:

| Loại dữ liệu | Nguồn | Gọi |
|---|---|---|
| Giá, KL, GTGD, giá tham chiếu, khối ngoại & tự doanh theo mã, thoả thuận, chỉ số, phái sinh, ETF, danh sách mã | **DataPro** | Python `vndata.price.*`, `vndata.reference.symbols()` · MCP `datapro` |
| Chỉ báo kỹ thuật | **tự tính trên giá DataPro** | `vndata.ta.indicator()` |
| Tin tức (tiêu đề + link) | **RSS nhà xuất bản** | `vndata.news.rss()` |
| Chỉ số tài chính & định giá, chỉ số ngân hàng, ICB, rổ chỉ số, sự kiện DN, lãnh đạo, khối ngoại tổng sàn, độ rộng sàn, quỹ mở, hàng hoá, lịch GD | **VNDIRECT MCP** | connector "VNDIRECT MCP", tool `FINFO_API__*` |
| **BCTC từng dòng + thuyết minh** | **PDF gốc** | `agent/scripts/evidence_pack.py` (Phase 0) |
| Vĩ mô VN | cơ quan công bố gốc (GSO, NHNN, BTC) | crawl4ai, ghi nguồn |
| Tỷ giá, DXY | Yahoo (`yfinance`, venv dự án) | `USDVND=X`, `DX-Y.NYB` |

**VNDIRECT MCP chỉ gọi được từ Claude / subagent** (OAuth, tool tên đầy đủ dạng
`mcp__<id-connector>__FINFO_API__get_ratios`; tìm bằng `ToolSearch("FINFO_API")`).
Python không có đường tới nó: `vndata.fundamental/macro/corporate` và
`vndata.reference.company/events/...` **cố ý raise `SourceUnavailable`** chỉ sang
VNDIRECT — không tự chế nguồn thay, không ước tính thay số. ICB cấp 2 và rổ VN30
mà Python cần hằng ngày (bản tin, backtest, learning loop) đọc từ **snapshot**
`agent/data/vn_reference/` lấy qua VNDIRECT.

**Swarm phân tích chạy bằng subagent Claude** (runtime OpenRouter đã chết) → agent
gọi thẳng tool VNDIRECT MCP cho số cơ bản, Python (`$HOME\.venv` hoặc `.venv`)
cho giá DataPro.

Bảng tool đầy đủ, cú pháp `get_ratios`, mã `ratioCode`, các bẫy đơn vị đã đo
(tỷ lệ là **phân số**; `EBITDA_TR` hỏng; `0` ở hàng hoá/quỹ = **thiếu số**):
skill **`data-routing`** và `VN_DATA_SOURCE.md`. Kiểm nguồn trước một phiên dài:

```bash
.venv/Scripts/python.exe agent/scripts/vn_preflight.py
```

---

## 📜 BẮT BUỘC: tuyên bố tiêu chuẩn cho mọi agent trong preset

`agent/src/swarm/STANDARDS.md` là bộ tiêu chuẩn chung của mọi preset. Runtime Python tự chèn vào đầu
prompt (`build_worker_prompt`). Khi chạy preset bằng **subagent**, dòng đầu prompt của từng subagent phải
yêu cầu đọc hết file này (đường dẫn tuyệt đối) trước khi làm bất cứ việc gì, rồi mới tới vai trò trong YAML.
Sửa tiêu chuẩn thì chỉ sửa file đó, không chép vào từng preset.

---

## 🚦 BẮT BUỘC: Phase 0 trước mọi swarm phân tích doanh nghiệp

**Không chạy bất kỳ preset phân tích/đánh giá doanh nghiệp nào (fundamental_research_team,
equity_research_team, value_investing_committee, risk_committee…) trước khi có thư mục bằng chứng gốc.**
Agent chỉ được viết sau khi `FACTS.md` tồn tại.

```bash
# venv DỰ ÁN (có crawl4ai + fitz + pdfplumber). $HOME/.venv KHÔNG có fitz.
./.venv/Scripts/python.exe agent/scripts/evidence_pack.py <MÃ> --outdir _<mã>_research --auto
```

Script cào `finance.vietstock.vn/<MÃ>/tai-tai-lieu.htm`, tải PDF từ `static2.vietstock.vn` (không cần
login), đo lớp text từng trang, trích sẵn phần có text và ghi `EVIDENCE_MANIFEST.md`.
**Ưu tiên bản SOÁT XÉT bán niên** — thuyết minh đầy đủ nhất và có ý kiến kiểm toán.
Nếu doanh nghiệp có **công ty con đã niêm yết**, tải luôn BCTC của nó.

**PDF scan / ảnh tài liệu → PaddleOCR-VL qua API (mặc định)** — đủ dấu tiếng Việt, bảng ra HTML,
20.000 trang/ngày; token ở `agent/.env` (`PADDLEOCR_TOKEN`), chạy ngoài sandbox:

```bash
.venv/Scripts/python.exe agent/scripts/paddle_ocr_api.py <url|file.pdf> [...] --docs _<mã>_research/docs --out _<mã>_research/ocr_md
```

URL được tải về `--docs` rồi upload (máy chủ Baidu tải thẳng từ Vietstock bị 408). Đường sang Baidu hay
rớt nên script cắt khúc 20 trang và tự thử lại; ~1–2 phút/khúc. Số đưa vào `FACTS.md` vẫn phải kiểm tổng.

Dự phòng khi API hỏng — **PaddleOCR cục bộ** (venv riêng):

```bash
.venv-ocr/Scripts/python.exe agent/scripts/paddle_ocr.py <file.pdf|ảnh|thư mục> --pages 7-15 --out <dir>
```

Ra `pNN.txt` + `pNN.json` (hộp chữ + điểm tin cậy). Chữ số khớp 100% BCTC đã kiểm, nhưng **mất dấu tiếng
Việt kép** (giới hạn từ điển model). Dùng làm lớp trích nhanh: grep số, tìm trang thuyết minh, đối chiếu chữ
số trong bảng. Văn xuôi và số chịu lực vẫn đọc ảnh bằng vision rồi kiểm tổng. PaddleOCR-VL bị segfault trên
CPU 8GB, nên không dùng cục bộ. Nếu Playwright không spawn được Chromium, lấy danh mục PDF bằng trình duyệt
tích hợp rồi gọi `download/inspect/render` của `evidence_pack.py`.

Sau khi có tài liệu, làm đủ 5 bước rồi mới sang Phase 1:
1. Đọc mục lục → ánh xạ trang PDF ↔ trang tài liệu (thường lệch +2).
2. Đọc ý kiến kiểm toán/soát xét — có ngoại trừ hoặc đoạn nhấn mạnh không.
3. Đọc bảng cân đối → lấy **số hiệu thuyết minh** cho từng khoản cần soi.
4. Render đúng dải trang đó (`--render 8-56`, 200 DPI) → đọc bằng vision →
   **kiểm đẳng thức tổng cộng từng bảng**, số không khớp thì không dùng.
5. Ghi `FACTS.md`: mỗi số kèm nguồn + số trang, gắn nhãn `[gốc]` / `[thứ cấp]` / `[giả định]` /
   `[khoảng chặn]`. **Cấm ghế nào dùng số ngoài sổ.**

**Cổng chặn:** vấn đề treo trọng yếu chưa giải → dừng, giao memo thiếu bằng chứng, KHÔNG viết
báo cáo đầu tư. Mục "bất khả giải" phải **chặn khoảng** (cận trên/cận dưới + cách dựng), cấm ghi
"không giải được" rồi đi tiếp.

**Vì sao bắt buộc:** swarm MWG 07/09/2026 ra báo cáo **tin cậy 58%** với 5 vấn đề treo — không mục nào
thực sự bất khả giải, chúng chưa được giải vì **không agent nào mở BCTC gốc**. Đọc thuyết minh xong
(~45 phút) đóng **23/44** vấn đề, gồm cả hai mục từng bị xếp "bất khả giải". Chi tiết quy trình 4 pha
2 cổng: memory `workflow-research-desk-v2`.

---

## 🧠 Atlas — bộ não ngành & doanh nghiệp toàn cầu

Kho tri thức dài hạn ở `Obsidian/MatthewObsidian/25_Atlas/`. Khi anh nói "học tiếp",
`/atlas`, hoặc hỏi về một ngành / doanh nghiệp nước ngoài (chuỗi giá trị, quy mô, đối
thủ, bản đồ toàn cầu): đọc `25_Atlas/_HeThong/KIEN_TRUC.md` (luật + schema) rồi chạy

```bash
cd agent && ../.venv/Scripts/python.exe -m src.atlas.status
```

để biết mục kế tiếp trong `_HeThong/HANG_DOI.md`. Quy trình: skill `industry-atlas`
(ngành) và `company-atlas` (hồ sơ L3 từ BCTN gốc). Đóng phiên bằng
`python -m src.atlas.schema` (phải sạch lỗi) + cập nhật `HANG_DOI.md` và
`NHAT_KY_HOC.md`. Số chỉ vào Atlas khi có nguồn + năm + nhãn; trí nhớ model chỉ là nháp.

---

## 💻 Môi trường Python

| Env | Dùng cho |
|---|---|
| `.venv` (dự án) | backtest, `evidence_pack.py` (crawl4ai + fitz + pdfplumber), `yfinance`/`akshare` cho hàng hoá |
| `$HOME\.venv` | crawl4ai, stack NLP tiếng Việt, script bản tin |
| `.venv-ocr` | **PaddleOCR** (paddlepaddle CPU) — `agent/scripts/paddle_ocr.py` đọc PDF scan / ảnh tài liệu |

Gói vnstock có thể vẫn còn cài trong venv nhưng **không được import**.

---

## ⚠️ Quy tắc dữ liệu (BẮT BUỘC)

1. **Không bịa số.** Mọi số tài chính có nguồn thật; cross-check ≥2 nguồn
   (cafef.vn, vietstock.vn) bằng crawl4ai, lệch thì nêu rõ.
2. **DataPro và VNDIRECT MCP đều thiếu → crawl4ai** từ cafef/vietstock/web công
   ty rồi mới phân tích.
3. Khoản mục bất thường → đọc **thuyết minh BCTC** gốc, trích số trang.
4. Giờ giao dịch VN: 9:00–15:00; dữ liệu trong phiên chỉ có trong khung này.
