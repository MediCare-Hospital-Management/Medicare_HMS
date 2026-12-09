"""
WSGI config for medicare_hms project.
"""

import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'medicare_hms.settings')

application = get_wsgi_application()
