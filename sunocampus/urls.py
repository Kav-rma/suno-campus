"""
Root URL configuration - the switchboard of the whole application.

When a request arrives, Django reads the path and walks down this list until a
pattern matches, then hands the request to that app's own urls.py.

    /                     -> landing page
    /accounts/...         -> authentication and user management
    /complaints/...       -> everything about complaints
    /dashboard/...        -> role dashboards, statistics, notifications
    /admin/               -> Django's built-in admin site
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from accounts.views import landing

urlpatterns = [
    path("", landing, name="landing"),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("complaints/", include("complaints.urls")),
    path("dashboard/", include("dashboard.urls")),
]

# During development Django itself serves uploaded files. In production a real
# web server (nginx/Apache) would do this instead.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

admin.site.site_header = "SunoCampus Administration"
admin.site.site_title = "SunoCampus"
admin.site.index_title = "System management"
