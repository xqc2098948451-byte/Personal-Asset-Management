"""Bounded credential failure counters; no credentials or business records."""

from django.db import models


class LoginAttempt(models.Model):
    dimension = models.CharField(max_length=7, choices=[("account", "Account"), ("ip", "Source IP")])
    identifier = models.CharField(max_length=64)
    failures = models.PositiveIntegerField(default=0)
    last_attempt_at = models.DateTimeField()
    cooldown_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["dimension", "identifier"], name="unique_login_bucket"),
        ]
        indexes = [models.Index(fields=["last_attempt_at"], name="login_attempt_retention")]
