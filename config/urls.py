from django.contrib import admin
from django.urls import include, path, re_path

from catalog.media import serve_media

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("accounts.urls")),
    path("api/", include("catalog.urls")),
    path("api/", include("studio.urls")),
]

# Study songs live in the repo. Serve them when debug is off, which is how Render runs.
urlpatterns += [
    re_path(r"^media/(?P<path>.*)$", serve_media),
]
