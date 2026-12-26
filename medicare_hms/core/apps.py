"""Django application configuration for the MediCare HMS core app."""

# pylint: disable=import-error
from django.apps import AppConfig  # pyright: ignore[reportMissingModuleSource]


class CoreConfig(AppConfig):
    default_auto_field: str = 'django.db.models.BigAutoField'
    name = 'core'
    verbose_name = 'MediCare HMS Core'
