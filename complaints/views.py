"""
Views for creating, listing, viewing and updating complaints.

Two kinds of view live here:

1. Normal page views  - return rendered HTML (a full page reload).
2. AJAX/JSON views    - return JSON, so JavaScript can update part of the page
                        without a reload. These are the ones whose names end in
                        `_api`.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import (
    admin_required,
    require_complaint_access,
    role_required,
    staff_required,
    student_required,
)
from accounts.models import User

from . import services
from .forms import ComplaintFilterForm, ComplaintForm, FeedbackForm, StaffUpdateForm
from .models import Category, Complaint

PAGE_SIZE = 10


def _apply_filters(queryset, params):
    """
    Shared filtering used by every complaint list and by the AJAX endpoint.

    Keeping it in one function means the AJAX results can never disagree with
    the results of a normal page load.
    """
    query = (params.get("q") or "").strip()
    status = params.get("status") or ""
    priority = params.get("priority") or ""
    category = params.get("category") or ""

    if query:
        queryset = queryset.filter(
            Q(reference__icontains=query)
            | Q(title__icontains=query)
            | Q(location__icontains=query)
            | Q(description__icontains=query)
        )
    if status:
        queryset = queryset.filter(status=status)
    if priority:
        queryset = queryset.filter(priority=priority)
    if category:
        queryset = queryset.filter(category_id=category)
    return queryset


def _serialise(complaint):
    """Turn one Complaint object into a plain dict ready to become JSON."""
    return {
        "id": complaint.id,
        "reference": complaint.reference,
        "title": complaint.title,
        "location": complaint.location,
        "category": complaint.category.name,
        "status": complaint.status,
        "status_label": complaint.get_status_display(),
        "status_colour": complaint.status_colour,
        "priority": complaint.priority,
        "priority_label": complaint.get_priority_display(),
        "priority_colour": complaint.priority_colour,
        "student": complaint.student.display_name,
        "assigned_to": complaint.assigned_to.display_name if complaint.assigned_to else None,
        "created_at": timezone.localtime(complaint.created_at).strftime("%d %b %Y, %H:%M"),
        "url": complaint.get_absolute_url(),
    }


# ---------------------------------------------------------------------------
# Student views
# ---------------------------------------------------------------------------

@student_required
def create(request):
    """
    Submit a new complaint.

    The classic Django form pattern:
        GET  -> show an empty form
        POST -> validate; if valid save and redirect, otherwise redisplay
                the form with the errors attached.

    We redirect after a successful POST (the Post/Redirect/Get pattern) so that
    refreshing the page does not submit the complaint twice.
    """
    if request.method == "POST":
        # request.FILES is needed as well as request.POST because of the image.
        form = ComplaintForm(request.POST, request.FILES)
        if form.is_valid():
            complaint = services.create_complaint(
                student=request.user,
                form_instance=form.save(commit=False),
            )
            messages.success(
                request,
                f"Complaint submitted. Your tracking reference is "
                f"{complaint.reference}.",
            )
            return redirect("complaints:detail", pk=complaint.pk)
        messages.error(request, "Please correct the errors below.")
    else:
        form = ComplaintForm()

    return render(request, "complaints/create.html", {
        "form": form,
        "categories": Category.objects.filter(is_active=True).select_related("department"),
    })


@student_required
def my_complaints(request):
    """The student's own complaints, filtered and paginated."""
    queryset = (
        Complaint.objects.filter(student=request.user)
        .select_related("category", "assigned_to")
    )
    queryset = _apply_filters(queryset, request.GET)

    page = Paginator(queryset, PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request, "complaints/my_complaints.html", {
        "page_obj": page,
        "filter_form": ComplaintFilterForm(request.GET or None),
        "total": queryset.count(),
        "scope": "student",
    })


@student_required
@require_POST
def cancel(request, pk):
    """Withdraw a complaint - only allowed while nobody has started work."""
    complaint = get_object_or_404(Complaint, pk=pk, student=request.user)
    if not complaint.is_cancellable:
        messages.error(
            request,
            "This complaint can no longer be cancelled because work has begun.",
        )
        return redirect("complaints:detail", pk=pk)

    services.change_status(
        complaint,
        new_status=Complaint.Status.CANCELLED,
        actor=request.user,
        note="Withdrawn by the student.",
    )
    messages.info(request, f"Complaint {complaint.reference} has been cancelled.")
    return redirect("complaints:my_complaints")


@student_required
def give_feedback(request, pk):
    """Rate a resolved complaint. Submitting feedback also CLOSES it."""
    complaint = get_object_or_404(Complaint, pk=pk, student=request.user)

    if complaint.status != Complaint.Status.RESOLVED:
        messages.error(request, "You can only give feedback on a resolved complaint.")
        return redirect("complaints:detail", pk=pk)
    if hasattr(complaint, "feedback"):
        messages.info(request, "You have already given feedback on this complaint.")
        return redirect("complaints:detail", pk=pk)

    if request.method == "POST":
        form = FeedbackForm(request.POST)
        if form.is_valid():
            feedback = form.save(commit=False)
            feedback.complaint = complaint
            feedback.save()
            services.change_status(
                complaint,
                new_status=Complaint.Status.CLOSED,
                actor=request.user,
                note=f"Closed by the student with a rating of {feedback.rating}/5.",
            )
            messages.success(request, "Thank you for your feedback.")
            return redirect("complaints:detail", pk=pk)
        messages.error(request, "Please correct the errors below.")
    else:
        form = FeedbackForm()

    return render(request, "complaints/feedback.html", {
        "form": form, "complaint": complaint,
    })


@student_required
@require_POST
def reopen(request, pk):
    """
    Reopen a complaint the student does not consider fixed.

    This is the second half of the feedback loop: without it, "RESOLVED" would
    mean only "staff say it is done", with no way for the student to disagree.
    """
    complaint = get_object_or_404(Complaint, pk=pk, student=request.user)
    reason = (request.POST.get("reason") or "").strip()

    if complaint.status != Complaint.Status.RESOLVED:
        messages.error(request, "Only a resolved complaint can be reopened.")
        return redirect("complaints:detail", pk=pk)
    if len(reason) < 10:
        messages.error(request, "Please explain why the problem is not solved.")
        return redirect("complaints:detail", pk=pk)

    services.change_status(
        complaint,
        new_status=Complaint.Status.IN_PROGRESS,
        actor=request.user,
        note=f"Reopened by the student: {reason}",
    )
    messages.warning(request, f"Complaint {complaint.reference} has been reopened.")
    return redirect("complaints:detail", pk=pk)


# ---------------------------------------------------------------------------
# Shared detail view
# ---------------------------------------------------------------------------

@login_required
def detail(request, pk):
    """
    One complaint in full, with its timeline.

    Every role uses this same page; what differs is which action panel appears,
    and access is decided by require_complaint_access() rather than by the URL.
    """
    complaint = get_object_or_404(
        Complaint.objects.select_related(
            "category", "category__department", "student", "assigned_to"
        ).prefetch_related("history__changed_by"),
        pk=pk,
    )
    require_complaint_access(request.user, complaint)

    staff_form = None
    if request.user.is_staff_member and complaint.assigned_to_id == request.user.id:
        staff_form = StaffUpdateForm(complaint=complaint)

    assignable_staff = []
    if request.user.is_admin:
        assignable_staff = (
            User.objects.filter(
                role=User.Role.STAFF,
                is_active=True,
                staff_profile__department=complaint.category.department,
            )
            .select_related("staff_profile")
        )

    return render(request, "complaints/detail.html", {
        "complaint": complaint,
        "history": complaint.history.all(),
        "staff_form": staff_form,
        "assignable_staff": assignable_staff,
        "priorities": Complaint.Priority.choices,
    })


# ---------------------------------------------------------------------------
# Staff views
# ---------------------------------------------------------------------------

@staff_required
def staff_queue(request):
    """
    A staff member's work queue: everything assigned to them, ordered so the
    most urgent unfinished work is at the top.
    """
    queryset = (
        Complaint.objects.filter(assigned_to=request.user)
        .select_related("category", "student")
    )
    queryset = _apply_filters(queryset, request.GET)

    # Sort by priority first, then oldest first, so nothing is forgotten.
    priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    complaints = sorted(
        queryset,
        key=lambda c: (
            not c.is_open,                       # open items first
            priority_order.get(c.priority, 9),
            c.created_at,
        ),
    )

    page = Paginator(complaints, PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request, "complaints/staff_queue.html", {
        "page_obj": page,
        "filter_form": ComplaintFilterForm(request.GET or None),
        "total": len(complaints),
        "scope": "staff",
    })


@staff_required
def staff_unassigned(request):
    """
    Unassigned complaints in this staff member's own department, so they can
    pick up work without waiting for an admin.
    """
    department = request.user.department
    queryset = Complaint.objects.none()
    if department:
        queryset = (
            Complaint.objects.filter(
                assigned_to__isnull=True,
                status=Complaint.Status.NEW,
                category__department=department,
            )
            .select_related("category", "student")
        )
    page = Paginator(queryset, PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request, "complaints/staff_unassigned.html", {
        "page_obj": page, "department": department,
    })


@staff_required
@require_POST
def staff_claim(request, pk):
    """Staff assigns an unclaimed complaint in their department to themselves."""
    complaint = get_object_or_404(Complaint, pk=pk)
    department = request.user.department

    if (
        complaint.assigned_to_id is not None
        or department is None
        or complaint.category.department_id != department.id
    ):
        messages.error(request, "This complaint is not available to claim.")
        return redirect("complaints:staff_unassigned")

    services.assign_complaint(
        complaint,
        staff_user=request.user,
        actor=request.user,
        note=f"Claimed by {request.user.display_name}.",
    )
    messages.success(request, f"You have claimed {complaint.reference}.")
    return redirect("complaints:detail", pk=pk)


@staff_required
@require_POST
def staff_update(request, pk):
    """Staff moves an assigned complaint to its next state."""
    complaint = get_object_or_404(Complaint, pk=pk, assigned_to=request.user)
    form = StaffUpdateForm(request.POST, complaint=complaint)

    if not form.is_valid():
        for error in form.errors.values():
            messages.error(request, error.as_text())
        return redirect("complaints:detail", pk=pk)

    try:
        services.change_status(
            complaint,
            new_status=form.cleaned_data["new_status"],
            actor=request.user,
            note=form.cleaned_data["note"],
        )
        messages.success(
            request, f"{complaint.reference} is now {complaint.get_status_display()}."
        )
    except services.TransitionError as exc:
        messages.error(request, str(exc))

    return redirect("complaints:detail", pk=pk)


# ---------------------------------------------------------------------------
# Admin views
# ---------------------------------------------------------------------------

@admin_required
def all_complaints(request):
    """Every complaint in the system."""
    queryset = Complaint.objects.select_related("category", "student", "assigned_to")
    queryset = _apply_filters(queryset, request.GET)

    unassigned = request.GET.get("unassigned")
    if unassigned == "1":
        queryset = queryset.filter(assigned_to__isnull=True)

    page = Paginator(queryset, PAGE_SIZE).get_page(request.GET.get("page"))
    return render(request, "complaints/all_complaints.html", {
        "page_obj": page,
        "filter_form": ComplaintFilterForm(request.GET or None),
        "total": queryset.count(),
        "unassigned": unassigned,
        "scope": "admin",
    })


@admin_required
@require_POST
def admin_reject(request, pk):
    """Admin rejects a complaint that should not be worked on."""
    complaint = get_object_or_404(Complaint, pk=pk)
    reason = (request.POST.get("reason") or "").strip()
    if len(reason) < 10:
        messages.error(request, "Please give a reason of at least 10 characters.")
        return redirect("complaints:detail", pk=pk)
    try:
        services.change_status(
            complaint,
            new_status=Complaint.Status.REJECTED,
            actor=request.user,
            note=f"Rejected: {reason}",
        )
        messages.success(request, f"{complaint.reference} has been rejected.")
    except services.TransitionError as exc:
        messages.error(request, str(exc))
    return redirect("complaints:detail", pk=pk)


# ---------------------------------------------------------------------------
# Category management (admin)
# ---------------------------------------------------------------------------

@admin_required
def category_list(request):
    from django import forms as djforms

    class CategoryForm(djforms.ModelForm):
        class Meta:
            model = Category
            fields = ["name", "department", "description", "icon",
                      "default_priority", "is_active"]
            widgets = {
                "name": djforms.TextInput(attrs={"class": "form-control"}),
                "department": djforms.Select(attrs={"class": "form-select"}),
                "description": djforms.Textarea(attrs={"class": "form-control", "rows": 2}),
                "icon": djforms.TextInput(attrs={"class": "form-control"}),
                "default_priority": djforms.Select(attrs={"class": "form-select"}),
                "is_active": djforms.CheckboxInput(attrs={"class": "form-check-input"}),
            }

    if request.method == "POST":
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Category added.")
            return redirect("complaints:category_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = CategoryForm()

    return render(request, "complaints/category_list.html", {
        "categories": Category.objects.select_related("department"),
        "form": form,
    })


@admin_required
@require_POST
def category_toggle(request, pk):
    category = get_object_or_404(Category, pk=pk)
    category.is_active = not category.is_active
    category.save(update_fields=["is_active"])
    messages.success(
        request,
        f"{category.name} is now {'active' if category.is_active else 'inactive'}.",
    )
    return redirect("complaints:category_list")


# ---------------------------------------------------------------------------
# AJAX / JSON endpoints
# ---------------------------------------------------------------------------
# These return JSON instead of HTML. The browser calls them with fetch() and
# updates part of the page, so the user never sees a full reload.

@login_required
@require_GET
def complaints_api(request):
    """
    Return the current user's visible complaints as JSON, honouring the same
    filters as the HTML pages. Used for live filtering in the list views.
    """
    user = request.user
    if user.is_admin:
        queryset = Complaint.objects.all()
    elif user.is_staff_member:
        queryset = Complaint.objects.filter(assigned_to=user)
    else:
        queryset = Complaint.objects.filter(student=user)

    queryset = _apply_filters(
        queryset.select_related("category", "student", "assigned_to"),
        request.GET,
    )[:100]

    return JsonResponse({
        "count": len(queryset),
        "results": [_serialise(c) for c in queryset],
    })


@login_required
@require_GET
def complaint_status_api(request, pk):
    """
    Return one complaint's live status. The detail page polls this so a student
    watching the page sees a status change without pressing refresh.
    """
    complaint = get_object_or_404(Complaint, pk=pk)
    require_complaint_access(request.user, complaint)
    return JsonResponse({
        "status": complaint.status,
        "status_label": complaint.get_status_display(),
        "status_colour": complaint.status_colour,
        "priority": complaint.priority,
        "priority_label": complaint.get_priority_display(),
        "priority_colour": complaint.priority_colour,
        "assigned_to": complaint.assigned_to.display_name if complaint.assigned_to else None,
        "progress": complaint.progress_percent,
        "history_count": complaint.history.count(),
        "updated_at": timezone.localtime(complaint.updated_at).strftime("%d %b %Y, %H:%M"),
    })


@role_required("ADMIN")
@require_POST
def assign_api(request, pk):
    """
    AJAX endpoint: assign a complaint to a staff member.

    Returns JSON so the admin can assign straight from the list page without
    leaving it. Django's CSRF middleware still applies - the JavaScript must
    send the X-CSRFToken header.
    """
    complaint = get_object_or_404(Complaint, pk=pk)
    staff_id = request.POST.get("staff_id")

    staff_user = User.objects.filter(
        pk=staff_id, role=User.Role.STAFF, is_active=True
    ).first()
    if staff_user is None:
        return JsonResponse({"ok": False, "error": "Unknown staff member."}, status=400)

    if not complaint.is_open:
        return JsonResponse(
            {"ok": False, "error": "This complaint is already closed."}, status=400
        )

    try:
        services.assign_complaint(
            complaint, staff_user=staff_user, actor=request.user
        )
    except services.TransitionError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    complaint.refresh_from_db()
    return JsonResponse({
        "ok": True,
        "message": f"Assigned to {staff_user.display_name}.",
        "complaint": _serialise(complaint),
    })


@role_required("ADMIN")
@require_POST
def priority_api(request, pk):
    """AJAX endpoint: change a complaint's priority."""
    complaint = get_object_or_404(Complaint, pk=pk)
    new_priority = request.POST.get("priority")

    if new_priority not in dict(Complaint.Priority.choices):
        return JsonResponse({"ok": False, "error": "Invalid priority."}, status=400)
    if not complaint.is_open:
        return JsonResponse(
            {"ok": False, "error": "This complaint is already closed."}, status=400
        )

    services.change_priority(complaint, new_priority=new_priority, actor=request.user)
    return JsonResponse({
        "ok": True,
        "message": f"Priority set to {complaint.get_priority_display()}.",
        "priority": complaint.priority,
        "priority_label": complaint.get_priority_display(),
        "priority_colour": complaint.priority_colour,
    })


@role_required("STAFF")
@require_POST
def status_api(request, pk):
    """AJAX endpoint: staff updates the status from their queue page."""
    complaint = get_object_or_404(Complaint, pk=pk, assigned_to=request.user)
    new_status = request.POST.get("status")
    note = (request.POST.get("note") or "").strip()

    if new_status not in dict(Complaint.Status.choices):
        return JsonResponse({"ok": False, "error": "Invalid status."}, status=400)
    if new_status in (Complaint.Status.RESOLVED, Complaint.Status.REJECTED) and len(note) < 10:
        return JsonResponse(
            {"ok": False, "error": "A note of at least 10 characters is required."},
            status=400,
        )

    try:
        services.change_status(
            complaint, new_status=new_status, actor=request.user, note=note
        )
    except services.TransitionError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)

    return JsonResponse({
        "ok": True,
        "message": f"{complaint.reference} is now {complaint.get_status_display()}.",
        "complaint": _serialise(complaint),
    })
