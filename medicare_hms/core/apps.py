<<<<<<< HEAD
"""Django application configuration for the MediCare HMS core app."""

# pylint: disable=import-error
from django.apps import AppConfig  # pyright: ignore[reportMissingModuleSource]


class CoreConfig(AppConfig):
    default_auto_field: str = 'django.db.models.BigAutoField'
=======
"""Application configuration for the MediCare HMS core app."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Registers the core app and its human-readable admin display name."""
    default_auto_field = 'django.db.models.BigAutoField'
>>>>>>> origin/develop
    name = 'core'
    verbose_name = 'MediCare HMS Core'
