# storyboard.json — khuôn cảnh video BẢN TIN SÁNG (explainer 2D nền giấy)

Engine `engine.html` · mẫu đầy đủ: `examples/2026-12-01/h|v/storyboard.json`.
Dùng lại từ `stock_video`: giọng (`tts.py`), cú pháp `lines/say/sub`, `cue`, markup chữ, đếm số — xem `../stock_video/SCENES.md`.
Khác: `[y]...[/y]` ở đây là **bút dạ quang** (nền vàng), không phải chữ vàng.

## Cấp gốc
```json
{"format":"h","date":"01/12/2026","bug":"BẢN TIN SÁNG · 01/12/2026","voice":"vi-VN-NamMinhNeural","rate":"+6%",
 "thumbnail":[...], "scenes":[...]}
```
`format`: `h` = 1920×1080 (YouTube, 4–6 phút) · `v` = 1080×1920 (TikTok/Shorts, 60–90 s; `rate` +8%, `gap` 0,25).
Khổ dọc tự chừa vùng UI TikTok: nội dung trong y 520–1390, phụ đề cách đáy 400 px, góc phải trên có logo.

## Khuôn
| `type` | Dùng cho | Trường riêng |
|---|---|---|
| `intro` | mở đầu | `kicker`, `title` (ngày), `subtitle`, `tape:[{k,v}]` băng giá chạy ngang |
| `hook` | câu hỏi "Vì sao…" | `question`, `stat:{label,value,color,cue}`, `seesaw:{tilt,cue,left:{items[],color,label,cue},right:{items[],big,color,label,cue}}` — bập bênh lệch theo `tilt` (độ, dương = phải nặng) |
| `chart` | VN-Index (chuỗi `vnindex.json`) | `from` ("dd/mm"), `levels:[{v,label,color,below,cue}]`, `marks:[{d,label,color,dir(-1 dưới),dx,cue}]`, `lastLabel`, `drawAt`, `drawDur` |
| `breadth` | độ rộng | `parts:[{label,value,color,cue}]` (thanh 100%), `items` (thẻ số như `kpis`) |
| `kpis` | thẻ số | `items:[{k,v,note,color,icon,cue}]`, `cols` |
| `bars` | kéo/dìm, ngành, khối ngoại | `groups:[{k,color,cue,total,lw,items:[{label,value(trị tuyệt đối),text,color}]}]` — dài thanh theo `value`, chữ hiện `text` |
| `map` | thế giới | `view:[lon0,lat0,lon1,lat1]`, `h`, `top`, `pins:[{iso:["US"],at:[lon,lat],label,v,color,dx,dy,w,cue}]`, `arcs:[{from,to,color,lift,cue}]`, `side:{k,text,icon,cue}` |
| `flow` | sơ đồ chính sách | `nodes:[{id,label,sub,icon,color,at:[x,y] (0–1), v:[x,y] cho khổ dọc,cue}]`, `edges:[{from,to,label,color,bend,lx,ly,lw,cue}]`, `nw`, `nh` |
| `news` | tin doanh nghiệp/vĩ mô | `items:[{tag,icon,color,title,v,text,cue}]`, `cols` |
| `calendar` | lịch sự kiện | `days:[{d,tag,today,cue,events:[{t,flag,k,v,color}]}]` |
| `conclusion` | điều cần theo dõi | `bullets:[{text,color,cue}]`, `disclaimer`, `discCue`, `icon` |
| `outro` | kết | `text`, `cta`, `small` |

Nhạc nền: `python -m src.brief_video.music <workdir>` (sau tts) → `mix_track.m4a`; storyboard `"music_gain"` (0,22), `"music": false` để tắt; file `music.mp3` đặt cạnh workdir thì dùng thay nhạc tự sinh.

Biểu tượng (`icon`): bank gold oil car house shield chart down globe calendar factory coin people plane rate fed.
Màu: `y r g b p m k` hoặc hex. Bản đồ: Natural Earth 110m (`agent/data/atlas/world_110m.json`), mã ISO-2.

## Ảnh bìa — khoá `thumbnail` (list)
`{lines:[{text,color,size}], badge:{text,color}, icon, chart:{from}}` — mỗi dòng không xuống hàng (`nowrap`): chỉnh `size`
cho vừa (ngang ~112, dọc ~104 với 14 ký tự). Câu hỏi video trả lời; số phải có trong FACTS.md.
