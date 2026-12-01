# Third Eyes — bàn giao để tiếp tục sau khi đổi tài khoản

Ngày rà soát: 15/09/2026, Asia/Bangkok. Workspace: `C:\Users\VVVZV\MatthewTrading`.

## Cảnh báo bảo toàn công việc

Các file Third Eyes từng là **untracked** trong giai đoạn đầu, nhưng HEAD `5b7c1f7` hiện đã theo dõi toàn bộ package, preset, test, script, tài liệu và client TypeScript liệt kê bên dưới. Workspace vẫn có nhiều file nghiên cứu và state local chưa được theo dõi. Không chạy `git clean`, `git reset --hard`, xóa workspace hoặc clone đè. `third-eyes.json`, `.third-eyes/` và `.third-eyes-shadow/` bị gitignore vì chứa cấu hình/trạng thái local; phải giữ nguyên khi làm việc với Git.

Đổi tài khoản Codex không tự xóa workspace. Đổi tài khoản vnstock có thể thay `~/.vnstock/auth_state.json`; phải kiểm tra tier và xác thực lại trước khi query nguồn sponsored. Không sao chép API key hoặc token vào Git/tài liệu.

## Vị trí hiện tại trong plan

| Giai đoạn | Trạng thái | Bằng chứng / phần còn thiếu |
|---|---|---|
| P0 — chốt nền | Hoàn tất cho phạm vi cấu hình hiện tại | Có kiến trúc, 18 source, 23 rule, inventory, live verification và khoảng thiếu được ghi rõ |
| P1 — quan sát ổn định | Đạt code/live-source/short-UAT, chưa nghiệm thu production | 12/12 source watchlist và 4/4 source bổ sung đã verify thật. UAT 75 giây + restart 15 giây đạt; shadow soak 30 ngày đang chạy. Còn quan sát dài hạn và diễn tập mất mạng tiến trình thật |
| P2 — Quant Lab | Hoàn tất hạ tầng, đang tích lũy shadow, chưa có rule được chứng nhận | Có dataset builder/manifest/feature registry, walk-forward/embargo/bootstrap, certificate store, lifecycle và Bonferroni. `research_csv` vẫn trống, report thật = 0; rule vẫn candidate cho tới khi đủ vintage shadow |
| P3 — đội Swarm | Đạt Gate 4 UAT chức năng cho cả bốn domain và batch shadow; chưa mở rộng vận hành | Ollama thật đã chạy macro/market/sector/company và batch immutable evidence. Scout/Commander deterministic; lỗi AI được cô lập theo signal, domain khỏe vẫn có finding/gap rõ. Baseline một signal ~89–94 giây, batch ba signal 217,724 giây; chưa đạt realtime |
| P4 — Fincept | Đã có checkout và lớp tích hợp native, chưa nghiệm thu build/E2E desktop | Fincept `main@cc342e3` đã có service REST/SSE, màn hình native, navigation, secret DPAPI và test parser; thiếu toolchain Qt/MSVC, API production/token và mã NEXUS/Bridge/checkpoint từ workspace web ngoài repo |
| P5 — shadow/golive | Đã bắt đầu shadow, production vẫn khóa | Collector shadow 30 ngày chạy state riêng, không API/AI/token; chưa đủ 20 phiên và chưa go-live |

Mức sẵn sàng: backend quan sát thử nghiệm có thể khởi chạy local; chưa đủ điều kiện gọi là monitor production trên Fincept.

## Trạng thái kỹ thuật đã xác minh

- Project venv: `vnstock 4.0.7`, `vnstock_data 3.2.8`, `vnai 2.5.9`.
- Auth state đã tái xác nhận: tài khoản `silver`; `show_api()` và `show_doc("Market.equity")` chạy thành công trong project venv. Không query source trong bước discovery.
- Đã thử `vnstock_data 3.2.9`, nhưng BCTC VCB lỗi ở route mặc định và KBS; đã rollback 3.2.8. Không tự nâng lại trước khi regression test BCTC thành công.
- Ollama đang chạy và có `qwen2.5:3b-16k`, đúng model trong config.
- Monitor production vẫn `offline`; `.third-eyes/access-token` chưa tồn tại. Collector shadow riêng được restart lúc 12:40 ngày 15/09/2026 để nạp contract bar cuối phiên sáng, PID `12220`, PID file `.third-eyes-shadow/process-id`; state giữ nguyên, không mở cổng HTTP và không bật AI.
- Portfolio Excel vẫn `not_configured`; watchlist thật đã chốt là `FPT`, `HPG`, `MWG`. Hai source mẫu VCB đã disabled vì VCB không thuộc phạm vi thật.
- Store hiện có 1 signal Radar, 1 event, 30 feature registration, 41 rule candidate và 0 research certificate. Không coi signal này là tín hiệu đầu tư đã kiểm định.
- Inventory sau live verification bổ sung: 27 available, 3 disabled (hai mẫu VCB và placeholder `company_earnings`), 0 stale/pending. CPI mới nhất là tháng 08/2026 từ API chính thức của Cục Thống kê. Fed/DXY/company-disclosures đều available; Fed mới có 10 kỳ nên chưa đủ history cho rule window 24.
- Live verification một lần, không bật monitor/AI: 6 nguồn giá/volume đều 276 hàng và `session_fresh=true`; ba nguồn lợi nhuận đều trả 850 hàng thô, kỳ mới nhất 30/06/2026; news trả lần lượt FPT 18, HPG 12, MWG 35 hàng. Báo cáo private nằm ở `.third-eyes/watchlist-market-verification.json` và `.third-eyes/watchlist-fundamental-news-verification.json`.
- Supplemental live verification: CPI 16 kỳ, Fed 10 kỳ, DXY 147 phiên, disclosure tổng hợp 65 hàng; báo cáo private `.third-eyes/supplemental-sources-verification.json`.
- UAT state riêng `.third-eyes-uat`: lượt 75 giây có heartbeat, 6 queue samples, max queue age 0,33 giây và 173 observation định lượng; lượt restart 15 giây giữ nguyên observation/job store, heartbeat tăng thêm và lease được giải phóng sạch.
- Test Python liên quan: 96 passed, 2 warning thư viện phụ thuộc, gồm toàn bộ Third Eyes và truth-source router.
- Tái kiểm tra 15/09/2026: `show_api()`/`show_doc("Market.equity")` thành công; `pip check` sạch; 84 test Python liên quan và 2 test client Node đều đạt. `npm ci --ignore-scripts` đã cài dependency local, production build đạt và toàn bộ frontend đạt 202/202 test khi Node 26 được cấp `--localstorage-file` tạm.

## File cần bảo toàn

- `agent/src/third_eyes/`
  - P2 thêm `datasets.py`; không tách file này khỏi package khi bảo toàn.
- `agent/src/swarm/presets/third_eyes_watch.yaml`
- `agent/src/swarm/presets/third_eyes_research.yaml`
- `agent/tests/test_third_eyes.py`
- `agent/tests/test_third_eyes_inventory.py`
- `agent/scripts/verify_third_eyes_sources.py`
- `agent/scripts/update_third_eyes_vnstock.py`
- `agent/scripts/restore_third_eyes_vnstock.py`
- `frontend/src/lib/thirdEyes.ts`
- `frontend/src/lib/thirdEyes.test.mjs`
- Nested checkout `FinceptTerminal/` và toàn bộ thay đổi native chưa commit bên trong, đặc biệt:
  `fincept-qt/src/services/third_eyes/`, `fincept-qt/src/screens/third_eyes/`,
  `fincept-qt/tests/tst_third_eyes_event_stream.cpp` và `docs/THIRD_EYES_INTEGRATION_CHECKPOINT.md`.
- `scripts/start-third-eyes.ps1`
- `docs/third-eyes*.md`
- Tracked wiring liên quan: `agent/api_server.py`, `agent/src/swarm/subprocess_worker.py`, `agent/src/tools/swarm_tool.py`, các test/preset packaging liên quan và `pyproject.toml`.
- Local/private: `third-eyes.json`, `.third-eyes/`. Không commit credential, token, portfolio hoặc snapshot riêng tư.

## Đường đi ngắn nhất đến go-live Fincept

### Gate 1 — bảo toàn và tái xác thực

1. Kiểm tra lại `git status`; tạo commit riêng chỉ chứa mã/tài liệu/test Third Eyes sau khi review phần wiring tracked. Không gom dữ liệu nghiên cứu riêng vào commit.
2. Đăng nhập tài khoản vnstock mới, đọc tier từ auth state và chạy `show_api()`/`show_doc()` trong project venv. Yêu cầu tối thiểu hiện tại là quyền dùng `vnstock_data`; news cần tier phù hợp.
3. Giữ project venv ở 3.2.8 cho đến khi 3.2.9 hoặc bản sau vượt qua test live BCTC VCB. Chạy `pip check` và 25 test sau mọi thay đổi package.

### Gate 2 — biến prototype thành monitor của danh mục thật

1. Chọn một trong hai nguồn danh mục: cấu hình `excel_directory` cùng token lookup nội bộ, hoặc đặt `watchlist` rõ ràng. Xóa/disable hai source `sample_vcb_*` nếu VCB không nằm trong phạm vi thật.
2. Điền lịch nghỉ giao dịch; bổ sung freshness theo phiên để phát hiện thiếu bar EOD mới nhất dù chưa vượt `max_age_seconds`.
3. Thêm retry/backoff/jitter, giới hạn lỗi liên tiếp, queue-age metric và log rotation. Chạy restart/gián đoạn mạng thật để xác minh job store, lease và SSE cursor.
4. Xử lý CPI stale bằng nguồn được xác minh hoặc giữ disabled/stale; không nới tuổi dữ liệu để che khoảng thiếu. Quyết định có bật các placeholder USD/policy rate/disclosure hay hiển thị rõ điểm mù.

Trạng thái 15/09/2026: watchlist thật là FPT/HPG/MWG; VCB mẫu đã disabled. 12/12 source động và 4/4 source bổ sung đã vượt live data gate. CPI chuyển sang API `nso.gov.vn`; DXY/Fed dùng `Macro.global`; disclosure tổng hợp chỉ ghi coverage để không nhân đôi signal từng mã. UAT ngắn và restart tiến trình thật đã đạt. Collector shadow 30 ngày đang chạy bằng `scripts/start-third-eyes-shadow.ps1`, state `.third-eyes-shadow`, AI/API tắt; rule vẫn candidate. Freshness bar một phút dùng contract cuối feed hiện tại là 14:46 Asia/Bangkok. `third-eyes.json` có lịch nghỉ 2026 theo thông báo HNX, gồm 02/01 điều chỉnh; Saturday làm bù vẫn không phải phiên. Chưa chạy monitor production; diễn tập mất mạng tiến trình thật và đủ 20 phiên shadow còn chờ.

Tái kiểm tra giờ nghỉ trưa 15/09/2026 phát hiện sáu source price/volume FPT/HPG/MWG bị false stale: feed có bar cuối phiên sáng 11:26 nhưng code đòi 11:30, không có lỗi query. Contract mới tách `session_morning_final_bar_close=11:26` khỏi cuối ngày 14:46. Soak cô lập 15 giây với FPT đạt 257 bar, `session_fresh=true`, expected/actual cùng 11:26 và max queue age 0,051 giây. Collector shadow được restart với cùng state; trước restart có 4.290 observation, 66 signal, 143 event và các số đếm không giảm ngay sau restart.

### Gate 3 — kiểm định signal

1. Xây research CSV point-in-time cho các rule ưu tiên: VNINDEX breadth/liquidity, interbank ON, sector strength và indicator doanh nghiệp danh mục.
2. Chạy backtest 1/5/20 phiên, lưu certificate; bổ sung registry `candidate → shadow → validated → retired` và kiểm soát multiple testing.
3. Giữ mọi rule chưa đạt ở Radar. Chỉ Priority khi certificate hợp lệ và có xác nhận độc lập theo contract hiện tại.

Trạng thái 15/09/2026: hạ tầng của mục 1–3 đã triển khai. Dataset builder giữ cadence phiên và chỉ đánh dấu ngày vintage mới là `event_eligible`; synthetic không được chứng nhận. Registry bắt buộc chuyển có lý do và không cho nhảy `candidate → validated`. Shadow collector ép `point_in_time=true` trong state cô lập và ghi `received_at`; dataset join theo `max(published_at, received_at)`, nên dữ liệu backfill cũ không được giả lập thành vintage lịch sử. Chưa tạo certificate và không nâng rule trước khi đủ dữ liệu.

### Gate 4 — nghiệm thu Swarm thật

1. Tạo một signal kiểm thử có evidence hợp lệ rồi chạy `third_eyes_watch` qua Ollama thật.
2. Xác minh output tiếng Việt, evidence ID, mâu thuẫn, giới hạn và thời gian toàn DAG; lỗi AI không được chặn signal định lượng.
3. Bổ sung routing chỉ gọi agent đúng domain để giảm độ trễ trước khi mở rộng universe.

Trạng thái 15/09/2026: Gate 4 đã đạt về chức năng cho cả bốn domain trong state cô lập.
Executor nạp nội dung snapshot content-addressed vào evidence pack và route theo domain.
Scout kiểm tra evidence và Commander hợp nhất lossless bằng code deterministic; chỉ chuyên gia
đúng domain gọi LLM. So với baseline company 315,733 giây và macro 297,065 giây, bản tối ưu
đạt company 89,530 giây, macro 91,088 giây, market 90,744 giây và sector 93,347 giây.
Mọi report trả tiếng Việt, citation nằm trong allowlist, giữ nguyên giới hạn và không đưa
khuyến nghị giao dịch. Test lỗi model xác nhận signal định lượng không bị xóa/expire. Report
riêng nằm dưới `.third-eyes-p3-uat/*-fast-20260915/uat-report.json`. Đây là baseline UAT,
không phải SLA production. Collector shadow vẫn chạy state riêng; production và Fincept tiếp
tục khóa.

UAT P3 batch từ shadow ngày 15/09/2026: SQLite shadow được mở `mode=ro`; signal và
immutable snapshot được import theo hash gốc sang state cô lập. Batch ba signal khác nhóm
(MWG profit, HPG news, FPT news) ban đầu chạm timeout 600 giây khi ép một JSON gồm ba finding;
signal UAT vẫn được giữ và shadow không bị ghi. Executor sau đó chia một request bounded cho
mỗi signal, giữ allowlist citation riêng, rồi hợp nhất các finding bằng code deterministic.
Snapshot dài được chiếu 12 dòng cuối kèm hash gốc, `total_rows` và `omitted_rows`; full snapshot
trong shadow không thay đổi. Lượt chạy lại hoàn tất cả ba trong 518,657 giây, không lỗi AI và
signal UAT được giữ. Report riêng là
`.third-eyes-p3-uat/shadow-batch-projected-20260915/uat-report.json`. Source disclosure chỉ có
tiêu đề, không có nội dung/URL; code hiện bắt buộc ghi giới hạn này và giữ nguyên limitation
gốc ở mỗi finding. Lượt đối chứng qua Ollama dùng đúng ba signal ID MWG/HPG/FPT của lượt
trước hoàn tất trong 217,724 giây (so với 518,657 giây), cả ba `ai_status=completed` và signal
UAT được giữ. Finding HPG/FPT giữ limitation gốc và ghi “Chỉ có tiêu đề công bố; chưa xác minh
nội dung đầy đủ hoặc nguồn gốc”; MWG giữ nguyên cảnh báo vintage và quan sát trễ. Quality gate
độc lập kiểm citation allowlist, limitation gốc, title-only và không có khuyến nghị giao dịch bị
cấm: 3/3 signal đạt. Report là `.third-eyes-p3-uat/shadow-batch-guarded-20260915/uat-report.json`.
Gate này chỉ chứng nhận contract giải thích UAT, không xác thực toàn bộ sự thật trong headline,
không chứng nhận rule/SLA realtime; không promote rule hoặc bật production.

Cập nhật cô lập lỗi P3: kết quả AI nay có `signal_outcomes` riêng cho mỗi signal. Một request
citation sai/timeout không xóa finding hợp lệ của signal khác; nếu cả một domain lỗi, Commander
vẫn hợp nhất domain khỏe và ghi gap thay vì bịa phân tích. Service chỉ gán `ai_status=failed`
cho signal lỗi, giữ signal định lượng bất biến. Test mô phỏng cả cùng-domain lẫn khác-domain đã
đạt. Smoke Ollama thật với FPT disclosure từ shadow trên executor mới đạt 94,199 giây,
`quality_gate.passed=true`; report riêng
`.third-eyes-p3-uat/shadow-single-partial-20260915/uat-report.json`. Chưa diễn tập lỗi Ollama
thật trên máy này; khả năng cô lập lỗi được nghiệm thu bằng test mô phỏng, không phải SLA.

### Gate 5 — tích hợp Fincept

1. Đưa checkout/version Fincept Terminal vào workspace hoặc cung cấp đường dẫn repo. Xác định framework desktop, backend ownership và cách lưu secret.
2. Tích hợp `ThirdEyesClient`: health, inventory/coverage, signals, detail/evidence, ack và SSE reconnect bằng cursor bền vững.
3. Đồng bộ schema còn thiếu trong TypeScript như `feature_value`, `threshold_unit` và inventory. Hiện bốn domain, stale/gap, Radar/Priority và portfolio exposure.
4. Dùng Bearer header; không đặt token trong URL/localStorage hoặc bật CORS wildcard. Test mất mạng, restart backend, replay trùng và token sai.

Trạng thái 15/09/2026: checkout `FinceptTerminal/` đã được clone từ fork `ngductien104-ai/FinceptTerminal`, nhánh `main`, đúng commit `cc342e3367a586e24c6f5a7c85a41599bdd77be0`; upstream chuẩn là `Fincept-Corporation/FinceptTerminal`. Repo gốc không có mã NEXUS/Third Eyes. Lớp tích hợp native mới đã thêm service REST/SSE, Bearer header, replay cursor, reconnect lũy tiến, màn hình bốn domain/Radar/Priority/coverage/gaps/portfolio/detail/evidence/ack, navigation và test parser thuần Qt Core. Endpoint lưu trong settings; token lưu qua `SecureStorage` và DPAPI trên Windows, không vào URL hay screen state. `git diff --check` đạt. Máy hiện thiếu CMake, Ninja, Qt 6.8.3 và MSVC nên chưa compile/test Qt; monitor production vẫn offline và chưa có token nên chưa chạy E2E desktop. Mã NEXUS, Bridge và checkpoint ở workspace web ngoài checkout vẫn cần được bàn giao để đối chiếu/tích hợp thay vì suy đoán.

### Gate 6 — vận hành Windows và shadow

1. Tạo token runtime và chạy monitor bằng `scripts/start-third-eyes.ps1`; xác minh heartbeat, source schedules, Ollama và dashboard local.
2. Sau smoke test thủ công, đóng gói thành Windows Task Scheduler/service tự khởi động, auto-restart, working directory cố định và tài khoản có quyền đọc DataPro/danh mục.
3. Chạy shadow ít nhất 20 phiên. Ghi coverage, freshness, downtime, detection latency, AI latency/failure, duplicate/missed signal, Radar/Priority và phản hồi người dùng.
4. Chỉ công bố go-live khi Fincept E2E đạt, không mất sự kiện qua restart, nguồn danh mục thật hoạt động, các điểm mù hiển thị và có runbook rollback.

## Lệnh kiểm tra lại cho tài khoản mới

Từ repo root:

```powershell
& .\.venv\Scripts\python.exe -c "from importlib.metadata import version; print({p:version(p) for p in ['vnstock','vnstock_data','vnai']})"
Push-Location agent
& ..\.venv\Scripts\python.exe -m src.third_eyes --config ..\third-eyes.json inventory
& ..\.venv\Scripts\python.exe -m pytest tests/test_third_eyes.py tests/test_third_eyes_inventory.py -q --basetemp=..\.third-eyes-handoff-tests -p no:cacheprovider
Pop-Location
node --experimental-strip-types --test frontend/src/lib/thirdEyes.test.mjs
```

Không chạy source verification toàn bộ hoặc bật monitor trước khi tài khoản vnstock mới xác thực thành công. Khi cần kiểm tra một nguồn, dùng `scan --source ID` hoặc `verify_third_eyes_sources.py --source ID` để giới hạn tác động.

## Prompt tiếp tục gợi ý

> Đọc `THIRD_EYES_HANDOFF.md` và `docs/third-eyes-architecture.md`. Bảo toàn mọi file Third Eyes untracked, không chạy git clean/reset. Kiểm tra tier vnstock của tài khoản mới và project venv, sau đó tiếp tục Gate 1 rồi Gate 2. Mục tiêu là go-live Third Eyes trên checkout Fincept thật; không bật monitor production trước khi hoàn thành các gate được ghi trong handoff.

## Checkpoint tiếp tục Gate 2 ngày 15/09/2026

- Auth state vẫn là Silver; project venv giữ `vnstock_data 3.2.8`, `pip check` sạch. `show_api()` và `show_doc("Market.equity")` đã tái xác thực thành công; không nâng 3.2.9 khi BCTC regression chưa đạt.
- `scripts/check-third-eyes-shadow.py` đọc SQLite shadow bằng `mode=ro`, không gọi vendor/AI hoặc đọc token. Lúc 15:15 Asia/Bangkok: PID ghi nhận `12220` còn là Python đang chạy; heartbeat mới, 16/16 coverage `available`, 4.682 observation, 96 signal, 201 event, 0 research report. Queue-age gần nhất tối đa 1,134 giây; high-water lịch sử 19.343,513 giây lưu qua restart không phải backlog hiện tại.
- Tiến độ shadow được đếm theo bar giá **và** khối lượng đã đóng, nhận cùng ngày trên cả FPT/HPG/MWG; dữ liệu backfill nhận ngày khác không được tính. Tại 15:27 Asia/Bangkok, chỉ 15/09/2026 đạt một phiên hoàn chỉnh: **1/20 phiên, còn 19**. Đây là kiểm tra receipt vận hành, chưa phải chứng nhận rule hay audit độ đúng vendor.
- `agent/scripts/uat_third_eyes_network_outage.py` đã chạy bốn worker Third Eyes thật trên endpoint HTTP loopback và state mới riêng. Healthy → lỗi lần 1 `unavailable` → lỗi lần 2 `backoff` → recovery `available`; 8/8 check đạt, gồm observation/signal synthetic và ack giữ qua restart, lease chiếm lại được, job store tồn tại, event cursor replay đơn điệu. Report private ở `.third-eyes-network-uat-20260915-082222-108327/uat-report.json`. State UAT thất bại do tiêu chí kiểm lease sai trước đó và state chạy thành công đều được giữ nguyên, không xóa.
- 49 test Python liên quan và 2 test client Node đạt. Diễn tập này **chỉ là lỗi nguồn loopback**, không phải cắt mạng máy hoặc lỗi nhà cung cấp thật; mục diễn tập mất mạng tiến trình với nguồn thật, 20 phiên shadow, Fincept Qt build/E2E, token production và mã NEXUS/Bridge từ workspace ngoài repo vẫn pending. Monitor production chưa được bật.

## Checkpoint tiếp tục native Fincept

- Màn hình Third Eyes trong checkout Qt đã chuyển style vào theme chung, hiển thị số nguồn coverage
  và indicator; service REST/SSE bỏ phản hồi muộn sau khi thay kết nối, giữ cursor tăng và giới hạn frame chưa
  hoàn tất 1 MiB. Suite parser `--selftest-third-eyes` đã được đăng ký để PR CI phát hiện từ binary.
- `git diff --check`, whitespace file mới và `bash -n` script CI đạt. C++/Qt Test vẫn chưa chạy do
  máy Windows thiếu CMake, Ninja, Qt 6.8.3 và MSVC 19.40+.
- Ratchet kiến trúc báo 5.205 lời gọi `setStyleSheet()` so với baseline 5.200. Scan read-only trên
  đúng HEAD checkout cũng ra 5.205, nên đây là drift có sẵn; mã Third Eyes thêm 0 và baseline không
  được nâng. Fincept cần cleanup riêng để workflow này đạt.
- Check shadow chỉ đọc: 16/16 coverage available, 4.682 observation, 96 signal, 202 event, 1/20 phiên
  hoàn chỉnh. Heartbeat còn mới ở lúc kiểm tra, nhưng xác minh PID không khả dụng trong môi trường này.
  API/token production và NEXUS/Bridge/checkpoint ngoài repo vẫn chưa có; không bật monitor production.

## Checkpoint tìm nguồn NEXUS/Portfolio Lens

Yêu cầu đối chiếu production source `index.html` và `app/modules/intelligent-workspace.js`, roadmap,
Portfolio Lens checkpoint và recovery runbook. Scan workspace `MatthewTrading` kể cả file ignored
không tìm thấy module hoặc ba tài liệu này; `frontend/index.html` local là shell Vibe-Trading/Vite,
không phải implementation NEXUS. Connector Sites không có project được trả về. Đã hỏi đường dẫn gốc
workspace web; chưa chuyển concept/demo HTML vào UI native.

Audit dependency Fincept cho thấy `PortfolioHoldingsRepository` đọc bảng global không có tenant,
`PortfolioRepository` chỉ có trường owner và query không lọc user/tenant. Asset hiện tại, transaction
và NAV snapshot chưa chứng minh holdings revision/provenance. SyncOutbox hiện ghi sau mutation và bị
gating theo cloud settings, chưa đảm bảo atomic transaction/outbox cho NEXUS. CrashRecovery hiện phục
hồi layout workspace, không thay thế recovery dữ liệu. Chi tiết ở checkpoint trong checkout Fincept.
Giữ `alertsEnabled=false`, auth/tenant isolation, evidence provenance và fixture synthetic; chưa chạy
E2E desktop vì thiếu source/runbook và Qt/MSVC, không đưa secrets/danh mục khách hàng vào Git.

Phiên kế tiếp cần nhận **đường dẫn tuyệt đối** của workspace web và bổ sung nó làm reference root chỉ
đọc. Nguồn production là `index.html` cùng `app/modules/intelligent-workspace.js`; đọc roadmap,
Portfolio Lens checkpoint và recovery runbook trước khi sửa UI native. Sau đó truy contract qua
`server/vn_bridge.py`, `server/nexus_store.py`, `server/nexus_portfolio.py`,
`server/nexus_collector.py`, `server/nexus_recovery.py`. Các repository holdings/outbox/recovery
native chỉ là dependency hiện có, không thay thế contract NEXUS.
