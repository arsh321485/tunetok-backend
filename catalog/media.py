import os
import re
from pathlib import Path

from django.conf import settings
from django.http import HttpResponse
from django.utils._os import safe_join
from django.views.static import serve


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


def serve_media(request, path):
    """Django's file view plus byte ranges. Without them a browser cannot skip inside a track."""
    response = serve(request, path, document_root=settings.MEDIA_ROOT)
    if response.status_code != 200:
        return response
    response["Accept-Ranges"] = "bytes"
    size = int(response["Content-Length"])
    wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", ""))
    if not wanted or wanted.group(0) == "bytes=-":
        return response
    first, last = wanted.groups()
    start = int(first) if first else max(0, size - int(last))
    end = min(int(last), size - 1) if first and last else size - 1
    name = Path(safe_join(settings.MEDIA_ROOT, path))
    kind = response["Content-Type"]
    response.close()
    if start > end or start >= size:
        return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
    with name.open("rb") as handle:
        handle.seek(start)
        body = handle.read(end - start + 1)
    return HttpResponse(
        body, status=206, content_type=kind,
        headers={"Content-Range": f"bytes {start}-{end}/{size}", "Accept-Ranges": "bytes"},
    )
