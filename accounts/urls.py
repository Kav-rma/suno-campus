"""URLs for authentication, profile and user management."""

from django.urls import path

from . import views

# app_name creates a namespace, so templates write {% url 'accounts:login' %}
# and there is no clash if another app also has a url called 'login'.
app_name = "accounts"

urlpatterns = [
    path("login/", views.SunoLoginView.as_view(), name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("register/", views.register, name="register"),
    path("profile/", views.profile, name="profile"),

    # Admin-only
    path("users/", views.user_list, name="user_list"),
    path("users/add-staff/", views.staff_create, name="staff_create"),
    path("users/<int:pk>/toggle/", views.user_toggle_active, name="user_toggle"),
    path("departments/", views.department_list, name="department_list"),
    path("departments/<int:pk>/edit/", views.department_edit, name="department_edit"),
]
