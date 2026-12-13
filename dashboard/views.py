"""
Dashboards: the first screen each role sees after logging in.

The same URL (/dashboard/) serves all three roles - `home` looks at the user's
role and delegates to the right builder. This is nicer than three separate URLs
because the user never has to remember which one is theirs.
"""

from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Q
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import admin_required
from accounts.models import Department, User
from complaints.models import Category, Complaint, Feedback, Notification

OPEN_STATUSES = ["NEW", "ASSIGNED", "IN_PROGRESS"]


@login_required
def home(request):
    """Send each role to its own dashboard."""
    if request.user.is_admin:
        return _admin_dashboard(request)
    if request.user.is_staff_member:
        return _staff_dashboard(request)
    return _student_dashboard(request)


# ---------------------------------------------------------------------------
# Student
# ---------------------------------------------------------------------------

def _student_dashboard(request):
    complaints = Complaint.objects.filter(student=request.user)

    # One query that counts every status at once, instead of one query per
    # status. `Count` with a filter is the SQL COUNT(CASE WHEN ...) pattern.
    stats = complaints.aggregate(
        total=Count("id"),
        open=Count("id", filter=Q(status__in=OPEN_STATUSES)),
        resolved=Count("id", filter=Q(status="RESOLVED")),
        closed=Count("id", filter=Q(status="CLOSED")),
    )

    return render(request, "dashboard/student.html", {
        "stats": stats,
        "recent": complaints.select_related("category", "assigned_to")[:5],
        "awaiting_feedback": complaints.filter(
            status="RESOLVED", feedback__isnull=True
        ).select_related("category")[:5],
        "categories": Category.objects.filter(is_active=True)[:8],
    })


# ---------------------------------------------------------------------------
# Staff
# ---------------------------------------------------------------------------

def _staff_dashboard(request):
    assigned = Complaint.objects.filter(assigned_to=request.user)
    department = request.user.department

    stats = assigned.aggregate(
        total=Count("id"),
        open=Count("id", filter=Q(status__in=OPEN_STATUSES)),
        in_progress=Count("id", filter=Q(status="IN_PROGRESS")),
        resolved=Count("id", filter=Q(status__in=["RESOLVED", "CLOSED"])),
    )

    unassigned_count = 0
    if department:
        unassigned_count = Complaint.objects.filter(
            assigned_to__isnull=True, status="NEW", category__department=department
        ).count()

    # Average satisfaction on this staff member's finished work.
    rating = Feedback.objects.filter(
        complaint__assigned_to=request.user
    ).aggregate(avg=Avg("rating"), n=Count("id"))

    priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    urgent = sorted(
        assigned.filter(status__in=OPEN_STATUSES).select_related("category", "student"),
        key=lambda c: (priority_order.get(c.priority, 9), c.created_at),
    )[:6]

    return render(request, "dashboard/staff.html", {
        "stats": stats,
        "unassigned_count": unassigned_count,
        "department": department,
        "urgent": urgent,
        "avg_rating": round(rating["avg"], 1) if rating["avg"] else None,
        "rating_count": rating["n"],
    })


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------

@admin_required
def _admin_dashboard(request):
    complaints = Complaint.objects.all()

    stats = complaints.aggregate(
        total=Count("id"),
        new=Count("id", filter=Q(status="NEW")),
        assigned=Count("id", filter=Q(status="ASSIGNED")),
        in_progress=Count("id", filter=Q(status="IN_PROGRESS")),
        resolved=Count("id", filter=Q(status="RESOLVED")),
        closed=Count("id", filter=Q(status="CLOSED")),
        rejected=Count("id", filter=Q(status="REJECTED")),
        cancelled=Count("id", filter=Q(status="CANCELLED")),
        critical_open=Count(
            "id", filter=Q(priority="CRITICAL", status__in=OPEN_STATUSES)
        ),
        unassigned=Count("id", filter=Q(assigned_to__isnull=True, status="NEW")),
    )

    week_ago = timezone.now() - timedelta(days=7)
    stats["this_week"] = complaints.filter(created_at__gte=week_ago).count()

    by_category = (
        complaints.values("category__name")
        .annotate(n=Count("id"))
        .order_by("-n")[:8]
    )
    by_department = (
        complaints.values("category__department__name")
        .annotate(
            n=Count("id"),
            open=Count("id", filter=Q(status__in=OPEN_STATUSES)),
        )
        .order_by("-n")
    )

    avg_rating = Feedback.objects.aggregate(avg=Avg("rating"))["avg"]

    # Average resolution time, computed in Python for clarity. On a much larger
    # dataset this would be done in SQL instead.
    resolved = complaints.filter(resolved_at__isnull=False).only(
        "created_at", "resolved_at"
    )[:500]
    hours = [
        (c.resolved_at - c.created_at).total_seconds() / 3600 for c in resolved
    ]
    avg_hours = round(sum(hours) / len(hours), 1) if hours else None

    return render(request, "dashboard/admin.html", {
        "stats": stats,
        "by_category": by_category,
        "by_department": by_department,
        "recent": complaints.select_related("category", "student", "assigned_to")[:8],
        "needs_attention": complaints.filter(
            assigned_to__isnull=True, status="NEW"
        ).select_related("category", "student")[:6],
        "avg_rating": round(avg_rating, 1) if avg_rating else None,
        "avg_hours": avg_hours,
        "user_counts": {
            "students": User.objects.filter(role="STUDENT", is_active=True).count(),
            "staff": User.objects.filter(role="STAFF", is_active=True).count(),
            "departments": Department.objects.filter(is_active=True).count(),
            "categories": Category.objects.filter(is_active=True).count(),
        },
    })


# ---------------------------------------------------------------------------
# AJAX / JSON endpoints
# ---------------------------------------------------------------------------

@login_required
@require_GET
def stats_api(request):
    """
    Live dashboard numbers as JSON.

    The dashboard page fetches this every 30 seconds and rewrites the counters
    in place, so the figures stay current without a page reload. Each role gets
    only the numbers it is entitled to see.
    """
    user = request.user

    if user.is_admin:
        queryset = Complaint.objects.all()
    elif user.is_staff_member:
        queryset = Complaint.objects.filter(assigned_to=user)
    else:
        queryset = Complaint.objects.filter(student=user)

    data = queryset.aggregate(
        total=Count("id"),
        new=Count("id", filter=Q(status="NEW")),
        assigned=Count("id", filter=Q(status="ASSIGNED")),
        in_progress=Count("id", filter=Q(status="IN_PROGRESS")),
        resolved=Count("id", filter=Q(status="RESOLVED")),
        closed=Count("id", filter=Q(status="CLOSED")),
        rejected=Count("id", filter=Q(status="REJECTED")),
        cancelled=Count("id", filter=Q(status="CANCELLED")),
        open=Count("id", filter=Q(status__in=OPEN_STATUSES)),
    )
    if user.is_admin:
        data["unassigned"] = queryset.filter(
            assigned_to__isnull=True, status="NEW"
        ).count()

    # A breakdown the chart on the dashboard can draw directly.
    data["chart"] = [
        {"label": label, "value": data.get(key, 0),
         "colour": Complaint.STATUS_COLOURS.get(code, "secondary")}
        for key, code, label in [
            ("new", "NEW", "New"),
            ("assigned", "ASSIGNED", "Assigned"),
            ("in_progress", "IN_PROGRESS", "In Progress"),
            ("resolved", "RESOLVED", "Resolved"),
            ("closed", "CLOSED", "Closed"),
        ]
    ]
    data["generated_at"] = timezone.localtime().strftime("%H:%M:%S")
    return JsonResponse(data)


@login_required
@require_GET
def notifications_api(request):
    """Unread notifications for the bell icon in the navbar."""
    queryset = request.user.notifications.select_related("complaint")[:15]
    return JsonResponse({
        "unread": request.user.notifications.filter(is_read=False).count(),
        "results": [
            {
                "id": n.id,
                "message": n.message,
                "is_read": n.is_read,
                "url": n.complaint.get_absolute_url() if n.complaint_id else "",
                "when": timezone.localtime(n.created_at).strftime("%d %b, %H:%M"),
            }
            for n in queryset
        ],
    })


@login_required
@require_POST
def notifications_read_api(request):
    """Mark notifications as read (all of them, or one by id)."""
    notification_id = request.POST.get("id")
    queryset = request.user.notifications.filter(is_read=False)
    if notification_id:
        queryset = queryset.filter(pk=notification_id)
    updated = queryset.update(is_read=True)
    return JsonResponse({"ok": True, "updated": updated})


@login_required
def notification_list(request):
    """A full page of notifications, for when the dropdown is not enough."""
    notifications = request.user.notifications.select_related("complaint")[:100]
    return render(request, "dashboard/notifications.html", {
        "notifications": notifications,
    })
