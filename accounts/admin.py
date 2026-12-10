from django.contrib import admin

from .models import EmailCode, ParentConsent, Track, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    ordering = ["email"]
    list_display = ["email", "name", "plan", "two_factor_enabled", "onboarding_complete"]
    search_fields = ["email", "name"]


admin.site.register(Track)
admin.site.register(ParentConsent)
admin.site.register(EmailCode)
