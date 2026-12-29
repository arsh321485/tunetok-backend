from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health),
    path("syllabus/", views.syllabus),
    path("samples/", views.samples),
    path("home/", views.home),
    path("subjects/<slug:slug>/", views.subject_detail),
    path("chapters/<int:chapter_id>/", views.chapter_detail),
    path("items/<int:item_id>/", views.item_detail),
    path("items/<int:item_id>/star/", views.toggle_star),
    path("library/", views.library),
    path("palaces/", views.palaces),
    path("palaces/request/", views.request_palace),
    path("palaces/<slug:slug>/", views.palace_detail),
]
