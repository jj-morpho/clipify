import json
import os
import re

import anthropic

MODEL = "claude-sonnet-4-6"

SYSTEM = """You are a video clip selector. Given a Whisper transcript with segment timestamps and a user's description of what they want to find, return 3-7 candidate clips that best match the user's request.

Each clip should:
- Be 10-40 seconds long (start on a natural sentence boundary, end after a punchline/payoff)
- Stand alone without prior context
- Genuinely match the user's stated requirement

Return ONLY a JSON array. No prose, no markdown fences. Schema:
[{"start": 12.4, "end": 28.1, "title": "short catchy title", "why": "one sentence on why this matches the user's prompt"}]"""


def _compact_transcript(transcript: dict) -> str:
    lines = []
    for seg in transcript.get("segments", []):
        start = seg.get("start", 0)
        text = seg.get("text", "").strip()
        if text:
            lines.append(f"[{start:.1f}] {text}")
    return "\n".join(lines)


def select_clips(transcript: dict, user_prompt: str) -> list[dict]:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY not set")

    client = anthropic.Anthropic()
    compact = _compact_transcript(transcript)

    msg = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=[
            {"type": "text", "text": SYSTEM},
            {
                "type": "text",
                "text": f"TRANSCRIPT:\n{compact}",
                "cache_control": {"type": "ephemeral"},
            },
        ],
        messages=[{"role": "user", "content": f"USER REQUEST: {user_prompt}"}],
    )

    raw = "".join(b.text for b in msg.content if hasattr(b, "text")).strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if not match:
        raise ValueError(f"no JSON array in model response: {raw[:200]}")
    return json.loads(match.group(0))
