import secrets
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import EmailCode, ParentConsent, TermDate, Track
from .services import (
    add_years,
    adult_age,
    age_on,
    code_matches,
    consent_required,
    hash_code,
    new_code,
    send_email,
    send_login_code,
)

User = get_user_model()


def user_payload(user):
    track = user.tracks.filter(status="active").first()
    from catalog.queries import subjects_for_track

    subjects = subjects_for_track(track) if track else []
    return {
        "email": user.email,
        "name": user.name,
        "country": user.country,
        "avatar": user.avatar,
        "age_band": user.age_band,
        "plan": user.plan,
        "step": user.step,
        "two_factor_enabled": user.two_factor_enabled,
        "onboarding_complete": user.onboarding_complete,
        "parent_consent_ok": user.parent_consent_ok,
        "songify_used": _songify_used(user),
        "songify_limit": 30,
        "track": None
        if not track
        else {
            "id": track.id,
            "kind": track.kind,
            "label": track.label,
            "class_name": track.class_name,
            "board": track.board,
            "stream": track.stream,
            "programme": track.programme,
            "subjects": subjects,
            "terms": [
                {"name": t.name, "starts_on": t.starts_on, "exam_on": t.exam_on}
                for t in track.terms.all()
            ],
        },
        "past_tracks": [
            {"id": t.id, "label": t.label, "status": t.status}
            for t in user.tracks.all()[:8]
        ],
    }


def _songify_used(user):
    from studio.models import SongifySong

    start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return SongifySong.objects.filter(user=user, created_at__gte=start).count()


def _date(value):
    if not value:
        return None
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError:
        return None


def issue_token(user):
    token, _ = Token.objects.get_or_create(user=user)
    return token.key


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def request_otp(request):
    email = (request.data.get("email") or "").strip().lower()
    accepted = bool(request.data.get("accepted_terms"))
    if "@" not in email or "." not in email.split("@")[-1]:
        return Response({"detail": "Enter a valid email address."}, status=400)
    if not accepted:
        return Response({"detail": "Agree to the Terms and Privacy Notice to continue."}, status=400)
    recent = EmailCode.objects.filter(email=email, created_at__gte=timezone.now() - timedelta(seconds=30)).exists()
    if recent:
        return Response({"detail": "Wait a few seconds before asking for another code."}, status=429)
    code = new_code()
    EmailCode.objects.filter(email=email).delete()
    EmailCode.objects.create(email=email, code_hash=hash_code(code), expires_at=timezone.now() + timedelta(minutes=10))
    sent = send_login_code(email, code)
    payload = {"detail": "Code sent." if sent else "Code created.", "sent": sent, "email": email}
    if settings.DEBUG and not sent:
        payload["dev_code"] = code
    return Response(payload)


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def verify_otp(request):
    email = (request.data.get("email") or "").strip().lower()
    code = (request.data.get("code") or "").strip()
    row = EmailCode.objects.filter(email=email).order_by("-created_at").first()
    if not row or row.expires_at < timezone.now():
        return Response({"detail": "That code has expired. Send a new one."}, status=400)
    if row.attempts >= 5:
        return Response({"detail": "Too many attempts. Send a new code."}, status=400)
    if not code_matches(code, row.code_hash):
        row.attempts += 1
        row.save(update_fields=["attempts"])
        return Response({"detail": "That code does not match."}, status=400)
    row.delete()
    user = User.objects.filter(email=email).first()
    created = False
    if not user:
        user = User.objects.create_user(email=email, step="where", parent_consent_ok=True)
        created = True
    if user.step == "2fa":
        user.step = "where"
        user.save(update_fields=["step"])
    return Response({"token": issue_token(user), "user": user_payload(user), "created": created})


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def me(request):
    user = request.user
    if request.method == "GET":
        return Response(user_payload(user))
    name = (request.data.get("name") or "").strip()
    country = (request.data.get("country") or user.country or "").strip()
    avatar = (request.data.get("avatar") or user.avatar or "note").strip()[:40]
    dob = request.data.get("dob") or ""
    parent_email = (request.data.get("parent_email") or "").strip().lower()
    if name:
        user.name = name[:80]
    user.country = country[:80]
    user.avatar = avatar
    if dob:
        try:
            year, month, day = [int(p) for p in dob.split("-")]
            born = timezone.datetime(year, month, day).date()
        except (ValueError, TypeError):
            return Response({"detail": "Enter a real date of birth."}, status=400)
        years = age_on(born)
        if years < 13 or years > 100:
            return Response(
                {"detail": "You need to be 13 or older to use TuneTok (16 in some countries)."},
                status=400,
            )
        user.age_band = "18+" if years >= 18 else ("16-17" if years >= 16 else "13-15")
        user.adult_on = add_years(born, adult_age(country or "United States"))
        needs_parent = consent_required(country, years)
        if needs_parent:
            if "@" not in parent_email:
                return Response({"detail": "A parent email is required before this account can open."}, status=400)
            user.parent_consent_ok = False
            token = secrets.token_urlsafe(32)
            ParentConsent.objects.filter(user=user, accepted_at__isnull=True).delete()
            ParentConsent.objects.create(user=user, parent_email=parent_email, token=token)
            link = f"{settings.APP_PUBLIC_URL}/consent/{token}"
            sent = send_email(
                parent_email,
                "Confirm a TuneTok account",
                f"{user.name or 'Your child'} asked to open a TuneTok account. "
                f"Open this link to confirm: {link}",
            )
            user.step = "about"
            user.save()
            payload = user_payload(user)
            payload["consent_sent"] = sent
            if settings.DEBUG and not sent:
                payload["consent_url"] = link
            return Response(payload)
        user.parent_consent_ok = True
    if user.name and user.country and user.age_band and user.step in {"about", "where", "terms", "track"}:
        user.step = "plan"
    user.save()
    return Response(user_payload(user))


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def accept_consent(request, token):
    row = ParentConsent.objects.filter(token=token).select_related("user").first()
    if not row:
        return Response({"detail": "This confirmation link is not valid."}, status=404)
    row.accepted_at = timezone.now()
    row.save(update_fields=["accepted_at"])
    row.user.parent_consent_ok = True
    if row.user.step == "about":
        row.user.step = "plan"
    row.user.save(update_fields=["parent_consent_ok", "step"])
    return Response({"detail": "Confirmed. The student can continue in TuneTok."})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def save_track(request):
    user = request.user
    kind = request.data.get("kind") or "school"
    if kind not in {"school", "exam", "college", "postgraduate"}:
        return Response({"detail": "Pick a track type."}, status=400)
    previous = user.tracks.filter(status="active").first()
    reactivating = request.data.get("reactivate_id")
    if reactivating:
        track = user.tracks.filter(id=reactivating).first()
        if not track:
            return Response({"detail": "That track was not found."}, status=404)
        user.tracks.filter(status="active").exclude(id=track.id).update(status="archived")
        track.status = "active"
        track.save(update_fields=["status"])
    else:
        if previous and user.onboarding_complete and previous.created_at > timezone.now() - timedelta(days=30):
            return Response(
                {"detail": "You can switch tracks once every 30 days. Switching back to a past track is free."},
                status=400,
            )
        if previous:
            previous.status = "archived"
            previous.save(update_fields=["status"])
        track = Track.objects.create(
            user=user,
            kind=kind,
            class_name=str(request.data.get("class_name") or "")[:20],
            board=str(request.data.get("board") or "")[:80],
            stream=str(request.data.get("stream") or "")[:40],
            programme=str(request.data.get("programme") or "")[:80],
        )
    if user.step in {"where", "2fa"}:
        user.step = "terms"
        user.save(update_fields=["step"])
    return Response(user_payload(user))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def save_terms(request):
    track = request.user.tracks.filter(status="active").first()
    if not track:
        return Response({"detail": "Choose a track first."}, status=400)
    track.terms.all().delete()
    terms = request.data.get("terms") or []
    if not isinstance(terms, list) or not terms:
        return Response({"detail": "Add at least one term or exam date."}, status=400)
    for item in terms[:6]:
        TermDate.objects.create(
            track=track,
            name=str(item.get("name") or "Term")[:40],
            starts_on=_date(item.get("starts_on")),
            exam_on=_date(item.get("exam_on")),
        )
    if request.user.step == "terms":
        request.user.step = "about"
        request.user.save(update_fields=["step"])
    return Response(user_payload(request.user))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def choose_plan(request):
    plan = request.data.get("plan") or "free"
    if plan not in {"free", "basic", "premium"}:
        return Response({"detail": "Pick Basic, Premium, or free samples."}, status=400)
    if not request.user.parent_consent_ok:
        return Response({"detail": "A parent still needs to confirm this account."}, status=403)
    request.user.plan = plan
    request.user.onboarding_complete = True
    request.user.step = "done"
    request.user.save(update_fields=["plan", "onboarding_complete", "step"])
    return Response(user_payload(request.user))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout(request):
    Token.objects.filter(user=request.user).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
