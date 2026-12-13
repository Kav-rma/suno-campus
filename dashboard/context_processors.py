"""
A context processor injects variables into EVERY template automatically.

Without this, we would have to remember to pass the unread-notification count
from every single view, because the navbar (which shows the bell badge) appears
on every page.
"""


def notification_context(request):
    if not request.user.is_authenticated:
        return {}
    return {
        "unread_notifications": request.user.notifications.filter(
            is_read=False
        ).count()
    }
