"""
Role-based access control.

Authentication asks "who are you?" - Django's @login_required handles that.
Authorization asks "are you allowed to do this?" - that is what this file adds.

Both checks are needed. A logged-in student is authenticated, but must still be
stopped from opening the admin dashboard.
"""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def role_required(*roles):
    """
    Build a decorator that only lets the listed roles through.

    Usage:
        @role_required("ADMIN")
        def some_view(request): ...

        @role_required("STAFF", "ADMIN")
        def another_view(request): ...
    """

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                # Not logged in at all - send them to login, remembering where
                # they were trying to go.
                return redirect_to_login(request.get_full_path())
            if user.role not in roles:
                messages.error(
                    request, "You do not have permission to open that page."
                )
                return redirect("dashboard:home")
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator


student_required = role_required("STUDENT")
staff_required = role_required("STAFF")
admin_required = role_required("ADMIN")
staff_or_admin_required = role_required("STAFF", "ADMIN")


def can_view_complaint(user, complaint):
    """
    The single rule deciding who may look at one complaint.

    - Admins see everything.
    - Staff see complaints assigned to them, plus unassigned complaints in
      their own department (so they can pick up work).
    - Students see only their own complaints.
    """
    if user.is_admin:
        return True
    if user.is_student:
        return complaint.student_id == user.id
    if user.is_staff_member:
        if complaint.assigned_to_id == user.id:
            return True
        department = user.department
        return (
            complaint.assigned_to_id is None
            and department is not None
            and complaint.category.department_id == department.id
        )
    return False


def require_complaint_access(user, complaint):
    """Raise 403 unless the user is allowed to see this complaint."""
    if not can_view_complaint(user, complaint):
        raise PermissionDenied("You are not allowed to view this complaint.")
