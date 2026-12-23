---
name: report-visuals
description: "Trình bày số liệu trong báo cáo QuantTrading: chọn thẻ thống kê, biểu đồ hay bảng; cú pháp khối chart và stats; quy tắc bảng và thống kê. Đọc trước khi viết báo cáo."
category: tool
---

# Trình bày số liệu trong báo cáo

Báo cáo đọc trên điện thoại rộng khoảng 390px. Mỗi hình phải trả lời một câu hỏi của người đọc; hình không đổi được kết luận thì bỏ.

## Bố cục

1. Kết luận 1–3 câu.
2. Một khối `stats` 2–6 thẻ: những số chống đỡ kết luận.
3. Các phần phân tích. Mỗi phần: câu nhận định trước, rồi biểu đồ hoặc bảng chứng minh.
4. Rủi ro, điều kiện khiến kết luận sai, nguồn.

Tối đa 4 biểu đồ cho một báo cáo, câu hỏi hẹp thì 0–1. Không vẽ lại số đã có trong bảng ngay cạnh.

## Chọn dạng

| Người đọc cần | Dùng |
|---|---|
| Vài con số chính | `stats` |
| Xu hướng theo thời gian | `line` |
| Giá kèm vùng mua, hỗ trợ, kháng cự | `candle` với `bands`, `lines` |
| So độ lớn, xếp hạng, đóng góp âm dương | `bar` (xếp sẵn từ lớn tới nhỏ) |
| Ít kỳ, so theo quý hoặc năm; phân phối | `column` |
| Một tổng chia tối đa 5 phần | `split` |
| Khoảng định giá, kịch bản thấp/giữa/cao | `range` |
| Ma trận tương quan, độ nhạy | `heat` |
| Tra từng số, nhiều đơn vị khác nhau | bảng Markdown |

- Hai đại lượng khác đơn vị: hai biểu đồ, hoặc quy cùng gốc 100. Không có trục kép.
- Một biểu đồ chỉ một đơn vị; ghi ở `unit`.
- `title` nói điều hình cho thấy ("Khối ngoại bán ròng 5 phiên liền"), không chỉ gọi tên dữ liệu. Đối chiếu tiêu đề với số đầu và số cuối của từng chuỗi trước khi nộp: -10,2% so với -10,9% là giảm ÍT hơn.

## Cú pháp

Khối `chart` là JSON trong hàng rào ba dấu huyền. `title` và `source` bắt buộc; `source` ghi nguồn và ngày dữ liệu. Số viết dạng JSON (1605.59), thiếu số thì `null`.

```chart
{"type":"line","title":"...","unit":"điểm","source":"DataPro, 23/12/2026","labels":["19/12","22/12","23/12"],"series":[{"name":"VN-Index","values":[1643.2,1619.6,1605.6]}],"lines":[{"name":"MA20","value":1650}],"bands":[{"name":"Vùng mua","from":1560,"to":1590}]}
```

| Loại | Trường dữ liệu | Giới hạn |
|---|---|---|
| `line` | `labels`, `series`; thêm `lines`, `bands` | 400 nhãn, 4 chuỗi |
| `candle` | `labels`, `ohlc`: [[mở, cao, thấp, đóng]]; thêm `series` (đường MA), `lines`, `bands` | 130 nến, 2 chuỗi |
| `column` | `labels`, `series`; thêm `lines` | 24 nhãn, 3 chuỗi |
| `bar` | `labels`, 1 `series` | 20 dòng |
| `split` | `labels`, 1 `series` không âm | 5 phần |
| `range` | `rows`: [{"name","low","mid","high"}]; thêm `lines` (ví dụ giá hiện tại) | 12 dòng |
| `heat` | `labels` là cột, mỗi `series` là một dòng | 10 × 10 |

Khối `stats` là một danh sách. `tone` là `up` (tốt lên, xanh) hoặc `down` (xấu đi, đỏ), bỏ trống nếu trung tính; `trend` là 2–60 số để vẽ đường nhỏ.

```stats
[{"label":"VN-Index","value":"1.605,59","delta":"-0,86%","tone":"down","note":"đóng cửa 23/12"},{"label":"Khối ngoại HOSE","value":"-230 tỷ","tone":"down"}]
```

## Lấy số bằng code, không gõ tay

Chuỗi dài hơn 12 điểm: dùng Python ghi JSON từ chính dữ liệu đã lấy (`json.dump(..., ensure_ascii=False)`, NaN đổi thành None) vào thư mục làm việc của bước, rồi trong báo cáo chỉ ghi tên file sau dấu @:

```chart
@gia_hpg.json
```

Dùng lại biểu đồ của agent trước: khối của họ có trường `file`, ghi `@` rồi tới đúng đường dẫn đó.

Ghi báo cáo xong, luôn chạy từ gốc repo và sửa tới khi in "Đạt":

```bash
.venv/Scripts/python.exe agent/src/quant_app/visuals.py <đường dẫn report.md>
```

## Bảng

- Tối đa 4 cột; cột đầu là tên. Nhiều hơn thì tách bảng hoặc đổi hàng thành cột.
- Đơn vị ghi ở tiêu đề cột, trong ô chỉ có số, để cột so được và app xếp thứ tự được.
- Cùng một cột cùng số chữ số thập phân. Số kiểu Việt Nam: 1.605,59. Thay đổi luôn có dấu + hoặc -.
- Xếp hàng theo cột quan trọng nhất, không theo bảng chữ cái. Quá 12 hàng thì chỉ giữ hàng đổi được kết luận.
- Thiếu số ghi "chưa có", không để trống, không ghi 0.

## Thống kê

- Đi kèm mỗi thống kê: cỡ mẫu, khoảng thời gian, tần suất. Mẫu dưới 30 thì nói rõ là yếu.
- Trung bình đi cùng độ lệch chuẩn hoặc trung vị. Đặt số hiện tại vào lịch sử bằng phân vị ("P/B ở phân vị 18% của 5 năm").
- Tương quan và hồi quy tính trên lợi suất, không trên giá. Ghi R² và khoảng tin cậy, không suy ra nhân quả.
- Backtest: lợi nhuận kèm sụt giảm tối đa, số lệnh, phí, kết quả ngoài mẫu.
- Xác suất tự ước lượng phải ghi là ước lượng chủ quan.
- Phương pháp chi tiết: `agent/src/skills/quant-statistics/SKILL.md`. Chọn nguồn dữ liệu: `agent/src/skills/data-routing/SKILL.md`.
- Không có số thì tả bằng chữ và nói thiếu gì. Không vẽ số ước chừng hay số nhớ lại.
