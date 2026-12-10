import os


def absolute_media_url(request, file_field):
    """Full https address for a media file, so the Vercel site can play Render audio."""
    if not file_field:
        return ""
    path = file_field.url
    if not path.startswith("/"):
        path = f"/{path}"
    public = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    if public:
        return f"{public}{path}"
    return request.build_absolute_uri(path)
