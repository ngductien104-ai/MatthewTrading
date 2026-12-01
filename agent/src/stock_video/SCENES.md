# storyboard.json — khuôn cảnh của engine video Xsigma

Engine: `engine.html`. Mẫu đầy đủ: `examples/TCB/storyboard.json` (25 cảnh, ~8 phút).

## Cấp gốc
```json
{"ticker":"TCB","date":"25/11/2026","bug":"PHÂN TÍCH TCB · 25/11/2026",
 "voice":"vi-VN-NamMinhNeural","rate":"+6%","scenes":[ ... ]}
```
Giọng: `vi-VN-NamMinhNeural` (nam, mặc định) hoặc `vi-VN-HoaiMyNeural` (nữ).
Tuỳ chọn: `"pitch":"-25Hz"` (hạ cao độ; NamMinh gốc ~138 Hz → −25Hz ~116 Hz, −35Hz ~107 Hz) và `"gap":0.5` (nghỉ giữa các câu, mặc định 0,35 s).
Phong cách "kể chuyện tài liệu" (nam trầm, nghỉ chậm rãi — đo từ clip mẫu ~99 Hz, ~4,3 âm tiết/giây): `"rate":"+6%","pitch":"-25Hz","gap":0.5`. Đo giọng: `_BSR_video/_voice_test/measure.py`.

## Trường chung mỗi cảnh
| Trường | Ý nghĩa |
|---|---|
| `type` | một trong các khuôn dưới đây |
| `chip` | nhãn góc trái (VIẾT HOA tự động). `chipColor`: mặc định vàng · `r` đỏ (rủi ro) · `g` xanh lá (kết luận tốt) · `b` xanh dương (phần kỹ thuật) · `p` tím |
| `title` | tiêu đề lớn. `titleStyle` để chỉnh cỡ khi dài (vd `"font-size:58px"`) |
| `source` | dòng nguồn góc phải dưới — BẮT BUỘC với cảnh có số |
| `min` | thời lượng tối thiểu (s); thực tế = max(min, độ dài lời đọc + 1,3 s) |
| `lines` | `[{ "sub": phụ đề hiển thị, "say": câu cho máy đọc }]` — mỗi câu ~8–18 giây |

**Markup chữ:** `[y]vàng[/y]` `[r]đỏ[/r]` `[g]xanh lá[/g]` `[b]xanh dương[/b]` `[p]tím[/p]` `[m]xám[/m]` `**đậm**` `\n` xuống dòng.

**`say` khác `sub`:** viết số thành chữ để giọng đọc đúng — "20,7" → "hai mươi phẩy bảy", "15–16" → "mười lăm đến mười sáu", "22/03" → "hai mươi hai tháng ba", "Q3/2026" → "quý ba năm hai không hai sáu", "P/B" → "P trên B", "NIM" → "biên lãi ròng", "TCB" → "Tê Xê Bê", "Xsigma" → "Xích ma", "ACBS" → "A C B S". Số trong `sub` phải có trong FACTS.md (qa.py kiểm).

**Đồng bộ hình với lời (`cue`):** mọi phần tử có `cue`: số giây (`2.5`) hoặc `"c<i>"` = lúc câu thứ i (đếm từ 0) bắt đầu, `"c<i>+1.5"` = trễ thêm 1,5 s. Đặt cue để thẻ/vùng giá hiện ra ĐÚNG lúc giọng nhắc tới.

**Giá trị đếm tăng dần:** `v` dạng `"+168%"`, `"20,70"`, `"~1,17x"` tự chạy số; số có dấu chấm nghìn (`"10.375"`) đứng yên.

## Các khuôn

| `type` | Dùng cho | Trường riêng |
|---|---|---|
| `intro` | mở đầu, logo Xsigma | `kicker`, `title` (mã CK), `subtitle` |
| `hook` | câu hỏi trọng tâm + linh vật | `question`, `stat:{label,value,color,cue}` |
| `kpis` | 2–8 thẻ số | `items:[{k,v,note,color,cue}]`, `top` |
| `cards` | 2–4 luận điểm có số lớn + đoạn giải thích | `items:[{k,v,color,text,cue}]`, `minh` |
| `bars` | chuỗi số theo năm/quý | `unit`, `dec`, `items:[{label,value,hl,color,cue,text}]`, `side:{cue,blocks:[{k,v,note,color}]}` |
| `lines` | 1–4 chuỗi tỷ lệ (NIM/CoF, biên LN…) | `periods`, `series:[{name,values,color,cue,below}]`, `unit`, `dec`, `lo`, `hi`, `side` |
| `compare` | trước → sau theo cột | `cols:[{k,cue,rows:[{label,from,to,bad|tone,note}],note}]` |
| `valuation` | trục giá: thị giá, BVPS, giá mục tiêu | `lo`,`hi`,`step`, `pins:[{v,label,color,dir(-1 trên/1 dưới),hi,cue}]`, `band:{from,to,label,cue}` |
| `verdict` | **cổng kết luận cơ bản** | `stamp`, `color`, `score`, `scoreNote`, `stampCue`, `items:[{text,ok:true/false/"warn",cue}]` |
| `price` | biểu đồ giá tuần + vùng | `from` (yyyy-mm-dd), `zones:[{from,to,color,label,cue}]`, `levels:[{v,color,label,below,dash,thick,cue}]`, `drawAt`, `drawDur` |
| `agent` | 1 ghế kỹ thuật | `score` ("−1"/"+1"), `verdict`, `conf`, `prob`, `bullets:[{text,cue}]`, `zones`, `levels`, `from` (mặc định 2025-06-01) |
| `table` | bảng điểm 5 trường phái | `head`, `rows`, `total:{k,v,color,note,cue}` |
| `probability` | xác suất chạm vùng giá | `items:[{k,v,color,note,cue}]`, `condition:{k,text,cue}`, `footer:{text,cue}` |
| `ladder` | kế hoạch mua / bán theo tầng | `rows:[{color,title,price,desc,cue}]` |
| `timeline` | lịch giải ngân | `start`,`end`, `events:[{date,label,desc,color,dir,cue}]`, `months:[{date,label}]` |
| `conclusion` | tóm tắt + miễn trừ | `bullets:[{text,cue}]`, `disclaimer`, `discTop`, `discCue` |
| `outro` | kết, logo | `text`, `small` |

Màu (`color`): `y r g b p m w` hoặc mã hex.

## Ảnh bìa YouTube — khoá gốc `thumbnail`
Object hoặc list (tối đa 3 phương án — YouTube "Thử nghiệm và so sánh" nhận 3 ảnh). Không nằm trong `scenes`, không có lời đọc.
```json
"thumbnail":[{"lines":[{"text":"−52,7% TỪ ĐỈNH","color":"r"},{"text":"GOM Ở ĐÂU?","color":"y"}],
  "badge":{"text":"NỀN TẢNG 7/10","color":"g"},"from":"2024-06-01",
  "zones":[{"from":42.0,"to":43.5,"color":"g","label":"VÙNG GOM 42–43,5"}]}]
```
| Trường | Ý nghĩa |
|---|---|
| `big` | chữ khổng lồ (mặc định = mã CK), `bigSize` (290), `bigColor` |
| `lines` | 1–2 dòng tiêu đề, **2–4 chữ mỗi dòng**: `{text,color,size(124)}`; `linesTop` (520) |
| `badge` | ô nhãn góc dưới trái `{text,color}` · `corner` chữ xám góc phải trên |
| `from`, `zones`, `levels` | biểu đồ giá tuần thật bên phải (như `price`), không trục số |

Lệnh: `render <workdir> thumbnail` → `thumb_<k>.png` (1920×1080), `thumb_<k>.jpg` (1280×720, tải lên YouTube) và `_thumb_check.jpg` (ảnh ở 246 px và 120 px — ĐỌC ẢNH, chữ phải còn đọc được ở 246 px).
Luật nội dung (học từ khung thumbnail của Higgsfield): ảnh mở **một câu hỏi mà video trả lời**; một tiêu điểm, không rối; **không hứa điều video không nói**; số trên ảnh phải có trong FACTS.md (qa.py kiểm cả khoá này); câu hỏi thay cho mệnh lệnh ("GOM Ở ĐÂU?" chứ không "MUA NGAY").
