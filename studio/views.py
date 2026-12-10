from pathlib import Path

import requests
from django.conf import settings
from django.core.files import File
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from catalog.media import absolute_media_url
from catalog.models import Chapter, Item, Variant
from catalog.queries import PHOTO_LYRICS

from .models import DrawEntry, ExamQuestion, SongifySong
from .services import align_words, synthesize, to_vtt, write_lyrics, write_questions

BASIC_VOICES = {"original", "leo", "aria"}


def _premium(user):
    return user.plan == "premium" and user.parent_consent_ok


def _song_payload(request, song):
    return {
        "id": song.id,
        "title": song.title,
        "style": song.style,
        "speed": song.speed,
        "voice": song.voice,
        "length_label": song.length_label,
        "lyrics": song.lyrics,
        "words": song.words,
        "status": song.status,
        "detail": song.detail,
        "audio_url": absolute_media_url(request, song.audio),
        "source": song.source_notes[:180],
        "created_at": song.created_at,
    }


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def songify(request):
    if request.method == "GET":
        songs = SongifySong.objects.filter(user=request.user)[:40]
        return Response([_song_payload(request, s) for s in songs])
    if not _premium(request.user):
        return Response({"detail": "Songify is a Premium feature."}, status=403)
    start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used = SongifySong.objects.filter(user=request.user, created_at__gte=start).count()
    if used >= 30:
        return Response({"detail": "You have used this month's 30 Songify songs."}, status=429)
    notes = (request.data.get("notes") or "").strip()
    if len(notes) < 12:
        return Response({"detail": "Add a little more of your notes first."}, status=400)
    style = str(request.data.get("style") or "pop")[:40]
    speed = str(request.data.get("speed") or "study")[:40]
    voice = str(request.data.get("voice") or "aria")[:40]
    length_label = str(request.data.get("length_label") or "verse")[:40]
    try:
        written = write_lyrics(notes, style, length_label, speed)
    except Exception:
        return Response({"detail": "OpenAI could not write the lyrics. Check the API key and try again."}, status=502)
    lines = written["lines"] or ["Nothing to sing yet"]
    lyrics = "\n".join(lines)
    song = SongifySong.objects.create(
        user=request.user,
        title=written["title"],
        source_notes=notes[:8000],
        style=style,
        speed=speed,
        voice=voice,
        length_label=length_label,
        lyrics=lyrics,
        status="ready",
        detail="Lyrics are ready." if written["source"] == "openai" else "Lyrics used a local template because OpenAI is not configured.",
    )
    filename = f"song-{song.id}.mp3"
    dest = Path(settings.MEDIA_ROOT) / "songify" / filename
    try:
        made = synthesize(lyrics, voice, dest)
    except requests.RequestException:
        made = False
        song.detail = "ElevenLabs did not return audio. The lyrics are still saved."
    if made:
        with dest.open("rb") as handle:
            song.audio.save(filename, File(handle), save=False)
        words = align_words(dest)
        if words:
            song.words = words
            song.vtt = to_vtt(words)
            song.detail = "Sung with ElevenLabs and aligned with Whisper."
        else:
            song.words = _even_words(lines)
            song.vtt = to_vtt(song.words)
            song.detail = "Audio is ready. Whisper was not configured, so the highlight is estimated."
    else:
        song.words = _even_words(lines)
        song.vtt = to_vtt(song.words)
        if "ElevenLabs" not in song.detail:
            song.detail = "No ElevenLabs audio yet. Lyrics and an estimated highlight are ready."
    song.save()
    return Response(_song_payload(request, song))


def _even_words(lines):
    words = []
    clock = 0.4
    for line in lines:
        for token in line.split():
            words.append({"t": round(clock, 2), "word": token})
            clock += 0.45
    return words


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def song_vtt(request, song_id):
    song = get_object_or_404(SongifySong, id=song_id, user=request.user)
    return Response({"vtt": song.vtt, "words": song.words})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def render_variant(request, item_id):
    item = get_object_or_404(Item, id=item_id)
    voice = str(request.data.get("voice") or "original")[:40]
    style = str(request.data.get("style") or "pop")[:40]
    unlocked = item.free_this_week or request.user.plan in {"basic", "premium"}
    if not unlocked:
        return Response({"detail": "Samples stay on the original version."}, status=403)
    if request.user.plan != "premium" and not item.free_this_week and voice not in BASIC_VOICES:
        return Response({"detail": "Basic includes the original voice plus Leo and Aria."}, status=403)
    existing = Variant.objects.filter(item=item, voice=voice, style=style).first()
    if existing and existing.audio:
        return Response({"audio_url": absolute_media_url(request, existing.audio), "words": existing.words or item.words, "cached": True})
    if item.audio:
        return Response(
            {
                "audio_url": absolute_media_url(request, item.audio),
                "words": item.words,
                "cached": True,
                "detail": "This recording stays. Sound and voice colour are applied while it plays.",
            }
        )
    text = item.lyrics or "\n".join(PHOTO_LYRICS)
    filename = f"item-{item.id}-{voice}-{style}.mp3"
    dest = Path(settings.MEDIA_ROOT) / "variants" / filename
    try:
        made = synthesize(text, voice, dest)
    except Exception:
        made = False
    variant, _ = Variant.objects.get_or_create(item=item, voice=voice, style=style)
    if made:
        with dest.open("rb") as handle:
            variant.audio.save(filename, File(handle), save=False)
        words = align_words(dest) or item.words
        variant.words = words
        variant.save()
        return Response({"audio_url": absolute_media_url(request, variant.audio), "words": words, "cached": False})
    variant.words = item.words
    variant.save()
    return Response(
        {
            "audio_url": "",
            "words": item.words,
            "cached": False,
            "detail": "Voice change is saved. Add ElevenLabs and OpenAI keys to render and align the audio.",
        }
    )


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def questions(request):
    if not _premium(request.user):
        return Response({"detail": "Important questions are a Premium feature.", "locked": True}, status=403)
    chapter_id = request.query_params.get("chapter") or request.data.get("chapter")
    chapter = Chapter.objects.filter(id=chapter_id).first() if chapter_id else Chapter.objects.filter(title__icontains="Life Processes").first()
    if request.method == "POST":
        notes = ""
        if chapter:
            notes = "\n".join(chapter.items.values_list("study_notes", flat=True))
        generated = write_questions(chapter.title if chapter else "Chapter", notes or "Use the chapter title only.")
        if generated and chapter:
            ExamQuestion.objects.filter(chapter=chapter).delete()
            for index, row in enumerate(generated[:8]):
                ExamQuestion.objects.create(
                    chapter=chapter,
                    prompt=str(row.get("prompt") or "")[:500],
                    marks=int(row.get("marks") or 3),
                    likelihood=str(row.get("likelihood") or "Often asked")[:40],
                    answer=str(row.get("answer") or "")[:2000],
                    order=index,
                )
    rows = ExamQuestion.objects.filter(chapter=chapter) if chapter else ExamQuestion.objects.none()
    return Response(
        {
            "chapter": None if not chapter else {"id": chapter.id, "title": chapter.title, "subject": chapter.subject.name},
            "questions": [
                {
                    "id": q.id,
                    "prompt": q.prompt,
                    "marks": q.marks,
                    "likelihood": q.likelihood,
                    "answer": q.answer,
                }
                for q in rows
            ],
        }
    )


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def draw(request):
    entry = DrawEntry.objects.filter(user=request.user).order_by("-created_at").first()
    if request.method == "GET":
        return Response(_draw_payload(entry, request.user))
    timetable = request.data.get("timetable") or []
    coverage = request.data.get("coverage") or {}
    if entry is None or entry.status == "won":
        entry = DrawEntry.objects.create(user=request.user)
    entry.timetable = timetable if isinstance(timetable, list) else []
    entry.coverage = coverage if isinstance(coverage, dict) else {}
    ready = bool(entry.timetable) and any(entry.coverage.values()) if isinstance(entry.coverage, dict) else False
    entry.status = "entered" if ready else "draft"
    track = request.user.tracks.filter(status="active").first()
    entry.term_label = f"This term · {track.label}" if track else "This term"
    entry.save()
    return Response(_draw_payload(entry, request.user))


def _draw_payload(entry, user):
    if not entry:
        return {"status": "empty", "timetable": [], "coverage": {}, "term_label": ""}
    return {
        "status": entry.status,
        "timetable": entry.timetable,
        "coverage": entry.coverage,
        "term_label": entry.term_label,
        "plan": user.plan,
    }
