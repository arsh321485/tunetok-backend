from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserManager(BaseUserManager):
    def create_user(self, email, **extra):
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("two_factor_enabled", True)
        extra.setdefault("onboarding_complete", True)
        user = self.create_user(email, **extra)
        if password:
            user.set_password(password)
            user.save(update_fields=["password"])
        return user


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=80, blank=True)
    country = models.CharField(max_length=80, blank=True)
    age_band = models.CharField(max_length=20, blank=True)
    adult_on = models.DateField(null=True, blank=True)
    avatar = models.CharField(max_length=40, default="note")
    plan = models.CharField(max_length=20, default="free")
    step = models.CharField(max_length=20, default="where")
    totp_secret = models.CharField(max_length=64, blank=True)
    two_factor_enabled = models.BooleanField(default=False)
    onboarding_complete = models.BooleanField(default=False)
    parent_consent_ok = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()

    def __str__(self):
        return self.email


class EmailCode(models.Model):
    email = models.EmailField(db_index=True)
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class LoginChallenge(models.Model):
    email = models.EmailField(db_index=True)
    token = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()


class ParentConsent(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="consents")
    parent_email = models.EmailField()
    token = models.CharField(max_length=64, unique=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Track(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="tracks")
    kind = models.CharField(max_length=20)
    class_name = models.CharField(max_length=20, blank=True)
    board = models.CharField(max_length=80, blank=True)
    stream = models.CharField(max_length=40, blank=True)
    programme = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=20, default="active")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def label(self):
        if self.kind == "school":
            bits = [f"Class {self.class_name}" if self.class_name else "School", self.board]
            if self.stream:
                bits.append(self.stream)
            return " · ".join(b for b in bits if b)
        return self.programme or self.kind


class TermDate(models.Model):
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="terms")
    name = models.CharField(max_length=40)
    starts_on = models.DateField(null=True, blank=True)
    exam_on = models.DateField(null=True, blank=True)
