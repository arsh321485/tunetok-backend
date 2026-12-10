from django.urls import path

from . import views

urlpatterns = [
    path("songify/", views.songify),
    path("songify/<int:song_id>/sync/", views.song_vtt),
    path("items/<int:item_id>/variant/", views.render_variant),
    path("questions/", views.questions),
    path("draw/", views.draw),
]
