"""Giọng đọc + thời lượng cảnh từ storyboard.json.

    cd agent && ../.venv/Scripts/python.exe -m src.stock_video.tts <workdir>

Đọc  <workdir>/storyboard.json (voice, rate, pitch, gap, scenes[].lines[].say/sub, scenes[].min)
Ghi  <workdir>/voice/<i>_<j>.mp3, timing.json, voice_track.m4a
Giọng ngoài: đặt <workdir>/voice_custom/<cảnh>_<câu>.mp3|wav|m4a (vd 04_02.mp3, mã theo LOI_DOC_*.txt)
→ dùng thay Edge cho đúng câu đó.
Clip đã có (>2 KB) được giữ lại: sửa một câu thì xoá đúng file mp3 của câu đó rồi chạy lại.
Dịch vụ: Edge TTS (online, Microsoft) — chỉ gửi lời dẫn, không gửi dữ liệu cá nhân. Lỗi
"No audio was received" là chập chờn phía dịch vụ: script tự thử lại 12 lần.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import pathlib
import subprocess
import sys

import edge_tts

LEAD, GAP, TAIL, SUB_HOLD = 0.6, 0.35, 0.7, 0.15
PAUSE = 4.0  # giây nghỉ sau mỗi câu Edge đọc xong (gọi liên tục ~100 câu bị chặn IP, 08/12/2026)


def _dur(f: pathlib.Path) -> float:
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)]).decode())


def _clip_name(i, j, say, voice, rate, pitch="+0Hz"):
    key = f"{voice}|{rate}|{say}" if pitch == "+0Hz" else f"{voice}|{rate}|{pitch}|{say}"
    h = hashlib.sha1(key.encode()).hexdigest()[:8]
    return f"{i:02d}_{j:02d}_{h}.mp3"


async def _synth(sb, vdir):
    voice, rate = sb.get("voice", "vi-VN-NamMinhNeural"), sb.get("rate", "+6%")
    pitch = sb.get("pitch", "+0Hz")
    files = []
    for i, sc in enumerate(sb["scenes"]):
        row = []
        for j, ln in enumerate(sc.get("lines", [])):
            ext = [vdir.parent / "voice_custom" / f"{i:02d}_{j:02d}.{e}" for e in ("mp3", "wav", "m4a")]
            ext = next((p for p in ext if p.exists() and p.stat().st_size > 2000), None)
            if ext:  # giọng từ phần mềm ngoài (anh tự tạo): ưu tiên, không gọi Edge
                row.append(ext)
                continue
            f = vdir / _clip_name(i, j, ln["say"], voice, rate, pitch)
            for k in range(30):
                if f.exists() and f.stat().st_size > 2000:
                    break
                try:
                    await asyncio.wait_for(edge_tts.Communicate(ln["say"], voice, rate=rate, pitch=pitch).save(str(f)), 60)  # treo không báo lỗi -> cắt sau 60 s
                    await asyncio.sleep(PAUSE)  # nghỉ giữa các câu: Edge giới hạn tần suất theo IP (close 1006)
                except Exception as e:  # dịch vụ chập chờn
                    print("retry", f.name, e)
                    try:
                        f.unlink(missing_ok=True)
                    except PermissionError:
                        pass
                    await asyncio.sleep(min(3 + 2 * k, 15))  # lỗi rơi ngẫu nhiên từng lần gọi: thử lại nhanh, trần 15 s
            if not (f.exists() and f.stat().st_size > 2000):
                raise SystemExit(f"TTS thất bại: cảnh {i} câu {j}: {ln['say'][:60]}")
            row.append(f)
        files.append(row)
    return files


def run(workdir: pathlib.Path):
    sb = json.loads((workdir / "storyboard.json").read_text(encoding="utf-8"))
    vdir = workdir / "voice"
    vdir.mkdir(exist_ok=True)
    files = asyncio.run(_synth(sb, vdir))
    keep = {f.name for row in files for f in row}
    for f in vdir.glob("*.mp3"):  # dọn clip của câu đã sửa
        if f.name not in keep:
            f.unlink()

    gap = sb.get("gap", GAP)
    t, scenes, subs, place = 0.0, [], [], []
    for i, sc in enumerate(sb["scenes"]):
        cur = t + LEAD
        for ln, f in zip(sc.get("lines", []), files[i]):
            d = _dur(f)
            subs.append([round(cur, 3), ln["sub"], round(cur + d + SUB_HOLD, 3)])
            place.append((f, cur))
            cur += d + gap
        sd = max(sc.get("min", 6), cur - t + TAIL)
        scenes.append([f"s{i}", round(t, 3), round(sd, 3)])
        t += sd
    tm = {"scenes": scenes, "subs": subs, "duration": round(t, 3)}
    (workdir / "timing.json").write_text(json.dumps(tm, ensure_ascii=False), encoding="utf-8")

    # trộn track: chia lô 40 clip/lần để tránh giới hạn số input của ffmpeg
    parts, chunk = [], 40
    for p in range(0, len(place), chunk):
        sl = place[p:p + chunk]
        out = workdir / f"_vpart{p // chunk}.wav"
        args, flt = [], []
        for k, (f, st) in enumerate(sl):
            args += ["-i", str(f)]
            ms = int(st * 1000)
            flt.append(f"[{k}:a]aresample=48000,adelay={ms}|{ms}[a{k}]")
        flt.append("".join(f"[a{k}]" for k in range(len(sl))) + f"amix=inputs={len(sl)}:normalize=0,apad=whole_dur={t}[o]")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args, "-filter_complex", ";".join(flt),
                        "-map", "[o]", "-ac", "2", str(out)], check=True)
        parts.append(out)
    args = sum((["-i", str(p)] for p in parts), [])
    mix = "".join(f"[{k}:a]" for k in range(len(parts))) + f"amix=inputs={len(parts)}:normalize=0,"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args, "-filter_complex",
                    mix + "loudnorm=I=-16:TP=-1.5:LRA=11[o]", "-map", "[o]", "-ar", "48000",
                    "-c:a", "aac", "-b:a", "192k", str(workdir / "voice_track.m4a")], check=True)
    for p in parts:
        p.unlink()
    print(f"duration {t:.1f}s · {len(subs)} câu · {len(scenes)} cảnh")
    for (sid, a, d), sc in zip(scenes, sb["scenes"]):
        print(f"  {sid:>4} {a:7.1f}s +{d:5.1f}s  {sc['type']:<12} {sc.get('chip', '')}")


if __name__ == "__main__":
    run(pathlib.Path(sys.argv[1]).resolve())
