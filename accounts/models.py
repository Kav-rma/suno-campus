"""
Data models for users, roles, departments and profiles.

Design decision
---------------
SunoCampus has three kinds of people (Student, Staff, Admin) but they are all
"users" - they all log in, all have a name and an email. So we use ONE user
table with a `role` column, rather than three separate user tables.

Role-specific information that only applies to one kind of user (a roll number,
a department) is kept in separate profile tables linked one-to-one to the user.
This keeps the user table clean and avoids columns that are NULL for most rows.
"""

from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models


class Department(models.Model):
    """
    A functional unit of the college that owns and resolves complaints:
    Hostel, Electrical, IT, Housekeeping, Library, and so on.

    A department is the bridge between a complaint category and the staff who
    handle it: a category belongs to a department, and staff belong to a
    department, so the system knows who can work on what.
    """

    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(
        max_length=10,
        unique=True,
        help_text="Short code, e.g. ELEC, HOST, IT",
    )
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def staff_count(self):
        return self.staff_profiles.filter(user__is_active=True).count()


class User(AbstractUser):
    """
    The single user table for the whole system.

    We inherit from AbstractUser so we keep everything Django already gives us
    (hashed passwords, sessions, permissions, the admin site) and simply add the
    fields SunoCampus needs on top.
    """

    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Student"
        STAFF = "STAFF", "Staff"
        ADMIN = "ADMIN", "Admin"

    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.STUDENT,
        db_index=True,
    )
    # Email is optional in Django by default; for SunoCampus it is the primary
    # way we identify a person, so we make it required and unique.
    email = models.EmailField(unique=True)
    phone = models.CharField(
        max_length=15,
        blank=True,
        validators=[
            RegexValidator(
                r"^[0-9+\-\s]{7,15}$",
                "Enter a valid phone number (digits, +, - and spaces only).",
            )
        ],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"

    # Convenience properties. Using `user.is_student` in views and templates
    # reads far better than comparing strings everywhere, and if the role system
    # ever changes we only edit these three lines.
    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_staff_member(self):
        # Deliberately NOT called `is_staff` - that name already belongs to
        # Django and controls access to the /admin/ site.
        return self.role == self.Role.STAFF

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    @property
    def initials(self):
        parts = (self.get_full_name() or self.username).split()
        return "".join(p[0].upper() for p in parts[:2]) or "?"

    @property
    def department(self):
        """The department a staff user belongs to (None for everyone else)."""
        profile = getattr(self, "staff_profile", None)
        return profile.department if profile else None


class StudentProfile(models.Model):
    """Extra details that only exist for students."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,      # delete the user -> delete the profile
        related_name="student_profile",
        limit_choices_to={"role": User.Role.STUDENT},
    )
    roll_number = models.CharField(max_length=20, unique=True)
    course = models.CharField(max_length=100, blank=True)
    year_of_study = models.PositiveSmallIntegerField(null=True, blank=True)
    hostel_block = models.CharField(max_length=50, blank=True)
    room_number = models.CharField(max_length=20, blank=True)

    class Meta:
        verbose_name = "Student profile"

    def __str__(self):
        return f"{self.roll_number} - {self.user.display_name}"


class StaffProfile(models.Model):
    """Extra details that only exist for staff members."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="staff_profile",
        limit_choices_to={"role": User.Role.STAFF},
    )
    employee_id = models.CharField(max_length=20, unique=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,      # refuse to delete a department in use
        related_name="staff_profiles",
    )
    designation = models.CharField(max_length=100, blank=True)

    class Meta:
        verbose_name = "Staff profile"

    def __str__(self):
        return f"{self.employee_id} - {self.user.display_name} ({self.department.code})"

    @property
    def open_workload(self):
        """How many unfinished complaints this staff member is holding."""
        return self.user.assigned_complaints.exclude(
            status__in=["RESOLVED", "CLOSED", "REJECTED"]
        ).count()
