"""URLs for the complaint domain."""

from django.urls import path

from . import views

app_name = "complaints"

urlpatterns = [
    # Student
    path("new/", views.create, name="create"),
    path("mine/", views.my_complaints, name="my_complaints"),
    path("<int:pk>/cancel/", views.cancel, name="cancel"),
    path("<int:pk>/feedback/", views.give_feedback, name="feedback"),
    path("<int:pk>/reopen/", views.reopen, name="reopen"),

    # Shared
    path("<int:pk>/", views.detail, name="detail"),

    # Staff
    path("queue/", views.staff_queue, name="staff_queue"),
    path("open-pool/", views.staff_unassigned, name="staff_unassigned"),
    path("<int:pk>/claim/", views.staff_claim, name="staff_claim"),
    path("<int:pk>/update/", views.staff_update, name="staff_update"),

    # Admin
    path("all/", views.all_complaints, name="all_complaints"),
    path("<int:pk>/reject/", views.admin_reject, name="admin_reject"),
    path("categories/", views.category_list, name="category_list"),
    path("categories/<int:pk>/toggle/", views.category_toggle, name="category_toggle"),

    # AJAX / JSON endpoints (grouped under /api/ so they are easy to spot)
    path("api/list/", views.complaints_api, name="api_list"),
    path("api/<int:pk>/status/", views.complaint_status_api, name="api_status"),
    path("api/<int:pk>/assign/", views.assign_api, name="api_assign"),
    path("api/<int:pk>/priority/", views.priority_api, name="api_priority"),
    path("api/<int:pk>/set-status/", views.status_api, name="api_set_status"),
]
