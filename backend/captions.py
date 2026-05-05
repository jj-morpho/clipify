import json
from pathlib import Path


def _hex_to_ass(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b.upper()}{g.upper()}{r.upper()}"


def _ass_time(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_custom_ass(transcript_json: Path, out: Path, style: dict, play_w: int = 1080, play_h: int = 1920):
    """Render an ASS file from a Whisper JSON, with a fully customizable style dict.

    style fields (all optional):
        fontName, fontSize, primaryColor, outlineColor, highlightColor,
        outlineWidth, shadow, bold, italic, alignment (1-9 numpad),
        marginV, wordsPerLine, highlightActive, uppercase, fadeIn, popScale
    """
    data = json.loads(Path(transcript_json).read_text())

    primary = _hex_to_ass(style.get("primaryColor", "#FFFFFF"))
    outline = _hex_to_ass(style.get("outlineColor", "#000000"))
    highlight = _hex_to_ass(style.get("highlightColor", "#FFFF00"))

    bold = -1 if style.get("bold", True) else 0
    italic = -1 if style.get("italic", False) else 0
    font = style.get("fontName", "Arial Black")
    size = int(style.get("fontSize", 72))
    border = float(style.get("outlineWidth", 4))
    shadow = float(style.get("shadow", 2))
    alignment = int(style.get("alignment", 2))
    margin_v = int(style.get("marginV", 200))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_w}
PlayResY: {play_h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},{primary},{highlight},{outline},&H00000000,{bold},{italic},0,0,100,100,0,0,1,{border},{shadow},{alignment},80,80,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    words = []
    for seg in data.get("segments", []):
        for w in seg.get("words", []):
            txt = w.get("word", "").strip()
            if not txt:
                continue
            if style.get("uppercase", False):
                txt = txt.upper()
            words.append({"start": float(w["start"]), "end": float(w["end"]), "text": txt})

    chunk_size = max(1, int(style.get("wordsPerLine", 4)))
    fade_in = bool(style.get("fadeIn", False))
    pop = bool(style.get("popScale", False))
    highlight_active = bool(style.get("highlightActive", True))

    lines = []
    for i in range(0, len(words), chunk_size):
        chunk = words[i : i + chunk_size]
        if not chunk:
            continue
        chunk_start = chunk[0]["start"]
        chunk_end = chunk[-1]["end"]

        if highlight_active:
            for j, w in enumerate(chunk):
                parts = []
                for k, ww in enumerate(chunk):
                    if k == j:
                        tag = f"{{\\c{highlight}}}"
                        if pop:
                            tag = f"{{\\c{highlight}\\fscx115\\fscy115}}"
                        parts.append(f"{tag}{ww['text']}{{\\r}}")
                    else:
                        parts.append(ww["text"])
                text = " ".join(parts)
                if fade_in and j == 0:
                    text = "{\\fad(120,0)}" + text
                lines.append(
                    f"Dialogue: 0,{_ass_time(w['start'])},{_ass_time(w['end'])},Default,,0,0,0,,{text}"
                )
        else:
            text = " ".join(w["text"] for w in chunk)
            if fade_in:
                text = "{\\fad(120,80)}" + text
            lines.append(
                f"Dialogue: 0,{_ass_time(chunk_start)},{_ass_time(chunk_end)},Default,,0,0,0,,{text}"
            )

    Path(out).write_text(header + "\n".join(lines) + "\n")
