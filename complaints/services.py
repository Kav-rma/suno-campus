"""
Business logic that does not belong in a view or a model method.

Why this file exists
--------------------
Changing a complaint's status is never a single action. It must:
    1. check the transition is legal,
    2. update the complaint,
    3. stamp the right timestamp,
    4. write a row into the audit log,
    5. notify the people who care.

If that logic lived inside the views, we would have to repeat it in the staff
view, the admin view and the AJAX endpoint - and one day one of them would
forget step 4. Putting it in one function means every caller behaves the same.
"""

from django.db import transaction
from django.utils import timezone

from .models import Complaint, Notification, StatusHistory


class TransitionError(Exception):
    """Raised when someone tries to make an illegal status change."""


def notify(user, message, complaint=None):
    """Create one in-app notification (skipped if there is no recipient)."""
    if user is None:
        return None
    return Notification.objects.create(user=user, message=message, complaint=complaint)


@transaction.atomic
def create_complaint(*, student, form_instance):
    """
    Save a brand-new complaint and record its creation.

    `transaction.atomic` means: either every database write inside this function
    succeeds, or none of them do. We never want a complaint saved without its
    first history row.
    """
    complaint = form_instance
    complaint.student = student
    complaint.status = Complaint.Status.NEW
    # The category's default priority is the starting point. Students do not
    # choose priority themselves - see docs for the reasoning.
    complaint.priority = complaint.category.default_priority
    complaint.save()

    StatusHistory.objects.create(
        complaint=complaint,
        old_status="",
        new_status=Complaint.Status.NEW,
        changed_by=student,
        note="Complaint submitted.",
    )

    # Tell every admin there is something new in the inbox.
    from accounts.models import User

    for admin in User.objects.filter(role=User.Role.ADMIN, is_active=True):
        notify(
            admin,
            f"New complaint {complaint.reference}: {complaint.title}",
            complaint,
        )
    return complaint


@transaction.atomic
def change_status(complaint, *, new_status, actor, note=""):
    """
    The single doorway through which every status change must pass.
    """
    if complaint.status == new_status:
        raise TransitionError(f"Complaint is already {complaint.get_status_display()}.")

    if not complaint.can_transition_to(new_status):
        raise TransitionError(
            f"Cannot move a complaint from "
            f"{complaint.get_status_display()} to "
            f"{dict(Complaint.Status.choices).get(new_status, new_status)}."
        )

    old_status = complaint.status
    complaint.status = new_status
    now = timezone.now()

    # Stamp the timestamp that belongs to this particular transition.
    if new_status == Complaint.Status.RESOLVED:
        complaint.resolved_at = now
        if note:
            complaint.resolution_note = note
    elif new_status == Complaint.Status.CLOSED:
        complaint.closed_at = now
    elif new_status == Complaint.Status.IN_PROGRESS and old_status == Complaint.Status.RESOLVED:
        # This is a reopen: the earlier resolution no longer holds.
        complaint.resolved_at = None

    complaint.save()

    StatusHistory.objects.create(
        complaint=complaint,
        old_status=old_status,
        new_status=new_status,
        changed_by=actor,
        note=note,
    )

    _notify_status_change(complaint, old_status, new_status, actor)
    return complaint


def _notify_status_change(complaint, old_status, new_status, actor):
    """Send the right message to the right people for this transition."""
    label = complaint.get_status_display()

    # The student always wants to know, unless they made the change themselves.
    if complaint.student_id != getattr(actor, "id", None):
        notify(
            complaint.student,
            f"Your complaint {complaint.reference} is now {label}.",
            complaint,
        )

    # The assigned staff member wants to know when someone else moves it.
    if complaint.assigned_to_id and complaint.assigned_to_id != getattr(actor, "id", None):
        notify(
            complaint.assigned_to,
            f"Complaint {complaint.reference} is now {label}.",
            complaint,
        )


@transaction.atomic
def assign_complaint(complaint, *, staff_user, actor, note=""):
    """
    Give a complaint an owner.

    Assignment and the ASSIGNED status are two halves of one idea, so they are
    always done together here.
    """
    previous = complaint.assigned_to
    complaint.assigned_to = staff_user
    complaint.assigned_at = timezone.now()

    if complaint.status == Complaint.Status.NEW:
        complaint.save()
        change_status(
            complaint,
            new_status=Complaint.Status.ASSIGNED,
            actor=actor,
            note=note or f"Assigned to {staff_user.display_name}.",
        )
    else:
        # Re-assigning a complaint that is already being worked on: the status
        # does not change, but the audit log must still record the handover.
        complaint.save()
        StatusHistory.objects.create(
            complaint=complaint,
            old_status=complaint.status,
            new_status=complaint.status,
            changed_by=actor,
            note=note or (
                f"Reassigned from {previous.display_name if previous else 'nobody'} "
                f"to {staff_user.display_name}."
            ),
        )

    notify(
        staff_user,
        f"Complaint {complaint.reference} has been assigned to you.",
        complaint,
    )
    return complaint


@transaction.atomic
def change_priority(complaint, *, new_priority, actor):
    """Change priority and leave a trace of it in the audit log."""
    old = complaint.get_priority_display()
    complaint.priority = new_priority
    complaint.save(update_fields=["priority", "updated_at"])

    StatusHistory.objects.create(
        complaint=complaint,
        old_status=complaint.status,
        new_status=complaint.status,
        changed_by=actor,
        note=f"Priority changed from {old} to {complaint.get_priority_display()}.",
    )

    if complaint.assigned_to_id:
        notify(
            complaint.assigned_to,
            f"Priority of {complaint.reference} is now {complaint.get_priority_display()}.",
            complaint,
        )
    return complaint
