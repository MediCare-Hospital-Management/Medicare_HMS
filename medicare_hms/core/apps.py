"""Application configuration for the MediCare HMS core app."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Registers the core app and its human-readable admin display name."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'core'
    verbose_name = 'MediCare HMS Core'
