import json
import subprocess
from pathlib import Path

FILLERS = {
    "um", "uh", "uhh", "umm", "er", "erm", "ah", "hmm",
    "like", "basically", "literally", "actually", "honestly",
    "sorta", "kinda",
}
FILLER_BIGRAMS = {"you know", "i mean", "sort of", "kind of"}


def _normalize(token: str) -> str:
    return token.strip().lower().strip(",.?!\"'")


def _detect_filler_ranges(transcript_json: Path) -> list[tuple[float, float]]:
    data = json.loads(Path(transcript_json).read_text())
    drops: list[tuple[float, float]] = []
    for seg in data.get("segments", []):
        words = seg.get("words", [])
        i = 0
        while i < len(words):
            w1 = _normalize(words[i].get("word", ""))
            w2 = _normalize(words[i + 1].get("word", "")) if i + 1 < len(words) else ""
            bigram = f"{w1} {w2}"
            if w2 and bigram in FILLER_BIGRAMS:
                drops.append((float(words[i]["start"]), float(words[i + 1]["end"])))
                i += 2
            elif w1 in FILLERS:
                drops.append((float(words[i]["start"]), float(words[i]["end"])))
                i += 1
            else:
                i += 1
    return drops


def trim_clip(src: Path, out: Path, start: float, end: float):
    """Frame-accurate trim with re-encode."""
    duration = max(0.1, end - start)
    subprocess.run(
        [
            "ffmpeg", "-y", "-ss", f"{start}", "-i", str(src), "-t", f"{duration}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k",
            str(out),
        ],
        check=True, capture_output=True,
    )


def remove_fillers(clip_src: Path, clip_transcript_json: Path, out: Path):
    """Cut filler-word ranges out of a clip via ffmpeg select/aselect."""
    drops = _detect_filler_ranges(clip_transcript_json)
    if not drops:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(clip_src), "-c", "copy", str(out)],
            check=True, capture_output=True,
        )
        return drops

    drops.sort()
    expr = "*".join(f"not(between(t,{a:.3f},{b:.3f}))" for a, b in drops)
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(clip_src),
            "-vf", f"select='{expr}',setpts=N/FRAME_RATE/TB",
            "-af", f"aselect='{expr}',asetpts=N/SR/TB",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k",
            str(out),
        ],
        check=True, capture_output=True,
    )
    return drops


def burn_captions(clip_src: Path, ass_path: Path, out: Path, fonts_dir: Path | None = None):
    vf = f"subtitles={ass_path}"
    if fonts_dir is not None:
        vf += f":fontsdir={fonts_dir}"
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(clip_src),
            "-vf", vf,
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "copy",
            str(out),
        ],
        check=True, capture_output=True,
    )


def extract_audio(src: Path, out: Path):
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(out)],
        check=True, capture_output=True,
    )


def transcribe(audio: Path, out_dir: Path, model: str = "tiny.en", language: str = "en") -> Path:
    cmd = [
        "whisper", str(audio),
        "--model", model,
        "--word_timestamps", "True",
        "--output_format", "json",
        "--output_dir", str(out_dir),
    ]
    if language:
        cmd += ["--language", language]
    subprocess.run(cmd, check=True, capture_output=True)
    return out_dir / f"{audio.stem}.json"
