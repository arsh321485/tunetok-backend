from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from accounts.views import user_payload
from studio.models import DrawEntry

from studio.genre_plans import describe

from .headings import clean_heading, clean_unit
from .media import absolute_media_url
from .models import Chapter, HookRule, Item, Mnemonic, Palace, PalaceRequest, Play, Star, Subject
from .queries import subjects_for_track


def item_card(item, user=None):
    starred = False
    if user and user.is_authenticated:
        starred = Star.objects.filter(user=user, item=item).exists()
    return {
        "id": item.id,
        "title": item.title,
        "kind": item.kind,
        "duration_seconds": item.duration_seconds,
        "free_this_week": item.free_this_week,
        "subject": item.chapter.subject.name,
        "subject_slug": item.chapter.subject.slug,
        "chapter": clean_heading(item.chapter.title),
        "chapter_id": item.chapter_id,
        "starred": starred,
        "has_audio": bool(item.audio),
        "has_video": bool(item.video),
        "hook": next((line.strip() for line in (item.lyrics or "").splitlines() if line.strip()), "")[:160],
        "genre": item.genre,
        "genre_label": describe(item.genre)["name"],
        "genre_bpm": item.genre_bpm,
    }


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    return Response({"ok": True, "service": "tunetok"})


@api_view(["GET"])
@permission_classes([AllowAny])
def samples(request):
    items = Item.objects.filter(free_this_week=True).select_related("chapter__subject")[:3]
    return Response([item_card(i) for i in items])


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def home(request):
    user = request.user
    track = user.tracks.filter(status="active").first()
    subjects = subjects_for_track(track)
    play = Play.objects.filter(user=user).select_related("item__chapter__subject").order_by("-updated_at").first()
    continue_item = None
    if play:
        card = item_card(play.item, user)
        card["position_seconds"] = play.position_seconds
        card["left_seconds"] = max(0, play.item.duration_seconds - int(play.position_seconds))
        continue_item = card
    free = [item_card(i, user) for i in Item.objects.filter(free_this_week=True).select_related("chapter__subject")[:10]]
    draw = DrawEntry.objects.filter(user=user).order_by("-created_at").first()
    return Response(
        {
            "user": user_payload(user),
            "subjects": subjects,
            "continue": continue_item,
            "free_this_week": free,
            "draw": None
            if not draw
            else {"status": draw.status, "term_label": draw.term_label},
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def subject_detail(request, slug):
    subject = get_object_or_404(Subject, slug=slug)
    chapters = []
    counted = subject.chapters.annotate(
        item_count=Count("items"),
        song_count=Count("items", filter=Q(items__audio__gt="")),
    ).order_by("number")
    for chapter in counted:
        chapters.append(
            {
                "id": chapter.id,
                "number": chapter.number,
                "title": clean_heading(chapter.title),
                "summary": clean_unit(chapter.summary),
                "items": chapter.item_count,
                "songs": chapter.song_count,
                "videos": chapter.song_count,
            }
        )
    return Response(
        {
            "slug": subject.slug,
            "name": subject.name,
            "video_count": subject.video_count,
            "chapters": chapters,
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def chapter_detail(request, chapter_id):
    chapter = get_object_or_404(Chapter.objects.select_related("subject"), id=chapter_id)
    return Response(
        {
            "id": chapter.id,
            "number": chapter.number,
            "title": clean_heading(chapter.title),
            "subject": chapter.subject.name,
            "subject_slug": chapter.subject.slug,
            "items": [item_card(i, request.user) for i in chapter.items.all()],
        }
    )


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
def item_detail(request, item_id):
    item = get_object_or_404(Item.objects.select_related("chapter__subject"), id=item_id)
    if request.method == "POST":
        if not request.user.is_authenticated:
            return Response({"detail": "Sign in to save where you stopped."}, status=401)
        position = float(request.data.get("position_seconds") or 0)
        play, _ = Play.objects.get_or_create(user=request.user, item=item)
        play.position_seconds = position
        play.save(update_fields=["position_seconds", "updated_at"])
    user = request.user if request.user.is_authenticated else None
    full = bool(item.free_this_week or (user and user.plan in {"basic", "premium"}))
    return Response(
        {
            **item_card(item, user),
            "lyrics": item.lyrics,
            "study_notes": item.study_notes,
            "words": item.video_words or item.words,
            "full_play": full,
            "sample_seconds": None if full else 30,
            "audio_url": absolute_media_url(request, item.audio),
            "video_url": absolute_media_url(request, item.video),
            "premium": bool(user and user.plan == "premium"),
            "plan": user.plan if user else "free",
            "mnemonic": mnemonic_payload(item),
        }
    )


def mnemonic_payload(item):
    """The hook, its notes, and the stops before and after it in the same palace wing."""
    row = Mnemonic.objects.select_related("palace").filter(item=item).first()
    if not row:
        return None
    # The sheet says never to mix the History and Politics wings in one walk.
    walk = list(
        Mnemonic.objects.filter(palace=row.palace, wing=row.wing)
        .select_related("item").order_by("station_order")
    )
    at = next(index for index, stop in enumerate(walk) if stop.pk == row.pk)
    fields = [
        "code", "wing", "station", "hook", "remember", "decode_key", "pairs", "understand", "explain", "gaps",
        "reference", "spot", "scene", "walk", "builds_on", "hook_type", "priority", "priority_basis", "example",
    ]
    return {
        **{field: getattr(row, field) for field in fields},
        "palace": row.palace.name,
        "palace_slug": row.palace.slug,
        "stop": at + 1,
        "stops": len(walk),
        "previous": _stop(walk[at - 1]) if at else None,
        "next": _stop(walk[at + 1]) if at + 1 < len(walk) else None,
    }


def _stop(row):
    return {
        "item_id": row.item_id,
        "code": row.code,
        "title": row.item.title,
        "station": row.station,
        "spot": row.spot,
        "wing": row.wing,
        "hook": row.hook,
        "priority": row.priority,
        "has_audio": bool(row.item.audio),
        "has_video": bool(row.item.video),
    }


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def palaces(request):
    counted = Palace.objects.annotate(
        stops=Count("mnemonics"),
        recorded=Count("mnemonics", filter=Q(mnemonics__item__audio__gt="")),
    ).order_by("order")  # Django drops the default order on counted queries.
    return Response(
        {
            "palaces": [
                {"slug": p.slug, "name": p.name, "subjects": p.subjects, "spine": p.spine, "stops": p.stops, "recorded": p.recorded}
                for p in counted
            ],
            "rules": list(HookRule.objects.values_list("text", flat=True)),
        }
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def palace_detail(request, slug):
    palace = get_object_or_404(Palace, slug=slug)
    return Response(
        {
            "slug": palace.slug,
            "name": palace.name,
            "subjects": palace.subjects,
            "spine": palace.spine,
            "walk": palace.walk,
            "route": palace.route,
            "landmarks": palace.landmarks,
            "stops": [_stop(row) for row in palace.mnemonics.select_related("item").order_by("station_order")],
        }
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def toggle_star(request, item_id):
    item = get_object_or_404(Item, id=item_id)
    voice = str(request.data.get("voice") or "original")[:40]
    style = str(request.data.get("style") or "pop")[:40]
    existing = Star.objects.filter(user=request.user, item=item).first()
    if existing:
        existing.delete()
        starred = False
    else:
        Star.objects.create(user=request.user, item=item, voice=voice, style=style)
        starred = True
    return Response({"starred": starred})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def library(request):
    tab = request.query_params.get("tab") or "all"
    qs = Item.objects.select_related("chapter__subject").order_by("-free_this_week", "title")
    if tab == "starred":
        ids = Star.objects.filter(user=request.user).values_list("item_id", flat=True)
        qs = qs.filter(id__in=ids)
    elif tab == "palace":
        qs = qs.filter(kind="palace")
    elif tab == "lesson":
        qs = qs.filter(kind="lesson")
    q = (request.query_params.get("q") or "").strip()
    if q:
        qs = qs.filter(title__icontains=q)
    return Response([item_card(i, request.user) for i in qs[:40]])


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def request_palace(request):
    note = (request.data.get("note") or "").strip()
    if len(note) < 3:
        return Response({"detail": "Describe the place you want."}, status=400)
    PalaceRequest.objects.create(user=request.user, note=note[:240])
    return Response({"detail": "Request saved. A reviewer will see it."})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def syllabus(request):
    """Subjects stored from the school notes folders for this class and board."""
    from types import SimpleNamespace

    from .queries import subjects_for_track

    track = SimpleNamespace(
        kind="school",
        class_name=request.query_params.get("class_name") or "",
        board=request.query_params.get("board") or "",
        stream=request.query_params.get("stream") or "",
        programme="",
    )
    return Response({"subjects": subjects_for_track(track)})
