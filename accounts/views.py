"""
Views for authentication, profiles and (admin-only) user management.

A view is a Python function that receives an HttpRequest and returns an
HttpResponse. Everything the browser sees passes through one of these.
"""

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import LoginView
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import admin_required
from .forms import (
    DepartmentForm,
    LoginForm,
    ProfileForm,
    StaffCreationForm,
    StudentProfileForm,
    StudentRegistrationForm,
)
from .models import Department, User


def landing(request):
    """Public home page. Logged-in users go straight to their dashboard."""
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    return render(request, "landing.html")


class SunoLoginView(LoginView):
    """
    Login is handled by Django's own view, which already does the hard parts:
    checking the hashed password, creating the session, and rotating the
    session key to prevent session-fixation attacks.
    """

    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        messages.success(
            self.request, f"Welcome back, {form.get_user().display_name}."
        )
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, "Incorrect username or password.")
        return super().form_invalid(form)


def logout_view(request):
    """
    Log out. This must be a POST: a GET would let another site log you out
    simply by embedding <img src=".../logout/">.
    """
    if request.method == "POST":
        logout(request)
        messages.info(request, "You have been logged out.")
    return redirect("accounts:login")


def register(request):
    """Student self-registration."""
    if request.user.is_authenticated:
        return redirect("dashboard:home")

    if request.method == "POST":
        form = StudentRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)          # log them in immediately
            messages.success(
                request,
                "Your account has been created. Welcome to SunoCampus.",
            )
            return redirect("dashboard:home")
        messages.error(request, "Please correct the errors below.")
    else:
        # A GET request just wants the empty form.
        form = StudentRegistrationForm()

    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile(request):
    """View and edit your own details, and change your password."""
    student_profile = getattr(request.user, "student_profile", None)

    profile_form = ProfileForm(instance=request.user)
    student_form = StudentProfileForm(instance=student_profile) if student_profile else None
    password_form = PasswordChangeForm(request.user)

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "details":
            profile_form = ProfileForm(request.POST, instance=request.user)
            if student_profile:
                student_form = StudentProfileForm(request.POST, instance=student_profile)
            forms_ok = profile_form.is_valid() and (
                student_form.is_valid() if student_form else True
            )
            if forms_ok:
                profile_form.save()
                if student_form:
                    student_form.save()
                messages.success(request, "Your profile has been updated.")
                return redirect("accounts:profile")
            messages.error(request, "Please correct the errors below.")

        elif action == "password":
            password_form = PasswordChangeForm(request.user, request.POST)
            if password_form.is_valid():
                user = password_form.save()
                # Changing a password invalidates the session hash; this keeps
                # the user logged in instead of throwing them out.
                update_session_auth_hash(request, user)
                messages.success(request, "Your password has been changed.")
                return redirect("accounts:profile")
            messages.error(request, "Could not change your password.")

    return render(request, "accounts/profile.html", {
        "profile_form": profile_form,
        "student_form": student_form,
        "password_form": password_form,
        "student_profile": student_profile,
        "staff_profile": getattr(request.user, "staff_profile", None),
    })


# ---------------------------------------------------------------------------
# Admin-only user and department management
# ---------------------------------------------------------------------------

@admin_required
def user_list(request):
    """All users, filterable by role and searchable by name."""
    role = request.GET.get("role", "")
    query = request.GET.get("q", "").strip()

    users = User.objects.select_related("student_profile", "staff_profile__department")
    if role:
        users = users.filter(role=role)
    if query:
        users = users.filter(
            Q(username__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(email__icontains=query)
            | Q(student_profile__roll_number__icontains=query)
            | Q(staff_profile__employee_id__icontains=query)
        )

    return render(request, "accounts/user_list.html", {
        "users": users,
        "role": role,
        "q": query,
        "roles": User.Role.choices,
        "counts": {
            "total": User.objects.count(),
            "students": User.objects.filter(role=User.Role.STUDENT).count(),
            "staff": User.objects.filter(role=User.Role.STAFF).count(),
            "admins": User.objects.filter(role=User.Role.ADMIN).count(),
        },
    })


@admin_required
def staff_create(request):
    """Create a staff account (only an admin may do this)."""
    if request.method == "POST":
        form = StaffCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(
                request, f"Staff account created for {user.display_name}."
            )
            return redirect("accounts:user_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = StaffCreationForm()
    return render(request, "accounts/staff_form.html", {"form": form})


@admin_required
def user_toggle_active(request, pk):
    """
    Deactivate or reactivate an account.

    We never DELETE a user: their complaints and audit-log entries must survive.
    Deactivating blocks login while keeping the historical record intact.
    """
    user = get_object_or_404(User, pk=pk)
    if request.method != "POST":
        return redirect("accounts:user_list")
    if user.pk == request.user.pk:
        messages.error(request, "You cannot deactivate your own account.")
        return redirect("accounts:user_list")

    user.is_active = not user.is_active
    user.save(update_fields=["is_active"])
    state = "activated" if user.is_active else "deactivated"
    messages.success(request, f"{user.display_name} has been {state}.")
    return redirect("accounts:user_list")


@admin_required
def department_list(request):
    """Manage departments, with a live count of staff and categories."""
    departments = Department.objects.annotate(
        n_staff=Count("staff_profiles", distinct=True),
        n_categories=Count("categories", distinct=True),
    )

    if request.method == "POST":
        form = DepartmentForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Department added.")
            return redirect("accounts:department_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = DepartmentForm()

    return render(request, "accounts/department_list.html", {
        "departments": departments,
        "form": form,
    })


@admin_required
def department_edit(request, pk):
    department = get_object_or_404(Department, pk=pk)
    if request.method == "POST":
        form = DepartmentForm(request.POST, instance=department)
        if form.is_valid():
            form.save()
            messages.success(request, "Department updated.")
            return redirect("accounts:department_list")
        messages.error(request, "Please correct the errors below.")
    else:
        form = DepartmentForm(instance=department)
    return render(request, "accounts/department_form.html", {
        "form": form, "department": department,
    })
