"""Build ElevenLabs music plans from the lyric-to-any-genre recipes.

The hook text is copied into every hook section. Verses are the lines around it.
Style words are concrete: BPM, key, instruments, rhythm, vocal, and production.
"""

import json
from pathlib import Path

LIBRARY_PATH = Path(__file__).with_name("style_library.json")
LIBRARY = json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))

CLEAR_VOCAL_NEGATIVES = [
    "mumbled vocals",
    "buried vocals",
    "screaming",
    "spoken word only",
    "long instrumental intro",
    "instrumental only",
]

ADHERENCE = {
    "hook": "high",
    "intro": "high",
    "outro": "high",
    "verse": "medium",
    "rap": "medium",
    "bridge": "low",
    "breakdown": "low",
    "scat": "low",
    "drop": "low",
}

ENERGY = {
    "hook": ["hook energy", "lyrics clear and upfront"],
    "verse": ["verse energy", "stripped back"],
    "rap": ["rap verse", "lines end on a rhyme"],
    "bridge": ["half-time feel", "stripped back"],
    "intro": ["vocals enter immediately"],
    "outro": ["clean ending", "no fade into silence"],
    "drop": ["full drums", "high energy"],
    "scat": ["scat syllables", "playful"],
    "breakdown": ["stripped back", "half-time feel"],
}

SECTION_HEADER = {
    "hook": "Hook",
    "verse": "Verse",
    "rap": "Rap",
    "bridge": "Bridge",
    "intro": "Intro",
    "outro": "Outro",
    "drop": "Drop",
    "scat": "Scat",
    "breakdown": "Breakdown",
}


def list_genres():
    return [
        {"id": genre_id, "name": recipe["name"], "family": recipe["family"], "bpm": recipe["bpm"]}
        for genre_id, recipe in LIBRARY.items()
    ]


def describe(genre_id):
    recipe = LIBRARY.get(genre_id or "")
    if not recipe:
        return {"name": "", "family": ""}
    return {"name": recipe["name"], "family": recipe["family"]}


def _pick_bpm(recipe):
    low, high = recipe["bpm"]
    return low + max(0, (high - low) // 4)


def _section_lines(kind, hook, verse):
    if kind in {"hook", "intro", "outro"}:
        return list(hook)
    if kind == "scat":
        return ["doo-bee-doo bah-dah", "doo-bee-doo bah-dah"]
    return list(verse)


def _styles(recipe, bpm, key, section):
    styles = [
        recipe["signature"],
        f"{bpm} BPM",
        f"key of {key}",
        recipe["rhythm"],
        recipe["vocal"],
        recipe["production"],
        *recipe["instruments"][:4],
        *ENERGY.get(section, ["vocals forward"]),
    ]
    seen = []
    for style in styles:
        if style and style not in seen:
            seen.append(style)
    return seen[:50]


def _negatives(recipe):
    seen = []
    for style in [*CLEAR_VOCAL_NEGATIVES, *recipe.get("negatives", [])]:
        if style not in seen:
            seen.append(style)
    return seen[:50]


def build_plan(hook, verse, genre_id, total_ms=40000):
    recipe = LIBRARY[genre_id]
    bpm = _pick_bpm(recipe)
    key = recipe["keys"][0]
    sections = list(recipe["sections"])
    hook_count = sections.count("hook")
    weights = [1.4 if section == "hook" else 1.0 for section in sections]
    weight_sum = sum(weights) or 1
    durations = [max(3000, int(total_ms * weight / weight_sum)) for weight in weights]
    durations[-1] += total_ms - sum(durations)
    chunks = []
    display = []
    for section, duration in zip(sections, durations):
        lines = _section_lines(section, hook, verse)
        header = SECTION_HEADER.get(section, "Verse")
        text = f"[{header}]\n" + "\n".join(lines)
        chunks.append(
            {
                "text": text,
                "duration_ms": duration,
                "positive_styles": _styles(recipe, bpm, key, section),
                "negative_styles": _negatives(recipe),
                "context_adherence": ADHERENCE.get(section, "medium"),
            }
        )
        display.extend(lines)
    plan = {"chunks": chunks}
    return {
        "genre": genre_id,
        "name": recipe["name"],
        "family": recipe["family"],
        "bpm": bpm,
        "key": key,
        "vocal": recipe["vocal"],
        "vocal_type": recipe["vocal_type"],
        "tempo_band": "slow" if bpm < 90 else "mid" if bpm < 120 else "fast",
        "hook_sections": hook_count,
        "plan": plan,
        "display_lyrics": "\n".join(display),
        "problems": check_plan(plan, hook),
    }


def check_plan(plan, hook):
    problems = []
    chunks = plan.get("chunks") or []
    if not chunks or len(chunks) > 30:
        problems.append("A plan needs 1 to 30 sections.")
    hook_text = "\n".join(hook)
    hook_hits = 0
    total = 0
    for index, chunk in enumerate(chunks):
        duration = chunk.get("duration_ms") or 0
        total += duration
        if duration < 3000 or duration > 120000:
            problems.append(f"Section {index + 1} is outside 3–120 seconds.")
        if len(chunk.get("positive_styles") or []) > 50 or len(chunk.get("negative_styles") or []) > 50:
            problems.append(f"Section {index + 1} has too many styles.")
        if index == 0 and len(chunk.get("positive_styles") or []) < 7:
            problems.append("The first section needs at least 7 concrete styles.")
        if "[Hook]" in (chunk.get("text") or "") and hook_text in chunk["text"]:
            hook_hits += 1
        adherence = chunk.get("context_adherence")
        if adherence not in {"high", "medium", "low"}:
            problems.append(f"Section {index + 1} has no adherence level.")
    if hook_hits < 2:
        problems.append("The hook must be sung at least twice, word for word.")
    if total < 30000 or total > 50000:
        problems.append(f"Length is {total} ms; study songs stay near 40 seconds.")
    return problems


def build_study_song(parts, genre_id, hook_line):
    """One clear tempo, the hook sung again, and the vocal kept in front of the beat."""
    recipe = LIBRARY[genre_id]
    bpm = 96
    key = recipe["keys"][0]
    section_ms = 18000
    styles = [
        recipe["signature"],
        f"{bpm} BPM",
        f"key of {key}",
        "steady simple backbeat",
        "clear sung lead vocal",
        "lyrics louder than the instruments",
        "every word intelligible",
        "catchy repeated hook",
        "singing starts immediately",
        *recipe["instruments"][:2],
    ]
    negatives = [
        "mumbled vocals",
        "buried vocals",
        "whispered vocals",
        "instrumental only",
        "long instrumental intro",
        "spoken word only",
        "screaming",
        "heavy reverb on the vocal",
        "crowd noise",
    ]
    headers = ["Verse", "Chorus", "Chorus"]
    chunks = []
    display = []
    for header, lines in zip(headers, parts):
        chunks.append(
            {
                "text": f"[{header}]\n" + "\n".join(lines),
                "duration_ms": section_ms,
                "positive_styles": styles[:50],
                "negative_styles": negatives,
                "context_adherence": "high",
            }
        )
        display.extend(lines)
    sung = "\n".join(chunk["text"] for chunk in chunks)
    problems = []
    if sung.count(hook_line) < 2:
        problems.append("The memory line has to be sung more than once.")
    if len(chunks) != 3 or any(len(lines) != 4 for lines in parts):
        problems.append("Each song needs a 4-line verse and two 4-line choruses.")
    return {
        "genre": genre_id,
        "name": recipe["name"],
        "family": recipe["family"],
        "bpm": bpm,
        "key": key,
        "vocal": "clear sung lead vocal",
        "vocal_type": recipe["vocal_type"],
        "tempo_band": "mid",
        "hook_sections": 2,
        "duration_seconds": section_ms * len(chunks) // 1000,
        "plan": {"chunks": chunks},
        "display_lyrics": "\n".join(display),
        "problems": problems,
    }


def check_spread(plans):
    """No two songs may share genre family, tempo band, and vocal type."""
    problems = []
    seen = {}
    for plan in plans:
        signature = (plan["family"], plan["tempo_band"], plan["vocal_type"])
        if signature in seen:
            problems.append(f"{plan['genre']} matches {seen[signature]} on family, tempo, and vocal.")
        seen[signature] = plan["genre"]
    return problems
