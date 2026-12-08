"""Gói dữ liệu giá cho Technical Analysis Panel + video.

    cd agent && ../.venv/Scripts/python.exe -m src.stock_video.datapack <MÃ> [--outdir ../_<MÃ>_video]

Ghi vào outdir:
  data/<MÃ>_daily_raw.csv   OHLCV + flow DataPro (giá điều chỉnh, nghìn đồng)
  data/<MÃ>_daily_ind.csv   EMA20/34/50/89/200/400/610, MACD, RSI14, BB, Ichimoku (_plot dịch +26, _raw chưa dịch), ATR14
  data/<MÃ>_weekly_ind.csv  nến tuần + chỉ báo
  weekly.json               chuỗi tuần cho video (từ 01/2024)
  DATA.md                   khung mô tả dữ liệu cho các ghế TA (điền phần Bối cảnh người dùng)
Nguồn duy nhất: DataPro (vndata.price). Không fallback, không vnstock.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from datetime import date

import pandas as pd

AGENT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(AGENT))
from vndata import price  # noqa: E402


def _ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def _rsi(c, n=14):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def _ichimoku(d):
    h, l = d["high"], d["low"]
    d["tenkan"] = (h.rolling(9).max() + l.rolling(9).min()) / 2
    d["kijun"] = (h.rolling(26).max() + l.rolling(26).min()) / 2
    d["senkouA_raw"] = (d["tenkan"] + d["kijun"]) / 2
    d["senkouB_raw"] = (h.rolling(52).max() + l.rolling(52).min()) / 2
    d["senkouA_plot"] = d["senkouA_raw"].shift(26)
    d["senkouB_plot"] = d["senkouB_raw"].shift(26)


def build(ticker: str, outdir: pathlib.Path, start: str = "2018-01-01", end: str | None = None) -> dict:
    # end: chốt dữ liệu ở phiên đã đóng (vd chạy trong giờ giao dịch mà muốn bỏ nến đang chạy)
    end = end or date.today().isoformat()
    raw = price.ohlcv(ticker, start, end)
    (outdir / "data").mkdir(parents=True, exist_ok=True)
    raw.to_csv(outdir / "data" / f"{ticker}_daily_raw.csv")

    d = raw[["open", "high", "low", "close", "volume"]].copy()
    c = d["close"]
    for n in (20, 34, 50, 89, 200, 400, 610):
        d[f"ema{n}"] = _ema(c, n)
    d["macd"] = _ema(c, 12) - _ema(c, 26)
    d["macd_sig"] = _ema(d["macd"], 9)
    d["macd_hist"] = d["macd"] - d["macd_sig"]
    d["rsi14"] = _rsi(c)
    m, sd = c.rolling(20).mean(), c.rolling(20).std()
    d["bb_mid"], d["bb_up"], d["bb_lo"] = m, m + 2 * sd, m - 2 * sd
    _ichimoku(d)
    tr = pd.concat([d.high - d.low, (d.high - c.shift()).abs(), (d.low - c.shift()).abs()], axis=1).max(axis=1)
    d["atr14"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    d["vol_ma20"] = d["volume"].rolling(20).mean()
    d.round(4).to_csv(outdir / "data" / f"{ticker}_daily_ind.csv")

    w = raw[["open", "high", "low", "close", "volume"]].resample("W-FRI").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
    for n in (10, 20, 34, 50, 89, 200):
        w[f"ema{n}"] = _ema(w["close"], n)
    w["rsi14"] = _rsi(w["close"])
    w["macd"] = _ema(w["close"], 12) - _ema(w["close"], 26)
    w["macd_sig"] = _ema(w["macd"], 9)
    _ichimoku(w)
    w.round(4).to_csv(outdir / "data" / f"{ticker}_weekly_ind.csv")

    ww = w[w.index >= "2024-01-01"]
    series = [{"d": i.strftime("%Y-%m-%d"), "c": round(float(r.close), 3), "h": round(float(r.high), 3),
               "l": round(float(r.low), 3)} for i, r in ww.iterrows()]
    (outdir / "weekly.json").write_text(json.dumps(series), encoding="utf-8")

    last = raw.index[-1]
    adj = raw["adj_rate"] if "adj_rate" in raw else None
    steps = []
    if adj is not None:
        ch = adj[adj.diff().fillna(0) != 0]
        steps = [(i.strftime("%d/%m/%Y"), round(float(adj.shift(1).loc[i]), 4)) for i in ch.index]
    hi52, lo52 = d["high"][-250:], d["low"][-250:]
    facts = {
        "last_date": last.strftime("%d/%m/%Y"), "last_close": float(c.iloc[-1]),
        "ath": (float(d["high"].max()), d["high"].idxmax().strftime("%d/%m/%Y")),
        "hi52": (float(hi52.max()), hi52.idxmax().strftime("%d/%m/%Y")),
        "lo52": (float(lo52.min()), lo52.idxmin().strftime("%d/%m/%Y")),
        "adj_steps": steps,
    }
    md = f"""# {ticker} — gói dữ liệu Technical Analysis Panel ({facts['last_date']})

Nguồn: DataPro (`vndata.price.ohlcv`), giá **đã điều chỉnh**, đơn vị **nghìn đồng**. Thư mục `data/`.

| File | Nội dung |
|---|---|
| `data/{ticker}_daily_raw.csv` | OHLCV + ref_price, GTGD, thoả thuận, chủ động mua/bán, tự doanh, khối ngoại, adj_rate |
| `data/{ticker}_daily_ind.csv` | EMA20/34/50/89/200/400/610, MACD(12,26,9), RSI14, BB(20,2), Ichimoku (`_plot` dịch +26; `_raw` để chiếu mây tương lai), ATR14, vol_ma20 |
| `data/{ticker}_weekly_ind.csv` | Nến tuần (W-FRI) + EMA, RSI14, MACD, Ichimoku |

## Mốc đã đo
- Giá gần nhất {facts['last_close']:.2f} ({facts['last_date']}) — nếu lấy trong giờ giao dịch thì nến cuối là nến đang chạy.
- ATH điều chỉnh {facts['ath'][0]:.3f} ({facts['ath'][1]}); đỉnh 52T {facts['hi52'][0]:.3f} ({facts['hi52'][1]}); đáy 52T {facts['lo52'][0]:.3f} ({facts['lo52'][1]}).
- Các lần điều chỉnh giá (ngày GDKHQ, hệ số trước ngày đó): {facts['adj_steps'] or 'không có'}.
  ⚠ Khối lượng trước ngày GDKHQ có thể CHƯA điều chỉnh — tính dòng tiền theo GIÁ TRỊ.
- Đối chiếu ≥1 phiên với VNDIRECT `get_stock_price_by_date` trước khi giao cho các ghế; phiên thiếu ở cả hai nguồn thì ghi rõ, không tự điền.

## Bối cảnh người dùng (ĐIỀN TRƯỚC KHI GIAO)
<mục tiêu của anh: vùng giá canh mua / nắm giữ / chốt lời, khung thời gian>
Mỗi ghế phải trả lời: (1) xác suất chạm vùng mục tiêu trong khung thời gian, (2) vùng đó có là hỗ trợ/kháng cự có cơ sở theo phương pháp của ghế không, (3) vùng thay thế + điều kiện xác nhận, (4) điều kiện vô hiệu (giá/ngày).
"""
    (outdir / "DATA.md").write_text(md, encoding="utf-8")
    return facts


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ticker")
    ap.add_argument("--outdir")
    ap.add_argument("--end", help="ngày cuối YYYY-MM-DD (mặc định hôm nay)")
    a = ap.parse_args()
    t = a.ticker.upper()
    out = pathlib.Path(a.outdir or (AGENT.parent / f"_{t}_video")).resolve()
    out.mkdir(parents=True, exist_ok=True)
    print(json.dumps(build(t, out, end=a.end), ensure_ascii=False, indent=1))
    print("->", out)
