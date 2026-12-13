"""
Registers our models with Django's built-in admin site.

The admin is a free, automatically generated management interface. We still
build our own dashboards because the admin is meant for developers and system
administrators, not for students and technicians - but it is invaluable for
inspecting and fixing data during development.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Department, StaffProfile, StudentProfile, User


class StudentProfileInline(admin.StackedInline):
    model = StudentProfile
    can_delete = False
    extra = 0


class StaffProfileInline(admin.StackedInline):
    model = StaffProfile
    can_delete = False
    extra = 0


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "get_full_name", "email", "role", "is_active", "created_at")
    list_filter = ("role", "is_active", "is_superuser")
    search_fields = ("username", "first_name", "last_name", "email")
    ordering = ("-created_at",)

    # Add our extra fields to the ones Django's UserAdmin already shows.
    fieldsets = BaseUserAdmin.fieldsets + (
        ("SunoCampus", {"fields": ("role", "phone")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("SunoCampus", {"fields": ("email", "role", "phone")}),
    )

    def get_inlines(self, request, obj=None):
        if obj is None:
            return []
        if obj.role == User.Role.STUDENT:
            return [StudentProfileInline]
        if obj.role == User.Role.STAFF:
            return [StaffProfileInline]
        return []


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "is_active", "staff_count")
    list_filter = ("is_active",)
    search_fields = ("name", "code")


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("roll_number", "user", "course", "year_of_study", "hostel_block")
    search_fields = ("roll_number", "user__first_name", "user__last_name")


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ("employee_id", "user", "department", "designation", "open_workload")
    list_filter = ("department",)
    search_fields = ("employee_id", "user__first_name", "user__last_name")
