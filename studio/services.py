import json
import os
from pathlib import Path

import requests
from django.conf import settings
from openai import OpenAI


VOICE_IDS = {
    "original": os.getenv("ELEVENLABS_VOICE_ORIGINAL", ""),
    "leo": os.getenv("ELEVENLABS_VOICE_LEO", ""),
    "aria": os.getenv("ELEVENLABS_VOICE_ARIA", ""),
    "nova": os.getenv("ELEVENLABS_VOICE_NOVA", ""),
    "kai": os.getenv("ELEVENLABS_VOICE_KAI", ""),
}


def _client():
    if not settings.OPENAI_API_KEY:
        return None
    return OpenAI(api_key=settings.OPENAI_API_KEY)


def write_lyrics(notes: str, style: str, length_label: str, speed: str) -> dict:
    client = _client()
    if not client:
        lines = [line.strip() for line in notes.split(".") if line.strip()][:8]
        if not lines:
            lines = ["Read the notes and say each fact once"]
        return {"title": "Study song", "lines": lines, "source": "template"}
    completion = client.chat.completions.create(
        model=settings.OPENAI_MODEL,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "You write study songs for school students. Keep every fact, formula and number "
                    "from the notes. Do not invent facts. Return JSON with keys title and lines (array of lyric lines)."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Style: {style}. Speed: {speed}. Length: {length_label}.\nNotes:\n{notes[:6000]}"
                ),
            },
        ],
    )
    data = json.loads(completion.choices[0].message.content or "{}")
    lines = [str(line).strip() for line in data.get("lines") or [] if str(line).strip()]
    return {"title": str(data.get("title") or "Study song")[:160], "lines": lines[:24], "source": "openai"}


def write_questions(chapter_title: str, notes: str) -> list[dict]:
    client = _client()
    if not client:
        return []
    completion = client.chat.completions.create(
        model=settings.OPENAI_MODEL,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    "Write likely exam questions for a school chapter. Return JSON "
                    '{"questions":[{"prompt","marks","likelihood","answer"}]} with 6 items. '
                    "Likelihood is one of: High chance, Often asked, Worth revising. "
                    "Answers must stay inside the supplied notes."
                ),
            },
            {"role": "user", "content": f"Chapter: {chapter_title}\nNotes:\n{notes[:6000]}"},
        ],
    )
    data = json.loads(completion.choices[0].message.content or "{}")
    return data.get("questions") or []


def _music_chunk(text: str, duration_ms: int) -> dict:
    return {
        "text": text[:6000],
        "duration_ms": duration_ms,
        "positive_styles": [
            "upbeat classroom pop",
            "clear sung vocals",
            "simple drum beat",
            "catchy rhyme",
            "moderate tempo",
            "bright melody",
            "repeated hook",
            "high quality production",
        ],
        "negative_styles": [
            "instrumental only",
            "mumbled vocals",
            "screaming",
            "heavy metal",
            "long instrumental intro",
            "spoken word only",
        ],
        "context_adherence": "high",
    }


def render_plan(plan: dict, dest: Path) -> bool:
    """Render one music_v2_5 composition plan. The plan's chunks already name the genre."""
    key = settings.ELEVENLABS_API_KEY
    chunks = (plan or {}).get("chunks") or []
    if not key or not chunks:
        return False
    response = requests.post(
        "https://api.elevenlabs.io/v1/music",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": key, "accept": "audio/mpeg", "content-type": "application/json"},
        json={"model_id": "music_v2_5", "composition_plan": {"chunks": chunks}},
        timeout=180,
    )
    if response.status_code >= 400:
        detail = response.text[:500].replace("\n", " ")
        raise requests.HTTPError(f"ElevenLabs music {response.status_code}: {detail}", response=response)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(response.content)
    return dest.exists() and dest.stat().st_size > 1000


def compose_song(lyrics: str, dest: Path, duration_ms: int = 40000) -> bool:
    """Sing lyric lines with one shared style. Study songs use render_plan instead."""
    if not lyrics.strip():
        return False
    sung = lyrics.strip()
    if "[Chorus]" in sung:
        verse, chorus = sung.split("[Chorus]", 1)
        verse = verse.strip() or "[Verse]"
        if not verse.startswith("["):
            verse = "[Verse]\n" + verse
        chorus = "[Chorus]\n" + chorus.strip()
        verse_ms = min(22000, max(14000, int(duration_ms * 0.45)))
        chorus_ms = max(14000, duration_ms - verse_ms)
        chunks = [_music_chunk(verse, verse_ms), _music_chunk(chorus, chorus_ms)]
    else:
        if not sung.startswith("["):
            sung = "[Verse]\n" + sung
        chunks = [_music_chunk(sung, max(10000, duration_ms))]
    return render_plan({"chunks": chunks}, dest)


def synthesize(text: str, voice_key: str, dest: Path) -> bool:
    key = settings.ELEVENLABS_API_KEY
    voice = VOICE_IDS.get(voice_key) or settings.ELEVENLABS_VOICE_ID
    if not key or not voice:
        return False
    response = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
        headers={"xi-api-key": key, "accept": "audio/mpeg", "content-type": "application/json"},
        json={"text": text[:4500], "model_id": settings.ELEVENLABS_MODEL},
        timeout=120,
    )
    response.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(response.content)
    return True


def align_words(audio_path: Path) -> list[dict]:
    client = _client()
    if not client or not audio_path.exists():
        return []
    with audio_path.open("rb") as audio:
        result = client.audio.transcriptions.create(
            model=settings.OPENAI_WHISPER_MODEL,
            file=audio,
            response_format="verbose_json",
            timestamp_granularities=["word"],
        )
    raw = getattr(result, "words", None)
    if raw is None and isinstance(result, dict):
        raw = result.get("words") or []
    words = []
    for word in raw or []:
        if isinstance(word, dict):
            token = word.get("word") or word.get("text") or ""
            start = word.get("start") or 0
        else:
            token = getattr(word, "word", "") or getattr(word, "text", "")
            start = getattr(word, "start", 0) or 0
        token = str(token).strip()
        if token:
            words.append({"t": float(start), "word": token})
    return words


def to_vtt(words: list[dict]) -> str:
    lines = ["WEBVTT", ""]
    for index, word in enumerate(words):
        start = float(word.get("t") or 0)
        end = float(words[index + 1]["t"]) if index + 1 < len(words) else start + 0.6
        lines.append(str(index + 1))
        lines.append(f"{_ts(start)} --> {_ts(end)}")
        lines.append(word.get("word") or "")
        lines.append("")
    return "\n".join(lines)


def _ts(seconds: float) -> str:
    millis = int(max(0, seconds) * 1000)
    hours, millis = divmod(millis, 3_600_000)
    minutes, millis = divmod(millis, 60_000)
    secs, millis = divmod(millis, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"
