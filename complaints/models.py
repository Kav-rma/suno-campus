"""
Data models for the complaint domain.

This is the core of SunoCampus. A complaint is not just a message - it is a
record that carries STATE (where it is in its life), OWNERSHIP (who is
responsible) and HISTORY (everything that has happened to it).
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from accounts.models import Department


class Category(models.Model):
    """
    A type of complaint: Electricity, Water, Wi-Fi, Cleanliness...

    Categories are stored in a table rather than hard-coded in Python, because
    the admin must be able to add or retire a category without a code change.
    Each category belongs to a department, which is how SunoCampus knows which
    team a new complaint should reach.
    """

    name = models.CharField(max_length=100, unique=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="categories",
    )
    description = models.TextField(blank=True)
    icon = models.CharField(
        max_length=40,
        default="bi-exclamation-circle",
        help_text="Bootstrap Icons class name, e.g. bi-lightning-charge",
    )
    # Some issues are inherently urgent (a gas leak, an electrical spark). The
    # admin can set a floor priority so such complaints never sit in a queue as
    # LOW even if the student under-reports the seriousness.
    default_priority = models.CharField(
        max_length=10,
        default="MEDIUM",
        choices=[
            ("LOW", "Low"),
            ("MEDIUM", "Medium"),
            ("HIGH", "High"),
            ("CRITICAL", "Critical"),
        ],
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name


class Complaint(models.Model):
    """
    One reported problem.

    Lifecycle (the state machine)
    -----------------------------
        NEW --> ASSIGNED --> IN_PROGRESS --> RESOLVED --> CLOSED
         |                        ^              |
         |                        +--------------+  (reopened)
         |
         +--> REJECTED     (invalid / duplicate / not our responsibility)
         +--> CANCELLED    (withdrawn by the student while still NEW)

    Every state exists for a reason:
      NEW          nobody owns it yet - it is in the admin's inbox
      ASSIGNED     a specific staff member is now responsible
      IN_PROGRESS  work has actually started (distinct from merely assigned)
      RESOLVED     staff say it is fixed, student has not confirmed yet
      CLOSED       the loop is complete - student confirmed / gave feedback
      REJECTED     a terminal state for complaints that should not be worked on
      CANCELLED    the student withdrew it themselves
    """

    class Status(models.TextChoices):
        NEW = "NEW", "New"
        ASSIGNED = "ASSIGNED", "Assigned"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        RESOLVED = "RESOLVED", "Resolved"
        CLOSED = "CLOSED", "Closed"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    # States from which no further work happens.
    TERMINAL_STATUSES = {Status.CLOSED, Status.REJECTED, Status.CANCELLED}

    # Which status transitions are legal. Enforcing this in ONE place stops
    # invalid jumps such as NEW -> CLOSED, no matter which view is calling.
    ALLOWED_TRANSITIONS = {
        Status.NEW: {Status.ASSIGNED, Status.REJECTED, Status.CANCELLED},
        Status.ASSIGNED: {Status.IN_PROGRESS, Status.RESOLVED, Status.REJECTED, Status.NEW},
        Status.IN_PROGRESS: {Status.RESOLVED, Status.REJECTED},
        Status.RESOLVED: {Status.CLOSED, Status.IN_PROGRESS},   # IN_PROGRESS = reopened
        Status.CLOSED: set(),
        Status.REJECTED: set(),
        Status.CANCELLED: set(),
    }

    # -- identification ----------------------------------------------------
    reference = models.CharField(
        max_length=20,
        unique=True,
        editable=False,
        db_index=True,
        help_text="Human-friendly tracking number, e.g. SC-2026-000042",
    )

    # -- who reported it ---------------------------------------------------
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="complaints",
    )

    # -- what the problem is ----------------------------------------------
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="complaints",
    )
    title = models.CharField(max_length=150)
    description = models.TextField()
    location = models.CharField(
        max_length=200,
        help_text="Building / block / room where the problem is",
    )
    image = models.ImageField(
        upload_to="complaints/%Y/%m/",
        blank=True,
        null=True,
        help_text="Optional photograph of the problem",
    )

    # -- how it is being handled ------------------------------------------
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
    )
    priority = models.CharField(
        max_length=10,
        choices=Priority.choices,
        default=Priority.MEDIUM,
        db_index=True,
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,   # staff leaves -> complaint survives, unassigned
        null=True,
        blank=True,
        related_name="assigned_complaints",
        limit_choices_to={"role": "STAFF"},
    )
    resolution_note = models.TextField(
        blank=True,
        help_text="What the staff member actually did",
    )

    # -- timestamps --------------------------------------------------------
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    assigned_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            # These two indexes match the queries the dashboards run most often.
            models.Index(fields=["status", "priority"]),
            models.Index(fields=["student", "status"]),
        ]

    def __str__(self):
        return f"{self.reference} - {self.title}"

    def save(self, *args, **kwargs):
        # Generate the tracking reference once, on first save.
        if not self.reference:
            self.reference = self._generate_reference()
        super().save(*args, **kwargs)

    @staticmethod
    def _generate_reference():
        """Build the next reference like SC-2026-000042."""
        year = timezone.now().year
        prefix = f"SC-{year}-"
        last = (
            Complaint.objects.filter(reference__startswith=prefix)
            .order_by("-reference")
            .values_list("reference", flat=True)
            .first()
        )
        next_number = int(last.split("-")[-1]) + 1 if last else 1
        return f"{prefix}{next_number:06d}"

    def get_absolute_url(self):
        return reverse("complaints:detail", args=[self.pk])

    # -- state machine helpers --------------------------------------------
    def can_transition_to(self, new_status):
        return new_status in self.ALLOWED_TRANSITIONS.get(self.status, set())

    @property
    def is_open(self):
        return self.status not in self.TERMINAL_STATUSES

    @property
    def is_cancellable(self):
        """A student may withdraw a complaint only before anyone starts work."""
        return self.status == self.Status.NEW

    @property
    def awaiting_feedback(self):
        return self.status == self.Status.RESOLVED and not hasattr(self, "feedback")

    @property
    def age_in_days(self):
        end = self.closed_at or self.resolved_at or timezone.now()
        return (end - self.created_at).days

    @property
    def resolution_hours(self):
        """Time taken to resolve, in hours (None if not yet resolved)."""
        if not self.resolved_at:
            return None
        return round((self.resolved_at - self.created_at).total_seconds() / 3600, 1)

    # Colours used by the Bootstrap badges in the templates. Keeping this on the
    # model means the same complaint looks the same on every page.
    STATUS_COLOURS = {
        "NEW": "secondary",
        "ASSIGNED": "info",
        "IN_PROGRESS": "primary",
        "RESOLVED": "success",
        "CLOSED": "dark",
        "REJECTED": "danger",
        "CANCELLED": "danger",
    }
    PRIORITY_COLOURS = {
        "LOW": "success",
        "MEDIUM": "info",
        "HIGH": "warning",
        "CRITICAL": "danger",
    }

    @property
    def status_colour(self):
        return self.STATUS_COLOURS.get(self.status, "secondary")

    @property
    def priority_colour(self):
        return self.PRIORITY_COLOURS.get(self.priority, "secondary")

    @property
    def progress_percent(self):
        """Rough progress bar value for the tracking timeline."""
        return {
            "NEW": 10, "ASSIGNED": 35, "IN_PROGRESS": 65,
            "RESOLVED": 90, "CLOSED": 100,
            "REJECTED": 100, "CANCELLED": 100,
        }.get(self.status, 0)


class StatusHistory(models.Model):
    """
    An append-only audit log: one row for every status change.

    Why a separate table? Because Complaint.status only stores where the
    complaint is NOW. The question "when was it assigned, and by whom?" cannot
    be answered from a single column. This table is what turns SunoCampus from a
    form into an accountable system.
    """

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="history",
    )
    old_status = models.CharField(max_length=15, blank=True)
    new_status = models.CharField(max_length=15)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="status_changes",
    )
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name_plural = "Status history"

    def __str__(self):
        return f"{self.complaint.reference}: {self.old_status or 'CREATED'} -> {self.new_status}"

    @property
    def new_status_label(self):
        return dict(Complaint.Status.choices).get(self.new_status, self.new_status)

    @property
    def colour(self):
        return Complaint.STATUS_COLOURS.get(self.new_status, "secondary")


class Feedback(models.Model):
    """
    The student's verdict after resolution - this is what closes the loop.

    OneToOne: a complaint can be rated exactly once.
    """

    complaint = models.OneToOneField(
        Complaint,
        on_delete=models.CASCADE,
        related_name="feedback",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text="1 = very poor, 5 = excellent",
    )
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Feedback"

    def __str__(self):
        return f"{self.complaint.reference}: {self.rating}/5"

    @property
    def stars(self):
        return range(self.rating)

    @property
    def empty_stars(self):
        return range(5 - self.rating)


class Notification(models.Model):
    """
    An in-app message telling a user that something happened to a complaint.

    We deliberately do NOT send email or SMS: that would need external services
    and credentials. An in-app notification demonstrates exactly the same idea
    (event -> stored message -> unread badge) with no external dependency.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="notifications",
        null=True,
        blank=True,
    )
    message = models.CharField(max_length=255)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"To {self.user.username}: {self.message[:40]}"
