from django.urls import path

from . import views

urlpatterns = [
    path("request-otp/", views.request_otp),
    path("verify-otp/", views.verify_otp),
    path("me/", views.me),
    path("logout/", views.logout),
    path("track/", views.save_track),
    path("terms/", views.save_terms),
    path("plan/", views.choose_plan),
    path("consent/<str:token>/", views.accept_consent),
]
