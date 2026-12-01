"""Nhạc nền cho video bản tin + trộn dưới giọng đọc (tự hạ nhạc khi có lời: sidechain ducking).

    cd agent && ../.venv/Scripts/python.exe -m src.brief_video.music <workdir> [--preview 30]

Nguồn nhạc, theo thứ tự ưu tiên:
  1. <workdir>/music.(mp3|wav|m4a), rồi <workdir>/../music.*, rồi brand/music.* — nhạc anh tự chọn
     (phải có quyền dùng: YouTube Audio Library, nhạc mua bản quyền...). File ngắn được lặp lại.
  2. Không có file: TỰ SINH nhạc lo-fi nhẹ bằng numpy (không bản quyền, không tải gì), mỗi ngày một
     hoà âm khác nhau theo storyboard["date"] để video không lặp nhạc.
Ghi <workdir>/music.wav (nhạc thô) và <workdir>/mix_track.m4a (giọng + nhạc, loudnorm −16 LUFS).
render.py dùng mix_track.m4a khi có, không thì voice_track.m4a.
Tuỳ chỉnh trong storyboard.json: "music_gain" (mặc định 0,22: nhạc thấp hơn giọng ~11 LU, khi có lời bị nén thêm ~6 dB), "music": false để tắt.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import sys
import wave

import numpy as np
from scipy.signal import butter, sosfilt

HERE = pathlib.Path(__file__).resolve().parent
SR = 44100
BPM = 88
# vòng hoà âm (số MIDI), bass = nốt đầu − 12
PROGS = [
    [[53, 57, 60, 64], [55, 59, 62, 64], [52, 55, 59, 62], [57, 60, 64, 67]],  # Fmaj7 G6 Em7 Am7
    [[50, 53, 57, 60], [55, 59, 62, 65], [48, 52, 55, 59], [57, 60, 64, 67]],  # Dm7 G7 Cmaj7 Am7
    [[57, 60, 64, 67], [53, 57, 60, 64], [48, 52, 55, 59], [55, 59, 62, 66]],  # Am7 Fmaj7 Cmaj7 G(add)
]


def hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def lp(x, f):
    return sosfilt(butter(2, f, "low", fs=SR, output="sos"), x)


def hp(x, f):
    return sosfilt(butter(2, f, "high", fs=SR, output="sos"), x)


def _saw(f, n, phase=0.0):
    t = np.arange(n) / SR
    return 2 * ((f * t + phase) % 1.0) - 1


def _env(n, a, r):
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    e[:na] = np.linspace(0, 1, na)
    e[n - nr:] *= np.linspace(1, 0, nr)
    return e


def loop(prog, drums: bool, seed: int) -> np.ndarray:
    """Một vòng 8 ô nhịp (mỗi hợp âm 2 ô), stereo."""
    rng = np.random.default_rng(seed)
    beat = 60 / BPM
    bar = 4 * beat
    n = int(8 * bar * SR)
    L = np.zeros(n)
    R = np.zeros(n)
    for ci, ch in enumerate(prog):
        s0, cn = int(ci * 2 * bar * SR), int(2 * bar * SR)
        # pad: răng cưa lệch tần nhẹ, lọc thấp
        pad_l = sum(_saw(hz(m) * 0.997, cn, rng.random()) for m in ch)
        pad_r = sum(_saw(hz(m) * 1.003, cn, rng.random()) for m in ch)
        e = _env(cn, 0.6, 0.6)
        L[s0:s0 + cn] += lp(pad_l, 900) * e * 0.05
        R[s0:s0 + cn] += lp(pad_r, 900) * e * 0.05
        # bass: phách 1 và 3
        for b in (0, 2, 4, 6):
            bs, bn = s0 + int(b * beat * SR), int(beat * 1.6 * SR)
            t = np.arange(bn) / SR
            x = np.tanh(1.5 * np.sin(2 * np.pi * hz(ch[0] - 12) * t)) * np.exp(-t * 3.2) * 0.22
            L[bs:bs + bn] += x[: n - bs]
            R[bs:bs + bn] += x[: n - bs]
        # arpeggio móc dây: móc đơn, tam giác, tắt nhanh
        pat = [0, 2, 1, 3, 2, 1, 3, 2] * 2
        for k, idx in enumerate(pat):
            if rng.random() < 0.18:
                continue
            ps, pn = s0 + int(k * beat / 2 * SR), int(0.5 * SR)
            t = np.arange(pn) / SR
            f = hz(ch[idx] + 12)
            x = (2 * np.abs(2 * ((f * t) % 1) - 1) - 1) * np.exp(-t * 7) * 0.06
            pan = 0.35 + 0.3 * (k % 2)
            end = min(n, ps + pn)
            L[ps:end] += x[: end - ps] * (1 - pan)
            R[ps:end] += x[: end - ps] * pan
    if drums:
        for b in range(32):
            st = int(b * beat * SR)
            if b % 2 == 0:  # kick mềm
                kn = int(0.35 * SR)
                t = np.arange(kn) / SR
                f = 50 + 70 * np.exp(-t * 30)
                x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * 0.35
            else:  # snare/clap mỏng
                kn = int(0.2 * SR)
                t = np.arange(kn) / SR
                x = hp(rng.standard_normal(kn), 1500) * np.exp(-t * 22) * 0.07
            end = min(n, st + kn)
            L[st:end] += x[: end - st]
            R[st:end] += x[: end - st]
        for h in range(64):  # hi-hat nốt móc
            st, kn = int(h * beat / 2 * SR), int(0.05 * SR)
            x = hp(rng.standard_normal(kn), 7000) * np.exp(-np.arange(kn) / SR * 80) * (0.035 if h % 2 else 0.02)
            end = min(n, st + kn)
            L[st:end] += x[: end - st]
            R[st:end] += x[: end - st]
    # "vinyl" nhẹ cho chất lo-fi
    noise = lp(rng.standard_normal(n), 3000) * 0.004
    return np.stack([L + noise, R + noise], 1)


def synth(duration: float, key: str) -> np.ndarray:
    seed = int(hashlib.sha1(key.encode()).hexdigest()[:8], 16)
    prog = PROGS[seed % len(PROGS)]
    a, b = loop(prog, True, seed), loop(prog, False, seed + 1)
    order = [b] + [a, a, b] * 200  # mở bằng vòng không trống, giữa bài thả trống định kỳ
    need = int(duration * SR) + SR
    out, total = [], 0
    for blk in order:
        out.append(blk)
        total += len(blk)
        if total >= need:
            break
    y = np.concatenate(out)[:need]
    fi, fo = int(2.0 * SR), int(3.0 * SR)
    y[:fi] *= np.linspace(0, 1, fi)[:, None]
    y[-fo:] *= np.linspace(1, 0, fo)[:, None]
    return y / (np.abs(y).max() + 1e-9) * 0.89


def _write_wav(path: pathlib.Path, y: np.ndarray):
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def _user_track(workdir: pathlib.Path) -> pathlib.Path | None:
    for d in (workdir, workdir.parent, HERE / "brand"):
        for ext in ("mp3", "wav", "m4a"):
            p = d / f"music.{ext}"
            if p.exists() and p != workdir / "music.wav":
                return p
    return None


def run(workdir: pathlib.Path, preview: float | None = None):
    sb = json.loads((workdir / "storyboard.json").read_text(encoding="utf-8"))
    if sb.get("music") is False:
        (workdir / "mix_track.m4a").unlink(missing_ok=True)
        return print("music: tắt theo storyboard")
    voice = workdir / "voice_track.m4a"
    dur = json.loads((workdir / "timing.json").read_text(encoding="utf-8"))["duration"] if voice.exists() else (preview or 30)
    user = _user_track(workdir)
    if user:
        src = ["-stream_loop", "-1", "-i", str(user)]
        print("music: dùng file", user)
    else:
        wav = workdir / "music.wav"
        _write_wav(wav, synth(dur, sb.get("date", "") + sb.get("format", "")))
        src = ["-i", str(wav)]
        print("music: tự sinh ->", wav)
    gain = sb.get("music_gain", 0.22)
    out = workdir / ("mix_track.m4a" if not preview else "_music_preview.m4a")
    t = ["-t", str(preview)] if preview else ["-t", f"{dur:.3f}"]
    if voice.exists():
        flt = (f"[1:a]aresample=48000,volume={gain}[m];[0:a]aresample=48000,asplit=2[v1][v2];"
               "[m][v1]sidechaincompress=threshold=0.02:ratio=8:attack=30:release=600:makeup=1[md];"
               "[v2][md]amix=inputs=2:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[o]")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(voice), *src, "-filter_complex", flt,
               "-map", "[o]", *t, "-ar", "48000", "-c:a", "aac", "-b:a", "192k", str(out)]
    else:  # chưa có giọng: chỉ nghe thử nhạc
        cmd = ["ffmpeg", "-y", "-loglevel", "error", *src, "-af", f"volume={gain * 2}", *t,
               "-c:a", "aac", "-b:a", "192k", str(out)]
    subprocess.run(cmd, check=True)
    print("->", out)


if __name__ == "__main__":
    wd = pathlib.Path(sys.argv[1]).resolve()
    pv = float(sys.argv[sys.argv.index("--preview") + 1]) if "--preview" in sys.argv else None
    run(wd, pv)
