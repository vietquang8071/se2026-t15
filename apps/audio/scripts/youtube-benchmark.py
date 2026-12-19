#!/usr/bin/env python3
"""Reproducible YouTube audio benchmark and quality evaluation harness for apps/audio.

Reads AUDIO_API_KEY and AUDIO_PORT (or AUDIO_BASE_URL) from environment or repo-root .env.
Never logs secrets or dumps full transcripts into committed reports.
All media, raw subtitles, logs, and 6-format exports stay under artifacts/private/.
"""

from __future__ import annotations

import argparse
import html
import json
import mimetypes
import os
import re
import statistics
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from pypdf import PdfReader
from rapidfuzz.distance import Levenshtein

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MANIFEST = REPO_ROOT / "docs/benchmarks/audio-youtube-2026-12/manifest.json"
DEFAULT_RUNS_DIR = REPO_ROOT / "docs/benchmarks/audio-youtube-2026-12/runs"
DEFAULT_WORK_DIR = REPO_ROOT / "artifacts/private/youtube-benchmark-20261219"
NODE_BIN = "/home/sonnh/.local/opt/gemini-cli/node/bin/node"
MAX_FILE_BYTES = 95_000_000
MAX_DURATION_SEC = 3590.0
EXPORT_FORMATS = ("json", "txt", "srt", "md", "xlsx", "pdf")

SRT_CUE_RE = re.compile(
    r"^\d{2}:\d{2}:\d{2},\d{3}\s+-->\s+\d{2}:\d{2}:\d{2},\d{3}$"
)
VTT_TIME_RE = re.compile(
    r"^(?:\d{2}:)?\d{2}:\d{2}\.\d{3}\s+-->\s+(?:\d{2}:)?\d{2}:\d{2}\.\d{3}"
)
TAG_RE = re.compile(r"<[^>]+>")
FLOAT_NOISE_RE = re.compile(r'"(?:start|end|duration_sec)"\s*:\s*-?\d+\.(\d{4,})')
NON_ALNUM_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)


def load_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        values[k] = v
    return values


def get_config() -> tuple[str, str]:
    dotenv = load_dotenv(REPO_ROOT / ".env")
    port = os.environ.get("AUDIO_PORT") or dotenv.get("AUDIO_PORT") or "3002"
    base = (
        os.environ.get("AUDIO_BASE_URL")
        or dotenv.get("AUDIO_BASE_URL")
        or f"http://127.0.0.1:{port}"
    ).rstrip("/")
    api_key = os.environ.get("AUDIO_API_KEY") or dotenv.get("AUDIO_API_KEY") or ""
    if not api_key:
        raise RuntimeError("Missing AUDIO_API_KEY in environment or repo-root .env")
    return base, api_key


def read_rss_mib(pid: int | None) -> float | None:
    if pid is None:
        return None
    status_path = Path(f"/proc/{pid}/status")
    if status_path.exists():
        for line in status_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("VmRSS:"):
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    return round(int(parts[1]) / 1024.0, 2)
    try:
        out = subprocess.check_output(
            ["ps", "-o", "rss=", "-p", str(pid)],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if out.isdigit():
            return round(int(out) / 1024.0, 2)
    except Exception:
        return None
    return None


def find_audio_server_pid() -> int | None:
    try:
        out = subprocess.check_output(
            ["pgrep", "-f", "dist/main.js"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        pids = [int(x) for x in out.splitlines() if x.strip().isdigit()]
        if not pids:
            return None
        return pids[0]
    except Exception:
        return None


def normalize_text(text: str) -> str:
    nfc = unicodedata.normalize("NFC", text).lower()
    cleaned = "".join(c if c.isalnum() or c.isspace() else " " for c in nfc)
    return " ".join(cleaned.split())


def parse_vtt(path: Path) -> dict[str, Any]:
    """Parse WebVTT subtitle while stripping YouTube inline tags and rolling duplicates."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n{2,}", raw)
    is_youtube_auto = "<c>" in raw or "align:start position:" in raw

    emitted_lines: list[str] = []
    cue_count = 0

    for block in blocks:
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        first = lines[0]
        if first.startswith(("WEBVTT", "Kind:", "Language:", "NOTE", "STYLE")):
            continue
        time_idx = -1
        for i, ln in enumerate(lines[:2]):
            if VTT_TIME_RE.match(ln):
                time_idx = i
                break
        if time_idx == -1:
            continue
        cue_count += 1
        text_lines = lines[time_idx + 1 :]
        for tline in text_lines:
            cleaned = TAG_RE.sub("", tline)
            cleaned = html.unescape(cleaned)
            cleaned = unicodedata.normalize("NFC", cleaned)
            cleaned = " ".join(cleaned.split())
            if not cleaned:
                continue
            # Filter pure bracketed sound cues like [âm nhạc] / [music] / [vỗ tay]
            if re.fullmatch(r"\[[^\]]{1,30}\]", cleaned):
                continue
            if emitted_lines:
                prev = emitted_lines[-1]
                if cleaned == prev:
                    continue
                if cleaned.startswith(prev):
                    emitted_lines[-1] = cleaned
                    continue
                if prev.endswith(cleaned):
                    continue
                # Also collapse rolling window overlap where suffix of prev == prefix of cleaned
                prev_words = prev.split()
                cur_words = cleaned.split()
                max_ov = min(len(prev_words), len(cur_words), 12)
                overlap = 0
                for k in range(max_ov, 1, -1):
                    if prev_words[-k:] == cur_words[:k]:
                        overlap = k
                        break
                if overlap > 0:
                    remainder = " ".join(cur_words[overlap:])
                    if remainder:
                        emitted_lines.append(remainder)
                    continue
            emitted_lines.append(cleaned)

    full_text = " ".join(emitted_lines)
    tokens = normalize_text(full_text).split()
    return {
        "text": full_text,
        "cue_count": cue_count,
        "is_rolling_auto": is_youtube_auto,
        "word_count": len(tokens),
        "path": str(path),
    }


def choose_subtitle_file(media_dir: Path, preferred_type: str | None = None) -> tuple[Path | None, str | None]:
    """Select best Vietnamese VTT subtitle file in media_dir."""
    candidates = sorted(media_dir.glob("*.vtt"))
    if not candidates:
        return None, None
    # Prefer manual vi / vi-VN if distinguished by naming; fallback to vi-orig then vi
    def rank(p: Path) -> tuple[int, str]:
        name = p.name.lower()
        if ".manual.vi" in name:
            return (0, name)
        if ".auto.vi-orig" in name:
            return (2, name)
        if ".auto.vi" in name:
            return (3, name)
        if name.endswith(".vi-vn.vtt"):
            return (1, name)
        if name.endswith(".vi-orig.vtt"):
            return (2, name)
        if name.endswith(".vi.vtt"):
            return (1 if preferred_type == "manual" else 3, name)
        return (4, name)

    best = min(candidates, key=rank)
    bname = best.name.lower()
    if ".manual." in bname:
        subtype = "manual"
    elif ".auto." in bname or ".vi-orig." in bname:
        subtype = "auto"
    else:
        raw_head = best.read_text(encoding="utf-8", errors="ignore")[:8000]
        subtype = "auto" if ("<c>" in raw_head or "align:start position:" in raw_head) else (preferred_type or "unknown")
    return best, subtype


def compute_asr_metrics(ref_text: str, hyp_text: str) -> dict[str, Any]:
    ref_norm = normalize_text(ref_text)
    hyp_norm = normalize_text(hyp_text)
    ref_tokens = ref_norm.split()
    hyp_tokens = hyp_norm.split()
    ref_chars = ref_norm.replace(" ", "")
    hyp_chars = hyp_norm.replace(" ", "")

    if not ref_tokens:
        return {"error": "empty_reference"}

    word_dist = Levenshtein.distance(ref_tokens, hyp_tokens)
    char_dist = Levenshtein.distance(ref_chars, hyp_chars)
    wer = word_dist / len(ref_tokens)
    cer = char_dist / max(1, len(ref_chars))
    length_ratio = len(hyp_tokens) / len(ref_tokens)

    # Extract up to 5 short mismatch excerpts (<= 15 words each, never full transcript)
    excerpts: list[dict[str, str]] = []
    opcodes = Levenshtein.opcodes(ref_tokens, hyp_tokens)
    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            continue
        ref_len = i2 - i1
        hyp_len = j2 - j1
        if ref_len + hyp_len < 2:
            continue
        r_start = max(0, i1 - 2)
        r_end = min(len(ref_tokens), i2 + 2)
        h_start = max(0, j1 - 2)
        h_end = min(len(hyp_tokens), j2 + 2)
        ref_snip = " ".join(ref_tokens[r_start:r_end][:15])
        hyp_snip = " ".join(hyp_tokens[h_start:h_end][:15])
        if ref_snip == hyp_snip:
            continue
        excerpts.append({"type": tag, "ref": ref_snip, "hyp": hyp_snip})
        if len(excerpts) >= 5:
            break

    return {
        "ref_words": len(ref_tokens),
        "hyp_words": len(hyp_tokens),
        "word_distance": word_dist,
        "char_distance": char_dist,
        "wer": round(wer, 5),
        "wer_pct": round(wer * 100.0, 2),
        "cer": round(cer, 5),
        "cer_pct": round(cer * 100.0, 2),
        "length_ratio": round(length_ratio, 4),
        "mismatch_excerpts": excerpts,
    }


def detect_repetitions(text: str) -> list[dict[str, Any]]:
    """Detect consecutive repeated 3-6 word n-grams >= 4 times (hallucination check)."""
    tokens = normalize_text(text).split()
    findings: list[dict[str, Any]] = []
    seen_phrases: set[str] = set()
    for n in (3, 4, 5, 6):
        i = 0
        while i + n * 4 <= len(tokens):
            ngram = tuple(tokens[i : i + n])
            count = 1
            while i + (count + 1) * n <= len(tokens) and tuple(tokens[i + count * n : i + (count + 1) * n]) == ngram:
                count += 1
            if count >= 4:
                phrase = " ".join(ngram)
                if phrase not in seen_phrases:
                    seen_phrases.add(phrase)
                    findings.append({"ngram_size": n, "repeats": count, "phrase": phrase})
                i += count * n
            else:
                i += 1
    return findings[:10]


def ffprobe_info(path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=format_name,duration,size,bit_rate:stream=codec_type,codec_name,sample_rate,channels",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    data = json.loads(out)
    fmt = data.get("format", {})
    audio_streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    stream = audio_streams[0] if audio_streams else {}
    return {
        "file_path": str(path),
        "file_name": path.name,
        "bytes": path.stat().st_size,
        "format_name": fmt.get("format_name"),
        "duration_sec": round(float(fmt.get("duration", 0.0)), 3),
        "bit_rate": int(fmt["bit_rate"]) if str(fmt.get("bit_rate", "")).isdigit() else None,
        "audio_stream_count": len(audio_streams),
        "codec_name": stream.get("codec_name"),
        "sample_rate": int(stream["sample_rate"]) if str(stream.get("sample_rate", "")).isdigit() else None,
        "channels": int(stream["channels"]) if str(stream.get("channels", "")).isdigit() else None,
    }


def load_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def find_case(manifest: dict[str, Any], case_id: str) -> dict[str, Any]:
    for item in manifest["cases"]:
        if item["id"] == case_id:
            return item
    raise SystemExit(f"Case not found in manifest: {case_id}")


def _convert_to_target(raw_file: Path, existing_target: Path, target_format: str) -> None:
    if target_format == "m4a" and raw_file.suffix.lower() == ".m4a":
        raw_file.rename(existing_target)
    elif target_format == "webm" and raw_file.suffix.lower() == ".webm":
        raw_file.rename(existing_target)
    elif target_format == "mp3" and raw_file.suffix.lower() == ".mp3" and raw_file.stat().st_size < 92_000_000:
        raw_file.rename(existing_target)
    elif target_format == "wav" and raw_file.suffix.lower() == ".wav" and raw_file.stat().st_size < 92_000_000:
        raw_file.rename(existing_target)
    elif target_format == "mp3":
        bitrate = "64k" if raw_file.stat().st_size > 80_000_000 else "96k"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(raw_file),
                "-vn",
                "-ac",
                "1" if bitrate == "64k" else "2",
                "-ar",
                "44100",
                "-b:a",
                bitrate,
                str(existing_target),
            ],
            check=True,
        )
        raw_file.unlink(missing_ok=True)
    elif target_format == "m4a":
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(raw_file),
                "-vn",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                "-movflags",
                "+faststart",
                str(existing_target),
            ],
            check=True,
        )
        raw_file.unlink(missing_ok=True)
    elif target_format == "webm":
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(raw_file),
                "-vn",
                "-c:a",
                "libopus",
                "-b:a",
                "64k",
                str(existing_target),
            ],
            check=True,
        )
        raw_file.unlink(missing_ok=True)
    elif target_format == "wav":
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(raw_file),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(existing_target),
            ],
            check=True,
        )
        raw_file.unlink(missing_ok=True)
    elif target_format == "mp4":
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=64x64:r=1",
                "-i",
                str(raw_file),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "libx264",
                "-tune",
                "stillimage",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(existing_target),
            ],
            check=True,
        )
        raw_file.unlink(missing_ok=True)
    else:
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-y",
                "-i",
                str(raw_file),
                "-vn",
                str(existing_target),
            ],
            check=True,
        )
        raw_file.unlink(missing_ok=True)


def _detect_ref_file(media_dir: Path, preferred_type: str | None = None) -> tuple[Path | None, str | None]:
    gold = media_dir / "gold.txt"
    if gold.exists() and gold.stat().st_size > 0:
        return gold, "gold_human"
    return choose_subtitle_file(media_dir, preferred_type)


def _download_http_stream(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; audio-benchmark/1.0)"})
    with urllib.request.urlopen(req, timeout=180) as resp, dest.open("wb") as out:
        while True:
            chunk = resp.read(256 * 1024)
            if not chunk:
                break
            out.write(chunk)


def download_case(case: dict[str, Any], work_dir: Path) -> dict[str, Any]:
    case_id = case["id"]
    source_type = case.get("source_type", "youtube")
    target_format = case.get("target_format", "m4a").lower()
    group = case["group"]
    media_dir = work_dir / "media" / case_id
    media_dir.mkdir(parents=True, exist_ok=True)

    existing_target = media_dir / f"source.{target_format}"
    if existing_target.exists() and existing_target.stat().st_size > 1024:
        info = ffprobe_info(existing_target)
        sub_path, sub_type = _detect_ref_file(media_dir, case.get("subtitle_type"))
        print(f"[SKIP] {case_id} already exists: {existing_target.name} ({info['duration_sec']}s, {info['bytes']}B, ref={sub_type})")
        return {"probe": info, "subtitle_path": str(sub_path) if sub_path else None, "subtitle_type": sub_type}

    if source_type == "local_gold":
        import shutil
        src_audio = Path(case["local_audio_path"])
        if not src_audio.is_absolute():
            src_audio = REPO_ROOT / src_audio
        if not src_audio.exists():
            raise RuntimeError(f"Missing local_audio_path for {case_id}: {src_audio}")
        raw_file = media_dir / f"raw{src_audio.suffix.lower()}"
        shutil.copy2(src_audio, raw_file)
        if case.get("local_reference_json"):
            ref_path = Path(case["local_reference_json"])
            if not ref_path.is_absolute():
                ref_path = REPO_ROOT / ref_path
            ref_data = json.loads(ref_path.read_text(encoding="utf-8"))
            trim_end = case.get("trim_end_sec")
            if trim_end is not None:
                segs = [s for s in ref_data.get("segments", []) if float(s["end"]) <= float(trim_end) + 0.05]
                if segs:
                    # Trim audio strictly to the last complete clip boundary for fair WER/CER
                    case = {**case, "trim_end_sec": round(float(segs[-1]["end"]) + 0.05, 3)}
            else:
                segs = ref_data.get("segments", [])
            gold_text = " ".join(str(s.get("text", "")).strip() for s in segs if str(s.get("text", "")).strip())
            (media_dir / "gold.txt").write_text(gold_text + "\n", encoding="utf-8")
        _convert_to_target(raw_file, existing_target, target_format)
    elif source_type == "http_audio":
        audio_url = case["audio_url"]
        ext = ".mp3"
        lower_url = audio_url.lower().split("?")[0]
        for cand_ext in (".mp3", ".m4a", ".wav", ".webm", ".mp4", ".ogg"):
            if lower_url.endswith(cand_ext):
                ext = cand_ext
                break
        raw_file = media_dir / f"raw{ext}"
        print(f"[DL] {case_id} ({source_type}) -> {target_format} ...")
        _download_http_stream(audio_url, raw_file)
        _convert_to_target(raw_file, existing_target, target_format)
    else:
        url = case["url"]
        yt_base = [
            "yt-dlp",
            "--js-runtimes",
            f"node:{NODE_BIN}",
            "--no-playlist",
            "--no-warnings",
        ]
        sub_out_manual = str(media_dir / "sub.manual.%(ext)s")
        subprocess.run(
            yt_base
            + [
                "--skip-download",
                "--write-subs",
                "--sub-langs",
                "vi,vi-VN",
                "--sub-format",
                "vtt",
                "-o",
                sub_out_manual,
                url,
            ],
            check=False,
        )
        sub_out_auto = str(media_dir / "sub.auto.%(ext)s")
        if not list(media_dir.glob("sub.manual*.vtt")):
            subprocess.run(
                yt_base
                + [
                    "--skip-download",
                    "--write-auto-subs",
                    "--sub-langs",
                    "vi-orig,vi",
                    "--sub-format",
                    "vtt",
                    "-o",
                    sub_out_auto,
                    url,
                ],
                check=False,
            )
        if target_format == "m4a":
            fmt_selector = "bestaudio[ext=m4a][abr<=140]/bestaudio[ext=m4a]/bestaudio"
        elif target_format == "webm":
            fmt_selector = "bestaudio[ext=webm]/bestaudio"
        else:
            fmt_selector = "bestaudio[ext=m4a]/bestaudio"
        raw_template = str(media_dir / "raw.%(ext)s")
        subprocess.run(yt_base + ["-f", fmt_selector, "-o", raw_template, url], check=True)
        raw_files = [p for p in media_dir.glob("raw.*") if p.is_file()]
        if not raw_files:
            raise RuntimeError(f"yt-dlp produced no audio file for {case_id}")
        _convert_to_target(raw_files[0], existing_target, target_format)

    # Optional trim only if manifest explicitly sets trim_start_sec/trim_end_sec
    if case.get("trim_start_sec") is not None or case.get("trim_end_sec") is not None:
        trimmed = media_dir / f"trimmed.{target_format}"
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
        if case.get("trim_start_sec") is not None:
            cmd += ["-ss", str(case["trim_start_sec"])]
        cmd += ["-i", str(existing_target)]
        if case.get("trim_end_sec") is not None:
            cmd += ["-to", str(case["trim_end_sec"])]
        cmd += ["-c", "copy", str(trimmed)]
        subprocess.run(cmd, check=True)
        trimmed.replace(existing_target)

    # Safety re-encode if an MP3/M4A file exceeds MAX_FILE_BYTES
    info = ffprobe_info(existing_target)
    if info["bytes"] >= MAX_FILE_BYTES and target_format in ("mp3", "m4a"):
        shrunk = media_dir / f"shrunk.{target_format}"
        codec_args = ["-ac", "1", "-ar", "44100", "-b:a", "64k"] if target_format == "mp3" else ["-ac", "1", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart"]
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(existing_target), "-vn", *codec_args, str(shrunk)], check=True)
        shrunk.replace(existing_target)
        info = ffprobe_info(existing_target)

    if info["bytes"] >= MAX_FILE_BYTES:
        raise RuntimeError(
            f"{case_id} exceeds safety byte limit ({info['bytes']} >= {MAX_FILE_BYTES})"
        )
    if info["duration_sec"] > MAX_DURATION_SEC:
        raise RuntimeError(
            f"{case_id} exceeds duration limit ({info['duration_sec']} > {MAX_DURATION_SEC})"
        )
    if group == "short" and info["duration_sec"] >= 300.0:
        raise RuntimeError(f"Short case {case_id} must be < 300s, got {info['duration_sec']}s")
    if group == "long" and info["duration_sec"] < 900.0:
        raise RuntimeError(f"Long case {case_id} must be >= 900s, got {info['duration_sec']}s")

    sub_path, sub_type = _detect_ref_file(media_dir, case.get("subtitle_type"))
    (media_dir / "probe.json").write_text(
        json.dumps({"probe": info, "subtitle_path": str(sub_path) if sub_path else None, "subtitle_type": sub_type}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[OK] Ready {case_id}: {existing_target.name} | {info['duration_sec']}s | {info['bytes']}B | codec={info['codec_name']} | ref={sub_type}")
    return {"probe": info, "subtitle_path": str(sub_path) if sub_path else None, "subtitle_type": sub_type}


def http_json(url: str, headers: dict[str, str], method: str = "GET", timeout: int = 120) -> tuple[int, Any, float]:
    req = urllib.request.Request(url, method=method, headers=headers)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            elapsed = time.monotonic() - t0
            return resp.status, json.loads(raw.decode("utf-8")), elapsed
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        elapsed = time.monotonic() - t0
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            body = {"raw_status": exc.code, "message": raw.decode("utf-8", errors="replace")[:300]}
        return exc.code, body, elapsed


def http_bytes(url: str, headers: dict[str, str], timeout: int = 120) -> tuple[int, bytes, float]:
    req = urllib.request.Request(url, method="GET", headers=headers)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
            return resp.status, data, time.monotonic() - t0
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), time.monotonic() - t0


def upload_multipart(url: str, api_key: str, file_path: Path, retention_days: int = 30) -> tuple[int, dict[str, Any], float, str]:
    boundary = f"----ytbench{int(time.time() * 1000)}"
    ext_mime = {
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".m4a": "audio/mp4",
        ".mp4": "video/mp4",
    }
    # Deliberately keep Python/OS default MIME for .webm ("video/webm") to verify alias support.
    mime = mimetypes.guess_type(file_path.name)[0] or ext_mime.get(file_path.suffix.lower()) or "application/octet-stream"
    file_bytes = file_path.read_bytes()
    parts = [
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="retention_days"\r\n\r\n'
        f"{retention_days}\r\n".encode("utf-8"),
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n".encode("utf-8"),
        file_bytes,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    body = b"".join(parts)
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "X-API-Key": api_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
        },
    )
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw.decode("utf-8")), time.monotonic() - t0, mime
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            payload = {"raw_status": exc.code, "message": raw.decode("utf-8", errors="replace")[:300]}
        return exc.code, payload, time.monotonic() - t0, mime


def validate_transcript_and_exports(out_dir: Path, duration_sec: float) -> tuple[dict[str, Any], dict[str, Any], str]:
    json_path = out_dir / "transcript.json"
    raw_json = json_path.read_text(encoding="utf-8")
    transcript = json.loads(raw_json)
    segments = transcript.get("segments", [])
    seg_count = len(segments)
    t_dur = float(transcript.get("duration_sec", duration_sec))
    full_text = transcript.get("text", "")

    out_of_bounds = 0
    inverted = 0
    unsorted = 0
    empty_text = 0
    trim_whitespace = 0
    non_nfc = 0
    seg_durations: list[float] = []
    speaker_secs: dict[str, float] = {}
    speaker_segs: dict[str, int] = {}
    max_gap = 0.0
    prev_start: float | None = None
    prev_end: float | None = None

    for seg in segments:
        st = float(seg.get("start", -1))
        en = float(seg.get("end", -1))
        txt = str(seg.get("text", ""))
        sp = str(seg.get("speaker", "unknown"))
        if st < -0.001 or en > t_dur + 0.001:
            out_of_bounds += 1
        if en <= st:
            inverted += 1
        if prev_start is not None and st < prev_start - 0.001:
            unsorted += 1
        if prev_end is not None and st > prev_end:
            max_gap = max(max_gap, st - prev_end)
        prev_start = st
        prev_end = max(prev_end, en) if prev_end is not None else en

        dur = max(0.0, en - st)
        seg_durations.append(dur)
        speaker_secs[sp] = speaker_secs.get(sp, 0.0) + dur
        speaker_segs[sp] = speaker_segs.get(sp, 0) + 1

        if not txt.strip():
            empty_text += 1
        if txt != txt.strip():
            trim_whitespace += 1
        if txt != unicodedata.normalize("NFC", txt):
            non_nfc += 1

    float_noise_hits = len(FLOAT_NOISE_RE.findall(raw_json))
    total_speech_sec = sum(seg_durations)
    sorted_durs = sorted(seg_durations)
    p95 = sorted_durs[int(0.95 * (len(sorted_durs) - 1))] if sorted_durs else 0.0
    unknown_segs = speaker_segs.get("unknown", 0)
    unknown_secs = speaker_secs.get("unknown", 0.0)

    speaker_shares = {
        sp: {
            "segments": speaker_segs[sp],
            "seconds": round(sec, 2),
            "pct_of_duration": round((sec / t_dur) * 100.0, 2) if t_dur > 0 else 0.0,
        }
        for sp, sec in sorted(speaker_secs.items(), key=lambda kv: -kv[1])
    }

    punct_count = sum(1 for ch in full_text if ch in ".?!,;:")
    hyp_words = len(normalize_text(full_text).split())

    integrity = {
        "schema_version": transcript.get("schema_version"),
        "models": transcript.get("models"),
        "duration_sec": round(t_dur, 3),
        "word_count": hyp_words,
        "speech_rate_wpm": round(hyp_words / (t_dur / 60.0), 1) if t_dur > 0 else 0.0,
        "segment_count": seg_count,
        "speaker_count_detected": len([s for s in speaker_segs if s != "unknown"]),
        "speaker_labels_all": sorted(speaker_segs.keys()),
        "unknown_segments": unknown_segs,
        "unknown_duration_sec": round(unknown_secs, 3),
        "unknown_duration_pct": round((unknown_secs / t_dur) * 100.0, 2) if t_dur > 0 else 0.0,
        "speaker_shares": speaker_shares,
        "speech_coverage_pct": round((total_speech_sec / t_dur) * 100.0, 2) if t_dur > 0 else 0.0,
        "max_gap_sec": round(max_gap, 3),
        "seg_min_sec": round(min(seg_durations), 3) if seg_durations else 0.0,
        "seg_avg_sec": round(statistics.mean(seg_durations), 3) if seg_durations else 0.0,
        "seg_median_sec": round(statistics.median(seg_durations), 3) if seg_durations else 0.0,
        "seg_p95_sec": round(p95, 3),
        "seg_max_sec": round(max(seg_durations), 3) if seg_durations else 0.0,
        "seg_over_20s": sum(1 for d in seg_durations if d > 20.0),
        "seg_over_25s": sum(1 for d in seg_durations if d > 25.0),
        "out_of_bounds_timestamps": out_of_bounds,
        "inverted_segments": inverted,
        "unsorted_segments": unsorted,
        "empty_text_segments": empty_text,
        "whitespace_trim_issues": trim_whitespace,
        "non_nfc_segments": non_nfc,
        "float_noise_hits": float_noise_hits,
        "punctuation_per_100_words": round((punct_count / max(1, hyp_words)) * 100.0, 2),
        "repetition_anomalies": detect_repetitions(full_text),
    }

    # Verify all 6 export formats
    exports: dict[str, Any] = {}
    for fmt in EXPORT_FORMATS:
        p = out_dir / f"transcript.{fmt}"
        if not p.exists():
            exports[fmt] = {"ok": False, "error": "missing"}
            continue
        size = p.stat().st_size
        if fmt == "json":
            exports[fmt] = {
                "ok": integrity["schema_version"] == 2 and size > 0,
                "bytes": size,
            }
        elif fmt == "txt":
            txt = p.read_text(encoding="utf-8")
            exports[fmt] = {"ok": len(txt.strip()) > 0 or seg_count == 0, "bytes": size, "chars": len(txt)}
        elif fmt == "srt":
            srt = p.read_text(encoding="utf-8")
            cue_lines = [ln.strip() for ln in srt.splitlines() if SRT_CUE_RE.match(ln.strip())]
            exports[fmt] = {
                "ok": len(cue_lines) == seg_count,
                "bytes": size,
                "cues": len(cue_lines),
                "expected_cues": seg_count,
            }
        elif fmt == "md":
            md = p.read_text(encoding="utf-8")
            exports[fmt] = {
                "ok": len(md.strip()) > 0 and ("#" in md or "speaker" in md.lower() or seg_count == 0),
                "bytes": size,
                "chars": len(md),
            }
        elif fmt == "xlsx":
            try:
                wb = load_workbook(p, read_only=True, data_only=True)
                sheets = wb.sheetnames
                has_sheets = "Transcript" in sheets and "Metadata" in sheets
                rows = wb["Transcript"].max_row if "Transcript" in sheets else 0
                wb.close()
                exports[fmt] = {
                    "ok": has_sheets and rows == seg_count + 1,
                    "bytes": size,
                    "sheets": sheets,
                    "transcript_rows": rows,
                    "expected_rows": seg_count + 1,
                }
            except Exception as exc:
                exports[fmt] = {"ok": False, "bytes": size, "error": str(exc)[:200]}
        elif fmt == "pdf":
            try:
                head = p.read_bytes()[:5]
                reader = PdfReader(str(p))
                pages = len(reader.pages)
                extracted = "".join((pg.extract_text() or "") for pg in reader.pages[:2])
                exports[fmt] = {
                    "ok": head == b"%PDF-" and pages >= 1 and (len(extracted.strip()) > 0 or seg_count == 0),
                    "bytes": size,
                    "pages": pages,
                    "sample_chars": len(extracted.strip()),
                }
            except Exception as exc:
                exports[fmt] = {"ok": False, "bytes": size, "error": str(exc)[:200]}

    return integrity, exports, full_text


def render_run_markdown(result: dict[str, Any]) -> str:
    case = result["case"]
    t = result.get("timing", {})
    status = result["status"]
    lines = [
        f"# Kết quả benchmark `{case['id']}` — `{result['provider']}`",
        "",
        f"- **Thời điểm chạy (UTC):** `{result['timestamp_utc']}`",
        f"- **Nguồn:** [{case['title']}]({case.get('url', '#')}) (`{case.get('source_type', 'youtube')}`, ID `{case.get('video_id', case['id'])}`)",
        f"- **Kênh/Show:** {case.get('channel', '—')} | **Nhóm:** `{case['group']}` | **Thể loại:** {case.get('category', '—')}",
        f"- **Định dạng upload:** `{result['media']['file_name']}` ({result['media']['bytes']:,} bytes, `{result['media']['duration_sec']}s`, codec `{result['media'].get('codec_name')}`)"
        + (f" | MIME gửi: `{result.get('uploaded_mime')}` → chuẩn hóa: `{result.get('normalized_mime_type', '—')}`" if result.get('uploaded_mime') else ""),
        f"- **Trạng thái:** **`{status}`**",
    ]
    if result.get("error"):
        lines.append(f"- **Lỗi ghi nhận:** `{result['error']}`")
    lines.extend([
        "",
        "## Thời gian xử lý & tài nguyên",
        "",
        "| Chỉ số | Giá trị |",
        "| --- | --- |",
        f"| `upload_sec` | {t.get('upload_sec', '—')}s |",
        f"| `process_sec` | {t.get('process_sec', '—')}s |",
        f"| `export_sec` (6 định dạng) | {t.get('export_sec', '—')}s |",
        f"| `total_e2e_sec` | {t.get('total_e2e_sec', '—')}s |",
        f"| Realtime factor (`duration / process`) | {t.get('realtime_factor', '—')}x |",
        f"| `attempts` / `provider_calls` | {result.get('job', {}).get('attempts', '—')} / {result.get('job', {}).get('provider_calls', '—')} |",
        f"| RSS server (trước / đỉnh / sau) | {result.get('server_rss_mib', {}).get('before', '—')} / {result.get('server_rss_mib', {}).get('peak', '—')} / {result.get('server_rss_mib', {}).get('after', '—')} MiB |",
    ])
    if t.get("stage_timeline"):
        stages = ", ".join(f"{s['stage']}@{s['elapsed_sec']}s" for s in t["stage_timeline"])
        lines.append(f"\n- **Stage timeline:** `{stages}`")

    integ = result.get("integrity")
    if integ:
        lines.extend([
            "",
            "## Tính toàn vẹn Transcript v2 & Diarization",
            "",
            "| Chỉ số | Giá trị |",
            "| --- | --- |",
            f"| Model | `{integ.get('models')}` |",
            f"| Số từ / số segment / tốc độ nói | {integ['word_count']:,} / {integ['segment_count']} / {integ.get('speech_rate_wpm', '—')} WPM |",
            f"| Số speaker phát hiện (kỳ vọng) | **{integ['speaker_count_detected']}** ({case.get('expected_speakers', '—')}) |",
            f"| `unknown` segments / % thời lượng | {integ['unknown_segments']} / {integ['unknown_duration_pct']}% |",
            f"| Speech coverage / Max gap | {integ['speech_coverage_pct']}% / {integ['max_gap_sec']}s |",
            f"| Segment min / avg / med / p95 / max | {integ['seg_min_sec']}s / {integ['seg_avg_sec']}s / {integ['seg_median_sec']}s / {integ['seg_p95_sec']}s / **{integ['seg_max_sec']}s** |",
            f"| Segment `> 20s` / `> 25s` | {integ['seg_over_20s']} / {integ['seg_over_25s']} |",
            f"| Timestamp OOB / inverted / unsorted | {integ['out_of_bounds_timestamps']} / {integ['inverted_segments']} / {integ['unsorted_segments']} |",
            f"| Text rỗng / trim whitespace / non-NFC / float noise | {integ['empty_text_segments']} / {integ['whitespace_trim_issues']} / {integ['non_nfc_segments']} / {integ['float_noise_hits']} |",
            f"| Mật độ dấu câu / 100 từ | {integ['punctuation_per_100_words']} |",
        ])
        if integ.get("speaker_shares"):
            lines.extend(["", "**Phân bổ speaker:**"])
            for sp, info in integ["speaker_shares"].items():
                lines.append(f"- `{sp}`: {info['segments']} segments, {info['seconds']}s ({info['pct_of_duration']}%)")
        if integ.get("repetition_anomalies"):
            lines.extend(["", "**Cảnh báo lặp n-gram (nghi vấn hallucination):**"])
            for rep in integ["repetition_anomalies"]:
                lines.append(f"- Lặp {rep['repeats']}x ({rep['ngram_size']} từ): `{rep['phrase']}`")

    sub = result.get("subtitle_eval")
    if sub and not sub.get("error"):
        lines.extend([
            "",
            f"## Đối chiếu bản tham chiếu (`{result.get('subtitle_type', 'unknown')}`)",
            "",
            "| Chỉ số | Giá trị |",
            "| --- | --- |",
            f"| Số từ tham chiếu / đầu ra | {sub['ref_words']:,} / {sub['hyp_words']:,} (`length_ratio={sub['length_ratio']}`) |",
            f"| **WER** (whitespace tokens, NFC, lowercase) | **{sub['wer_pct']}%** |",
            f"| **CER** (không khoảng trắng) | **{sub['cer_pct']}%** |",
        ])
        if sub.get("mismatch_excerpts"):
            lines.extend(["", "**Một số đoạn lệch tiêu biểu (<= 15 từ/đoạn):**"])
            for ex in sub["mismatch_excerpts"]:
                lines.append(f"- ({ex['type']}) Sub: `{ex['ref']}` | ASR: `{ex['hyp']}`")
    elif sub:
        lines.extend(["", f"## Đối chiếu phụ đề YouTube", "", f"- Không tính được: `{sub['error']}`"])

    exps = result.get("exports")
    if exps:
        lines.extend([
            "",
            "## Kiểm tra 6 định dạng export",
            "",
            "| Định dạng | Hợp lệ | Chi tiết |",
            "| --- | --- | --- |",
        ])
        for fmt in EXPORT_FORMATS:
            e = exps.get(fmt, {})
            detail = f"{e.get('bytes', 0):,}B"
            if fmt == "srt" and "cues" in e:
                detail += f", {e['cues']}/{e['expected_cues']} cues"
            elif fmt == "xlsx" and "transcript_rows" in e:
                detail += f", sheets={e.get('sheets')}, rows={e['transcript_rows']}/{e['expected_rows']}"
            elif fmt == "pdf" and "pages" in e:
                detail += f", {e['pages']} pages, {e.get('sample_chars', 0)} sample chars"
            elif e.get("error"):
                detail += f", error={e['error']}"
            lines.append(f"| `{fmt}` | {'OK' if e.get('ok') else 'FAIL'} | {detail} |")

    return "\n".join(lines) + "\n"


def run_case(case: dict[str, Any], provider: str, work_dir: Path, runs_dir: Path) -> int:
    case_id = case["id"]
    target_format = case.get("target_format", "m4a").lower()
    media_dir = work_dir / "media" / case_id
    media_path = media_dir / f"source.{target_format}"
    if not media_path.exists():
        download_case(case, work_dir)
    media_info = ffprobe_info(media_path)
    sub_path, sub_type = _detect_ref_file(media_dir, case.get("subtitle_type"))

    base_url, api_key = get_config()
    auth_headers = {"X-API-Key": api_key}

    # Check server health
    status_code, health, _ = http_json(f"{base_url}/health", {}, timeout=10)
    if status_code != 200:
        raise RuntimeError(f"Audio Service /health returned HTTP {status_code}: {health}")

    pid = find_audio_server_pid()
    rss_before = read_rss_mib(pid)
    rss_peak = rss_before

    out_dir = work_dir / "outputs" / f"{case_id}-{provider}"
    out_dir.mkdir(parents=True, exist_ok=True)

    result: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "provider": provider,
        "case": {
            "id": case_id,
            "group": case["group"],
            "video_id": case["video_id"],
            "url": case["url"],
            "title": case["title"],
            "channel": case.get("channel"),
            "category": case.get("category"),
            "expected_speakers": case.get("expected_speakers"),
            "target_format": target_format,
        },
        "media": media_info,
        "subtitle_type": sub_type,
        "status": "failed",
        "error": None,
        "timing": {},
        "job": {},
        "server_rss_mib": {"before": rss_before, "peak": rss_peak, "after": None},
    }

    t_e2e_start = time.monotonic()

    # 1. Upload
    up_status, uploaded, upload_sec, uploaded_mime = upload_multipart(
        f"{base_url}/api/audio", api_key, media_path, retention_days=30
    )
    result["uploaded_mime"] = uploaded_mime
    result["upload_http_status"] = up_status
    result["timing"]["upload_sec"] = round(upload_sec, 3)
    if up_status not in (200, 201):
        result["error"] = f"UPLOAD_HTTP_{up_status}: {uploaded.get('code') or uploaded.get('error') or uploaded.get('message')}"
        result["timing"]["total_e2e_sec"] = round(time.monotonic() - t_e2e_start, 3)
        result["server_rss_mib"]["after"] = read_rss_mib(pid)
        _save_run_report(runs_dir, case_id, provider, result)
        print(f"[FAIL] {case_id} ({provider}) upload failed: {result['error']}")
        return 1

    audio_id = uploaded["audio_id"]
    result["audio_id"] = audio_id
    result["normalized_mime_type"] = uploaded.get("source", {}).get("mime_type")

    # 2. Start process job
    proc_status, started, _ = http_json(
        f"{base_url}/api/audio/{audio_id}/process",
        auth_headers,
        method="POST",
        timeout=60,
    )
    if proc_status not in (200, 202):
        result["error"] = f"PROCESS_HTTP_{proc_status}: {started.get('code') or started.get('error') or started.get('message')}"
        result["timing"]["total_e2e_sec"] = round(time.monotonic() - t_e2e_start, 3)
        result["server_rss_mib"]["after"] = read_rss_mib(pid)
        _save_run_report(runs_dir, case_id, provider, result)
        print(f"[FAIL] {case_id} ({provider}) process start failed: {result['error']}")
        return 1

    job_id = started["job_id"]
    t_proc_start = time.monotonic()
    deadline = t_proc_start + 35 * 60
    last_stage = None
    stage_timeline: list[dict[str, Any]] = []
    job: dict[str, Any] = started

    while True:
        if time.monotonic() > deadline:
            result["error"] = f"POLL_TIMEOUT after {round(time.monotonic() - t_proc_start, 1)}s"
            break
        cur_rss = read_rss_mib(pid)
        if cur_rss is not None and (rss_peak is None or cur_rss > rss_peak):
            rss_peak = cur_rss
        time.sleep(1.5)
        j_status, j_body, _ = http_json(
            f"{base_url}/api/audio/jobs/{job_id}", auth_headers, timeout=30
        )
        if j_status != 200:
            result["error"] = f"JOB_POLL_HTTP_{j_status}: {j_body}"
            break
        job = j_body
        stage = job.get("stage")
        if stage != last_stage:
            stage_timeline.append(
                {
                    "stage": stage,
                    "progress": job.get("progress"),
                    "elapsed_sec": round(time.monotonic() - t_proc_start, 2),
                }
            )
            last_stage = stage
        if job.get("status") in ("completed", "failed"):
            break

    process_sec = time.monotonic() - t_proc_start
    result["timing"]["process_sec"] = round(process_sec, 3)
    result["timing"]["stage_timeline"] = stage_timeline
    result["timing"]["realtime_factor"] = (
        round(media_info["duration_sec"] / process_sec, 2) if process_sec > 0 else None
    )
    result["job"] = {
        "job_id": job.get("job_id", job_id),
        "status": job.get("status"),
        "stage": job.get("stage"),
        "attempts": job.get("attempts"),
        "provider_calls": job.get("provider_calls"),
        "error": job.get("error"),
    }

    if job.get("status") != "completed":
        result["status"] = "failed"
        if not result["error"]:
            result["error"] = f"JOB_FAILED: {job.get('error')}"
        result["timing"]["total_e2e_sec"] = round(time.monotonic() - t_e2e_start, 3)
        result["server_rss_mib"]["peak"] = rss_peak
        result["server_rss_mib"]["after"] = read_rss_mib(pid)
        (out_dir / "metadata.json").write_text(
            json.dumps({"uploaded": uploaded, "job": job}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        _save_run_report(runs_dir, case_id, provider, result)
        print(f"[FAIL] {case_id} ({provider}) job failed in {process_sec:.2f}s: {result['error']}")
        return 1

    # 3. Export all 6 formats
    t_exp_start = time.monotonic()
    export_times: dict[str, float] = {}
    export_errors: list[str] = []
    for fmt in EXPORT_FORMATS:
        e_status, data, e_sec = http_bytes(
            f"{base_url}/api/audio/{audio_id}/export?format={fmt}",
            auth_headers,
            timeout=120,
        )
        export_times[fmt] = round(e_sec, 3)
        if e_status != 200:
            export_errors.append(f"{fmt}:HTTP_{e_status}")
            continue
        (out_dir / f"transcript.{fmt}").write_bytes(data)

    export_sec = time.monotonic() - t_exp_start
    result["timing"]["export_sec"] = round(export_sec, 3)
    result["timing"]["export_per_format_sec"] = export_times
    result["timing"]["total_e2e_sec"] = round(time.monotonic() - t_e2e_start, 3)

    (out_dir / "metadata.json").write_text(
        json.dumps({"uploaded": uploaded, "job": job}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    rss_after = read_rss_mib(pid)
    if rss_after is not None and (rss_peak is None or rss_after > rss_peak):
        rss_peak = rss_after
    result["server_rss_mib"] = {"before": rss_before, "peak": rss_peak, "after": rss_after}

    # 4. Validate transcript & exports
    integrity, exports, full_text = validate_transcript_and_exports(out_dir, media_info["duration_sec"])
    result["integrity"] = integrity
    result["exports"] = exports
    if export_errors:
        result["error"] = "EXPORT_ERRORS: " + ", ".join(export_errors)

    # 5. Compute reference WER/CER (human gold text or VTT subtitle)
    if sub_path and sub_path.exists():
        if sub_type == "gold_human":
            ref_text = sub_path.read_text(encoding="utf-8")
            asr_eval = compute_asr_metrics(ref_text, full_text)
            asr_eval["reference_kind"] = "gold_human"
            result["subtitle_eval"] = asr_eval
        else:
            parsed = parse_vtt(sub_path)
            asr_eval = compute_asr_metrics(parsed["text"], full_text)
            asr_eval["subtitle_cues"] = parsed["cue_count"]
            asr_eval["subtitle_is_rolling_auto"] = parsed["is_rolling_auto"]
            result["subtitle_eval"] = asr_eval
    else:
        result["subtitle_eval"] = {"error": "reference_not_available"}

    all_exports_ok = all(v.get("ok") for v in exports.values())
    result["status"] = "completed" if (all_exports_ok and not export_errors) else "completed_with_export_issues"
    _save_run_report(runs_dir, case_id, provider, result)

    wer_str = (
        f"{result['subtitle_eval']['wer_pct']}%"
        if "wer_pct" in result.get("subtitle_eval", {})
        else "n/a"
    )
    print(
        f"[DONE] {case_id} ({provider}) | status={result['status']} | dur={media_info['duration_sec']}s "
        f"| proc={process_sec:.2f}s ({result['timing']['realtime_factor']}x) | spk={integrity['speaker_count_detected']}/{case.get('expected_speakers')} "
        f"| segs={integrity['segment_count']} (max={integrity['seg_max_sec']}s) | WER={wer_str} | calls={job.get('provider_calls')}"
    )
    return 0


def _save_run_report(runs_dir: Path, case_id: str, provider: str, result: dict[str, Any]) -> None:
    runs_dir.mkdir(parents=True, exist_ok=True)
    json_out = runs_dir / f"{case_id}-{provider}.json"
    md_out = runs_dir / f"{case_id}-{provider}.md"
    json_out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_out.write_text(render_run_markdown(result), encoding="utf-8")


def summarize_runs(runs_dir: Path) -> None:
    files = sorted(runs_dir.glob("*.json"))
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in files]
    summary = []
    for r in rows:
        integ = r.get("integrity") or {}
        sub = r.get("subtitle_eval") or {}
        t = r.get("timing") or {}
        summary.append(
            {
                "case_id": r["case"]["id"],
                "group": r["case"]["group"],
                "provider": r["provider"],
                "format": r["case"].get("target_format"),
                "duration_sec": r["media"]["duration_sec"],
                "bytes": r["media"]["bytes"],
                "status": r["status"],
                "error": r.get("error"),
                "upload_sec": t.get("upload_sec"),
                "process_sec": t.get("process_sec"),
                "export_sec": t.get("export_sec"),
                "total_e2e_sec": t.get("total_e2e_sec"),
                "realtime_factor": t.get("realtime_factor"),
                "attempts": r.get("job", {}).get("attempts"),
                "provider_calls": r.get("job", {}).get("provider_calls"),
                "rss_peak_mib": r.get("server_rss_mib", {}).get("peak"),
                "speakers_detected": integ.get("speaker_count_detected"),
                "speakers_expected": r["case"].get("expected_speakers"),
                "unknown_pct": integ.get("unknown_duration_pct"),
                "segments": integ.get("segment_count"),
                "words": integ.get("word_count"),
                "wpm": integ.get("speech_rate_wpm"),
                "seg_avg_sec": integ.get("seg_avg_sec"),
                "seg_max_sec": integ.get("seg_max_sec"),
                "seg_over_20s": integ.get("seg_over_20s"),
                "seg_over_25s": integ.get("seg_over_25s"),
                "ts_issues": (
                    (integ.get("out_of_bounds_timestamps") or 0)
                    + (integ.get("inverted_segments") or 0)
                    + (integ.get("unsorted_segments") or 0)
                ),
                "float_noise": integ.get("float_noise_hits"),
                "whitespace_issues": integ.get("whitespace_trim_issues"),
                "non_nfc": integ.get("non_nfc_segments"),
                "subtitle_type": r.get("subtitle_type"),
                "wer_pct": sub.get("wer_pct"),
                "cer_pct": sub.get("cer_pct"),
                "length_ratio": sub.get("length_ratio"),
                "punct_per_100w": integ.get("punctuation_per_100_words"),
                "repetitions": len(integ.get("repetition_anomalies") or []),
                "exports_ok": all(v.get("ok") for v in (r.get("exports") or {}).values()) if r.get("exports") else False,
            }
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def compare_pair(case_id: str, work_dir: Path, runs_dir: Path) -> None:
    oai_txt_path = work_dir / "outputs" / f"{case_id}-openai" / "transcript.json"
    aai_txt_path = work_dir / "outputs" / f"{case_id}-assemblyai" / "transcript.json"
    if not oai_txt_path.exists() or not aai_txt_path.exists():
        raise SystemExit(f"Missing outputs for pair {case_id}")
    oai_tr = json.loads(oai_txt_path.read_text(encoding="utf-8"))
    aai_tr = json.loads(aai_txt_path.read_text(encoding="utf-8"))
    oai_run = json.loads((runs_dir / f"{case_id}-openai.json").read_text(encoding="utf-8"))
    aai_run = json.loads((runs_dir / f"{case_id}-assemblyai.json").read_text(encoding="utf-8"))
    diff = compute_asr_metrics(oai_tr.get("text", ""), aai_tr.get("text", ""))
    oai_proc = oai_run.get("timing", {}).get("process_sec") or 0
    aai_proc = aai_run.get("timing", {}).get("process_sec") or 0
    payload = {
        "case_id": case_id,
        "duration_sec": oai_run["media"]["duration_sec"],
        "format": oai_run["case"].get("target_format"),
        "openai_process_sec": oai_proc,
        "assemblyai_process_sec": aai_proc,
        "speedup_x": round(oai_proc / aai_proc, 2) if aai_proc > 0 else None,
        "openai_speakers": oai_run["integrity"]["speaker_count_detected"],
        "assemblyai_speakers": aai_run["integrity"]["speaker_count_detected"],
        "openai_segments": oai_run["integrity"]["segment_count"],
        "assemblyai_segments": aai_run["integrity"]["segment_count"],
        "openai_seg_max_sec": oai_run["integrity"]["seg_max_sec"],
        "assemblyai_seg_max_sec": aai_run["integrity"]["seg_max_sec"],
        "cross_model_token_divergence_pct": diff.get("wer_pct"),
        "cross_model_char_divergence_pct": diff.get("cer_pct"),
        "openai_words": diff.get("ref_words"),
        "assemblyai_words": diff.get("hyp_words"),
        "length_ratio_aai_over_oai": diff.get("length_ratio"),
        "diff_excerpts": diff.get("mismatch_excerpts"),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def self_test() -> None:
    import tempfile

    sample_vtt = """WEBVTT
Kind: captions
Language: vi

00:00:00.000 --> 00:00:02.000 align:start position:0%
Xin <00:00:00.500><c>chào</c> <00:00:01.000><c>các</c> <00:00:01.500><c>bạn</c>

00:00:02.000 --> 00:00:02.010 align:start position:0%
Xin chào các bạn

00:00:02.010 --> 00:00:04.000 align:start position:0%
Xin chào các bạn
hôm <00:00:02.500><c>nay</c> <00:00:03.000><c>chúng</c> <00:00:03.500><c>ta</c> <00:00:03.800><c>họp</c>

00:00:04.000 --> 00:00:05.000 align:start position:0%
[âm nhạc]
"""
    with tempfile.NamedTemporaryFile("w", suffix=".auto.vi.vtt", delete=False, encoding="utf-8") as tf:
        tf.write(sample_vtt)
        tmp = Path(tf.name)
    try:
        parsed = parse_vtt(tmp)
        expected = "Xin chào các bạn hôm nay chúng ta họp"
        assert parsed["text"] == expected, f"Got: {parsed['text']!r}"
        exact = compute_asr_metrics(parsed["text"], expected)
        assert exact["wer"] == 0.0 and exact["cer"] == 0.0, f"Unexpected exact metrics: {exact}"
        edited = compute_asr_metrics(parsed["text"], "Xin chào các bạn hôm nay chúng mình họp")
        assert edited["word_distance"] == 1, f"Expected dist 1, got {edited}"
        reps = detect_repetitions("cảm ơn bạn cảm ơn bạn cảm ơn bạn cảm ơn bạn")
        assert len(reps) == 1 and reps[0]["repeats"] == 4, f"Unexpected reps: {reps}"
        print("[SELF-TEST OK]", json.dumps({"parsed": parsed["text"], "exact_wer": exact["wer"], "edited_wer_pct": edited["wer_pct"], "reps": reps}, ensure_ascii=False))
    finally:
        tmp.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_dl = sub.add_parser("download", help="Download audio and Vietnamese subtitles for manifest cases")
    p_dl.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    p_dl.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    p_dl.add_argument("--case", help="Specific case ID")
    p_dl.add_argument("--group", choices=["short", "long"], help="Download only short or long cases")
    p_dl.add_argument("--all", action="store_true", help="Download all cases")

    p_run = sub.add_parser("run", help="Run a single case against the running Audio Service")
    p_run.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    p_run.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    p_run.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    p_run.add_argument("--case", required=True)
    p_run.add_argument("--provider", choices=["openai", "assemblyai"], required=True)

    p_sum = sub.add_parser("summarize", help="Print JSON summary of all run reports")
    p_sum.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)

    p_cmp = sub.add_parser("compare-pair", help="Compare OpenAI and AssemblyAI outputs for a case")
    p_cmp.add_argument("--case", required=True)
    p_cmp.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    p_cmp.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)

    sub.add_parser("self-test", help="Smoke-test VTT parser and WER/CER metrics")

    args = parser.parse_args()
    if args.cmd == "self-test":
        self_test()
        return 0
    if args.cmd == "summarize":
        summarize_runs(args.runs_dir)
        return 0
    if args.cmd == "compare-pair":
        compare_pair(args.case, args.work_dir, args.runs_dir)
        return 0
    if args.cmd == "download":
        manifest = load_manifest(args.manifest)
        targets = manifest["cases"]
        if args.case:
            targets = [find_case(manifest, args.case)]
        elif args.group:
            targets = [c for c in targets if c["group"] == args.group]
        elif not args.all:
            raise SystemExit("Specify --case, --group, or --all")
        for c in targets:
            download_case(c, args.work_dir)
        return 0
    if args.cmd == "run":
        manifest = load_manifest(args.manifest)
        case = find_case(manifest, args.case)
        return run_case(case, args.provider, args.work_dir, args.runs_dir)
    return 1


if __name__ == "__main__":
    sys.exit(main())
