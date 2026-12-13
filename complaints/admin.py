"""Admin registrations for the complaint domain."""

from django.contrib import admin

from .models import Category, Complaint, Feedback, Notification, StatusHistory


class StatusHistoryInline(admin.TabularInline):
    model = StatusHistory
    extra = 0
    # The audit log must never be edited by hand - that is the whole point of
    # an audit log - so everything here is read-only.
    readonly_fields = ("old_status", "new_status", "changed_by", "note", "created_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "department", "default_priority", "is_active")
    list_filter = ("department", "is_active", "default_priority")
    search_fields = ("name",)


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ("reference", "title", "category", "student",
                    "status", "priority", "assigned_to", "created_at")
    list_filter = ("status", "priority", "category__department", "category")
    search_fields = ("reference", "title", "description", "location",
                     "student__username", "student__first_name")
    readonly_fields = ("reference", "created_at", "updated_at",
                       "assigned_at", "resolved_at", "closed_at")
    date_hierarchy = "created_at"
    inlines = [StatusHistoryInline]
    autocomplete_fields = ("student", "assigned_to")

    fieldsets = (
        ("Tracking", {"fields": ("reference", "student", "created_at", "updated_at")}),
        ("Problem", {"fields": ("category", "title", "description", "location", "image")}),
        ("Handling", {"fields": ("status", "priority", "assigned_to",
                                 "resolution_note", "assigned_at",
                                 "resolved_at", "closed_at")}),
    )


@admin.register(StatusHistory)
class StatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("complaint", "old_status", "new_status", "changed_by", "created_at")
    list_filter = ("new_status",)
    search_fields = ("complaint__reference",)
    readonly_fields = ("complaint", "old_status", "new_status",
                       "changed_by", "note", "created_at")


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("complaint", "rating", "created_at")
    list_filter = ("rating",)
    search_fields = ("complaint__reference", "comment")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "message", "is_read", "created_at")
    list_filter = ("is_read",)
    search_fields = ("user__username", "message")
