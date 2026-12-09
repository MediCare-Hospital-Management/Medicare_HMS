"""
ASGI config for medicare_hms project.
"""

import os
from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'medicare_hms.settings')

application = get_asgi_application()
