"""PaddleOCR-VL qua API AI Studio: PDF/ảnh (file hoặc URL) -> Markdown.

Khác `paddle_ocr.py` (OCR cục bộ, mất dấu tiếng Việt kép): bản API chạy
PaddleOCR-VL-1.6 trên máy chủ Baidu, giữ đủ dấu và dựng bảng thành HTML.

Cấu hình trong agent/.env (đã gitignore):
    PADDLEOCR_JOB_URL=https://paddleocr.aistudio-app.com/api/v2/ocr/jobs
    PADDLEOCR_TOKEN=<token AI Studio>

Hạn mức: 20.000 trang/ngày; mỗi job tối đa 100 trang (phần dư bị bỏ qua).
Đường upload sang Baidu hay rớt nên PDF được cắt khúc 20 trang rồi ghép lại.

    .venv/Scripts/python.exe agent/scripts/paddle_ocr_api.py <url|file> [...] \
        --docs _vnm_research/docs --out _vnm_research/ocr_md

URL thì tải về --docs trước (giữ bản gốc để đối chiếu ảnh bằng vision).
Ra <out>/<tên>.md, mỗi trang mở đầu bằng `<!-- trang N -->`; ảnh biểu đồ
vào <out>/<tên>_img/. File .md đã có thì bỏ qua (chạy lại được).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests

MODEL = "PaddleOCR-VL-1.6"
CHUNK = 20  # API nhận ≤100 trang, nhưng upload lớn hay bị ngắt → gửi khúc nhỏ
ENV = Path(__file__).resolve().parents[1] / ".env"


def load_env() -> tuple[str, str]:
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    url = os.environ.get("PADDLEOCR_JOB_URL", "https://paddleocr.aistudio-app.com/api/v2/ocr/jobs")
    token = os.environ.get("PADDLEOCR_TOKEN")
    if not token:
        sys.exit("Thiếu PADDLEOCR_TOKEN trong agent/.env")
    return url, token


def download(url: str, docs: Path) -> Path:
    name = unquote(Path(urlparse(url).path).name)
    dest = docs / name
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    docs.mkdir(parents=True, exist_ok=True)
    r = requests.get(url, timeout=120, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    dest.write_bytes(r.content)
    print(f"  tải {name}: {len(r.content) / 1e6:.1f} MB")
    return dest


def chunks(pdf: Path, tmp: Path) -> list[tuple[int, Path]]:
    """[(trang bắt đầu, file)] — cắt PDF > 100 trang."""
    if pdf.suffix.lower() != ".pdf":
        return [(1, pdf)]
    from pypdf import PdfReader, PdfWriter

    reader = PdfReader(str(pdf))
    n = len(reader.pages)
    if n <= CHUNK:
        return [(1, pdf)]
    out = []
    for start in range(0, n, CHUNK):
        w = PdfWriter()
        for i in range(start, min(start + CHUNK, n)):
            w.add_page(reader.pages[i])
        part = tmp / f"{pdf.stem}_p{start + 1}.pdf"
        with open(part, "wb") as f:
            w.write(f)
        out.append((start + 1, part))
    print(f"  {n} trang -> {len(out)} khúc")
    return out


OPTS = {"useDocOrientationClassify": False, "useDocUnwarping": False, "useChartRecognition": False}


def _get(url: str, **kw) -> requests.Response:
    """GET có thử lại: đường sang máy chủ Baidu hay rớt kết nối."""
    for attempt in range(8):
        try:
            r = requests.get(url, timeout=60, **kw)
            if r.status_code < 500:
                return r
        except requests.RequestException as e:
            print(f"    mạng chập chờn ({e.__class__.__name__}), thử lại {attempt + 1}/8", flush=True)
        time.sleep(15)
    sys.exit(f"Không gọi được {url[:80]}")


def submit(src: Path, job_url: str, headers: dict) -> requests.Response:
    """Upload multipart, thử lại khi bị ngắt. (Chế độ fileUrl không dùng: máy chủ
    Baidu tải từ static2.vietstock.vn bị 408.)"""
    data = {"model": MODEL, "optionalPayload": json.dumps(OPTS)}
    for attempt in range(3):
        try:
            with open(src, "rb") as f:
                return requests.post(job_url, headers=headers, data=data, files={"file": f}, timeout=600)
        except requests.ConnectionError as e:
            print(f"    upload bị ngắt ({e.__class__.__name__}), thử lại {attempt + 1}/3")
            time.sleep(10)
    sys.exit("Upload thất bại 3 lần")


def run_job(src: Path, job_url: str, token: str) -> list[dict]:
    headers = {"Authorization": f"bearer {token}"}
    r = submit(src, job_url, headers)
    if r.status_code != 200:
        sys.exit(f"Gửi job lỗi {r.status_code}: {r.text[:300]}")
    job = r.json()["data"]["jobId"]
    last = None
    while True:
        time.sleep(5)
        d = _get(f"{job_url}/{job}", headers=headers).json()["data"]
        state = d["state"]
        if state == "done":
            break
        if state == "failed":
            sys.exit(f"Job lỗi: {d.get('errorMsg')}")
        prog = d.get("extractProgress") or {}
        msg = f"{state} {prog.get('extractedPages', '?')}/{prog.get('totalPages', '?')}"
        if msg != last:
            print(f"    {msg}", flush=True)
            last = msg
    jr = _get(d["resultUrl"]["jsonUrl"])
    jr.raise_for_status()
    pages = []
    for line in jr.text.strip().splitlines():
        if line.strip():
            pages.extend(json.loads(line)["result"]["layoutParsingResults"])
    return pages


def process(src: str, docs: Path, out: Path, job_url: str, token: str) -> None:
    path = download(src, docs) if src.startswith("http") else Path(src)
    md_path = out / f"{path.stem}.md"
    if md_path.exists():
        print(f"bỏ qua {md_path.name} (đã có)")
        return
    print(f"OCR {path.name}")
    img_dir = out / f"{path.stem}_img"
    parts = []
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        for start, part in chunks(path, Path(tmp)):
            for i, res in enumerate(run_job(part, job_url, token)):
                md = res["markdown"]
                text = md["text"]
                for rel, url in (md.get("images") or {}).items():
                    dest = img_dir / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(_get(url).content)
                    text = text.replace(rel, f"{img_dir.name}/{rel}")
                parts.append(f"<!-- trang {start + i} -->\n{text}")
    out.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n\n".join(parts), encoding="utf-8")
    print(f"  -> {md_path} ({len(parts)} trang, {time.time() - t0:.0f}s)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", nargs="+", help="URL hoặc file PDF/ảnh")
    ap.add_argument("--docs", default="docs", help="nơi lưu PDF tải từ URL")
    ap.add_argument("--out", default="ocr_md", help="nơi ghi .md")
    a = ap.parse_args()
    job_url, token = load_env()
    for s in a.src:
        process(s, Path(a.docs), Path(a.out), job_url, token)


if __name__ == "__main__":
    main()
