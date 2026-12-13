"""URLs for dashboards, statistics and notifications."""

from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    path("notifications/", views.notification_list, name="notifications"),

    # AJAX / JSON
    path("api/stats/", views.stats_api, name="api_stats"),
    path("api/notifications/", views.notifications_api, name="api_notifications"),
    path("api/notifications/read/", views.notifications_read_api, name="api_notifications_read"),
]
