"""
Automated tests for the complaint domain.

Django gives every test its own throwaway database, so these tests never touch
real data. Run them with:

    python manage.py test

Each test states one fact about the system. If someone later breaks that fact,
the test fails and says so - that is far more reliable than clicking through
the site by hand after every change.
"""

import json

from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import Department, StaffProfile, StudentProfile, User

from .models import Category, Complaint, Feedback, Notification, StatusHistory
from .services import TransitionError, assign_complaint, change_status, create_complaint


class BaseSetUp(TestCase):
    """Shared fixture: one department, one category, one of each kind of user."""

    def setUp(self):
        self.department = Department.objects.create(name="Electrical", code="ELEC")
        self.other_department = Department.objects.create(name="IT", code="IT")

        self.category = Category.objects.create(
            name="Electricity", department=self.department, default_priority="HIGH"
        )

        self.student = User.objects.create_user(
            username="student1", email="s1@test.edu", password="Test@12345",
            first_name="Test", last_name="Student", role=User.Role.STUDENT,
        )
        StudentProfile.objects.create(user=self.student, roll_number="R001")

        self.other_student = User.objects.create_user(
            username="student2", email="s2@test.edu", password="Test@12345",
            role=User.Role.STUDENT,
        )
        StudentProfile.objects.create(user=self.other_student, roll_number="R002")

        self.staff = User.objects.create_user(
            username="staff1", email="st1@test.edu", password="Test@12345",
            first_name="Test", last_name="Staff", role=User.Role.STAFF,
        )
        StaffProfile.objects.create(
            user=self.staff, employee_id="E001", department=self.department
        )

        self.admin = User.objects.create_user(
            username="admin1", email="a1@test.edu", password="Test@12345",
            role=User.Role.ADMIN,
        )

        self.client = Client()

    def make_complaint(self, **kwargs):
        defaults = {
            "student": self.student,
            "category": self.category,
            "title": "Fan not working in room 101",
            "description": "The ceiling fan has stopped working completely.",
            "location": "Block A, Room 101",
        }
        defaults.update(kwargs)
        return Complaint.objects.create(**defaults)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class ComplaintModelTests(BaseSetUp):

    def test_reference_is_generated_and_unique(self):
        first = self.make_complaint()
        second = self.make_complaint()
        self.assertTrue(first.reference.startswith("SC-"))
        self.assertNotEqual(first.reference, second.reference)

    def test_reference_numbers_increment(self):
        first = self.make_complaint()
        second = self.make_complaint()
        first_number = int(first.reference.split("-")[-1])
        second_number = int(second.reference.split("-")[-1])
        self.assertEqual(second_number, first_number + 1)

    def test_new_complaint_starts_as_new_and_is_open(self):
        complaint = self.make_complaint()
        self.assertEqual(complaint.status, Complaint.Status.NEW)
        self.assertTrue(complaint.is_open)
        self.assertTrue(complaint.is_cancellable)

    def test_closed_complaint_is_not_open(self):
        complaint = self.make_complaint(status=Complaint.Status.CLOSED)
        self.assertFalse(complaint.is_open)
        self.assertFalse(complaint.is_cancellable)


class StateMachineTests(BaseSetUp):

    def test_legal_transition_is_allowed(self):
        complaint = self.make_complaint(status=Complaint.Status.ASSIGNED)
        self.assertTrue(complaint.can_transition_to(Complaint.Status.IN_PROGRESS))

    def test_illegal_transition_is_refused(self):
        """A brand-new complaint must not jump straight to CLOSED."""
        complaint = self.make_complaint()
        self.assertFalse(complaint.can_transition_to(Complaint.Status.CLOSED))

    def test_terminal_status_has_no_way_out(self):
        complaint = self.make_complaint(status=Complaint.Status.CLOSED)
        for status, _ in Complaint.Status.choices:
            self.assertFalse(complaint.can_transition_to(status))

    def test_change_status_raises_on_illegal_transition(self):
        complaint = self.make_complaint()
        with self.assertRaises(TransitionError):
            change_status(
                complaint, new_status=Complaint.Status.CLOSED, actor=self.admin
            )

    def test_change_status_writes_history(self):
        complaint = self.make_complaint()
        change_status(
            complaint, new_status=Complaint.Status.ASSIGNED,
            actor=self.admin, note="Assigning now.",
        )
        entry = StatusHistory.objects.filter(complaint=complaint).last()
        self.assertEqual(entry.old_status, "NEW")
        self.assertEqual(entry.new_status, "ASSIGNED")
        self.assertEqual(entry.changed_by, self.admin)

    def test_resolving_stamps_the_resolved_time(self):
        complaint = self.make_complaint(
            status=Complaint.Status.IN_PROGRESS, assigned_to=self.staff
        )
        change_status(
            complaint, new_status=Complaint.Status.RESOLVED,
            actor=self.staff, note="Replaced the capacitor.",
        )
        complaint.refresh_from_db()
        self.assertIsNotNone(complaint.resolved_at)
        self.assertEqual(complaint.resolution_note, "Replaced the capacitor.")

    def test_reopening_clears_the_resolved_time(self):
        complaint = self.make_complaint(
            status=Complaint.Status.IN_PROGRESS, assigned_to=self.staff
        )
        change_status(complaint, new_status=Complaint.Status.RESOLVED,
                      actor=self.staff, note="Done.")
        change_status(complaint, new_status=Complaint.Status.IN_PROGRESS,
                      actor=self.student, note="Still broken.")
        complaint.refresh_from_db()
        self.assertIsNone(complaint.resolved_at)


class ServiceTests(BaseSetUp):

    def test_create_complaint_notifies_the_admin(self):
        complaint = Complaint(
            category=self.category, title="Light fused in corridor",
            description="The corridor light has been fused for three days.",
            location="Block A corridor",
        )
        create_complaint(student=self.student, form_instance=complaint)
        self.assertTrue(
            Notification.objects.filter(user=self.admin, complaint=complaint).exists()
        )

    def test_create_complaint_takes_priority_from_the_category(self):
        complaint = Complaint(
            category=self.category, title="Light fused in corridor",
            description="The corridor light has been fused for three days.",
            location="Block A corridor",
        )
        create_complaint(student=self.student, form_instance=complaint)
        self.assertEqual(complaint.priority, "HIGH")

    def test_assign_sets_owner_and_status_together(self):
        complaint = self.make_complaint()
        assign_complaint(complaint, staff_user=self.staff, actor=self.admin)
        complaint.refresh_from_db()
        self.assertEqual(complaint.assigned_to, self.staff)
        self.assertEqual(complaint.status, Complaint.Status.ASSIGNED)
        self.assertIsNotNone(complaint.assigned_at)

    def test_assign_notifies_the_staff_member(self):
        complaint = self.make_complaint()
        assign_complaint(complaint, staff_user=self.staff, actor=self.admin)
        self.assertTrue(
            Notification.objects.filter(user=self.staff, complaint=complaint).exists()
        )

    def test_status_change_notifies_the_student(self):
        complaint = self.make_complaint()
        change_status(complaint, new_status=Complaint.Status.ASSIGNED, actor=self.admin)
        self.assertTrue(
            Notification.objects.filter(user=self.student, complaint=complaint).exists()
        )


# ---------------------------------------------------------------------------
# Authentication and authorization
# ---------------------------------------------------------------------------

class AccessControlTests(BaseSetUp):

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)

    def test_student_cannot_open_the_admin_complaint_list(self):
        self.client.login(username="student1", password="Test@12345")
        response = self.client.get(reverse("complaints:all_complaints"))
        self.assertEqual(response.status_code, 302)

    def test_staff_cannot_open_user_management(self):
        self.client.login(username="staff1", password="Test@12345")
        response = self.client.get(reverse("accounts:user_list"))
        self.assertEqual(response.status_code, 302)

    def test_admin_can_open_user_management(self):
        self.client.login(username="admin1", password="Test@12345")
        response = self.client.get(reverse("accounts:user_list"))
        self.assertEqual(response.status_code, 200)

    def test_student_cannot_read_another_students_complaint(self):
        """The core privacy rule of the whole system."""
        complaint = self.make_complaint(student=self.other_student)
        self.client.login(username="student1", password="Test@12345")
        response = self.client.get(reverse("complaints:detail", args=[complaint.pk]))
        self.assertEqual(response.status_code, 403)

    def test_student_can_read_their_own_complaint(self):
        complaint = self.make_complaint()
        self.client.login(username="student1", password="Test@12345")
        response = self.client.get(reverse("complaints:detail", args=[complaint.pk]))
        self.assertEqual(response.status_code, 200)

    def test_staff_can_read_a_complaint_assigned_to_them(self):
        complaint = self.make_complaint(assigned_to=self.staff)
        self.client.login(username="staff1", password="Test@12345")
        response = self.client.get(reverse("complaints:detail", args=[complaint.pk]))
        self.assertEqual(response.status_code, 200)

    def test_staff_cannot_read_a_complaint_from_another_department(self):
        other_category = Category.objects.create(
            name="Wi-Fi", department=self.other_department
        )
        complaint = self.make_complaint(category=other_category)
        self.client.login(username="staff1", password="Test@12345")
        response = self.client.get(reverse("complaints:detail", args=[complaint.pk]))
        self.assertEqual(response.status_code, 403)


# ---------------------------------------------------------------------------
# Forms and views
# ---------------------------------------------------------------------------

class ComplaintFormViewTests(BaseSetUp):

    def test_student_can_submit_a_valid_complaint(self):
        self.client.login(username="student1", password="Test@12345")
        response = self.client.post(reverse("complaints:create"), {
            "category": self.category.pk,
            "title": "Ceiling fan not working",
            "description": "The fan in room 101 has stopped working entirely.",
            "location": "Block A, Room 101",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Complaint.objects.count(), 1)

    def test_short_description_is_rejected(self):
        self.client.login(username="student1", password="Test@12345")
        response = self.client.post(reverse("complaints:create"), {
            "category": self.category.pk,
            "title": "Fan not working",
            "description": "broken",          # far too short
            "location": "Block A",
        })
        self.assertEqual(response.status_code, 200)   # redisplayed with errors
        self.assertEqual(Complaint.objects.count(), 0)

    def test_staff_cannot_submit_a_complaint(self):
        self.client.login(username="staff1", password="Test@12345")
        response = self.client.get(reverse("complaints:create"))
        self.assertEqual(response.status_code, 302)

    def test_student_can_cancel_a_new_complaint(self):
        complaint = self.make_complaint()
        self.client.login(username="student1", password="Test@12345")
        self.client.post(reverse("complaints:cancel", args=[complaint.pk]))
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, Complaint.Status.CANCELLED)

    def test_student_cannot_cancel_work_already_started(self):
        complaint = self.make_complaint(status=Complaint.Status.IN_PROGRESS)
        self.client.login(username="student1", password="Test@12345")
        self.client.post(reverse("complaints:cancel", args=[complaint.pk]))
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, Complaint.Status.IN_PROGRESS)

    def test_feedback_closes_the_complaint(self):
        complaint = self.make_complaint(
            status=Complaint.Status.RESOLVED, assigned_to=self.staff
        )
        self.client.login(username="student1", password="Test@12345")
        self.client.post(reverse("complaints:feedback", args=[complaint.pk]),
                         {"rating": 5, "comment": "Fixed quickly."})
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, Complaint.Status.CLOSED)
        self.assertEqual(Feedback.objects.filter(complaint=complaint).count(), 1)

    def test_feedback_is_refused_before_resolution(self):
        complaint = self.make_complaint(status=Complaint.Status.IN_PROGRESS)
        self.client.login(username="student1", password="Test@12345")
        response = self.client.post(
            reverse("complaints:feedback", args=[complaint.pk]), {"rating": 5}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Feedback.objects.count(), 0)


class StaffWorkflowTests(BaseSetUp):

    def test_staff_can_claim_an_unassigned_complaint_in_their_department(self):
        complaint = self.make_complaint()
        self.client.login(username="staff1", password="Test@12345")
        self.client.post(reverse("complaints:staff_claim", args=[complaint.pk]))
        complaint.refresh_from_db()
        self.assertEqual(complaint.assigned_to, self.staff)

    def test_staff_cannot_claim_an_already_assigned_complaint(self):
        other_staff = User.objects.create_user(
            username="staff2", email="st2@test.edu", password="Test@12345",
            role=User.Role.STAFF,
        )
        StaffProfile.objects.create(
            user=other_staff, employee_id="E002", department=self.department
        )
        complaint = self.make_complaint(assigned_to=other_staff)
        self.client.login(username="staff1", password="Test@12345")
        self.client.post(reverse("complaints:staff_claim", args=[complaint.pk]))
        complaint.refresh_from_db()
        self.assertEqual(complaint.assigned_to, other_staff)

    def test_resolving_without_a_note_is_refused(self):
        complaint = self.make_complaint(
            status=Complaint.Status.IN_PROGRESS, assigned_to=self.staff
        )
        self.client.login(username="staff1", password="Test@12345")
        self.client.post(reverse("complaints:staff_update", args=[complaint.pk]),
                         {"new_status": "RESOLVED", "note": "done"})
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, Complaint.Status.IN_PROGRESS)

    def test_resolving_with_a_note_succeeds(self):
        complaint = self.make_complaint(
            status=Complaint.Status.IN_PROGRESS, assigned_to=self.staff
        )
        self.client.login(username="staff1", password="Test@12345")
        self.client.post(reverse("complaints:staff_update", args=[complaint.pk]), {
            "new_status": "RESOLVED",
            "note": "Replaced the faulty capacitor and tested the fan.",
        })
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, Complaint.Status.RESOLVED)


# ---------------------------------------------------------------------------
# AJAX / JSON endpoints
# ---------------------------------------------------------------------------

class ApiTests(BaseSetUp):

    def test_stats_endpoint_returns_json(self):
        self.make_complaint()
        self.client.login(username="student1", password="Test@12345")
        response = self.client.get(reverse("dashboard:api_stats"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(json.loads(response.content)["total"], 1)

    def test_stats_are_scoped_to_the_logged_in_student(self):
        """A student's counters must never include another student's complaints."""
        self.make_complaint()
        self.make_complaint(student=self.other_student)
        self.client.login(username="student1", password="Test@12345")
        data = json.loads(self.client.get(reverse("dashboard:api_stats")).content)
        self.assertEqual(data["total"], 1)

    def test_list_endpoint_filters_by_status(self):
        self.make_complaint()
        self.make_complaint(status=Complaint.Status.CLOSED)
        self.client.login(username="student1", password="Test@12345")
        response = self.client.get(reverse("complaints:api_list"), {"status": "NEW"})
        self.assertEqual(json.loads(response.content)["count"], 1)

    def test_admin_can_assign_over_ajax(self):
        complaint = self.make_complaint()
        self.client.login(username="admin1", password="Test@12345")
        response = self.client.post(
            reverse("complaints:api_assign", args=[complaint.pk]),
            {"staff_id": self.staff.pk},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(json.loads(response.content)["ok"])
        complaint.refresh_from_db()
        self.assertEqual(complaint.assigned_to, self.staff)

    def test_student_cannot_use_the_assign_endpoint(self):
        complaint = self.make_complaint()
        self.client.login(username="student1", password="Test@12345")
        response = self.client.post(
            reverse("complaints:api_assign", args=[complaint.pk]),
            {"staff_id": self.staff.pk},
        )
        self.assertEqual(response.status_code, 302)   # bounced to their dashboard
        complaint.refresh_from_db()
        self.assertIsNone(complaint.assigned_to)

    def test_api_rejects_get_where_post_is_required(self):
        complaint = self.make_complaint()
        self.client.login(username="admin1", password="Test@12345")
        response = self.client.get(
            reverse("complaints:api_assign", args=[complaint.pk])
        )
        self.assertEqual(response.status_code, 405)

    def test_priority_endpoint_rejects_an_invalid_value(self):
        complaint = self.make_complaint()
        self.client.login(username="admin1", password="Test@12345")
        response = self.client.post(
            reverse("complaints:api_priority", args=[complaint.pk]),
            {"priority": "SUPER_URGENT"},
        )
        self.assertEqual(response.status_code, 400)

    def test_staff_status_endpoint_requires_a_note_when_resolving(self):
        complaint = self.make_complaint(
            status=Complaint.Status.IN_PROGRESS, assigned_to=self.staff
        )
        self.client.login(username="staff1", password="Test@12345")
        response = self.client.post(
            reverse("complaints:api_set_status", args=[complaint.pk]),
            {"status": "RESOLVED", "note": "ok"},
        )
        self.assertEqual(response.status_code, 400)


class SecurityTests(BaseSetUp):

    def test_password_is_stored_hashed(self):
        """The database must never contain a readable password."""
        self.assertNotEqual(self.student.password, "Test@12345")
        self.assertTrue(self.student.password.startswith("pbkdf2_"))

    def test_post_without_csrf_token_is_rejected(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.login(username="student1", password="Test@12345")
        response = csrf_client.post(reverse("complaints:create"), {
            "category": self.category.pk,
            "title": "Ceiling fan not working",
            "description": "The fan in room 101 has stopped working entirely.",
            "location": "Block A, Room 101",
        })
        self.assertEqual(response.status_code, 403)

    def test_student_cannot_set_their_own_priority_through_the_form(self):
        """Fields absent from the form cannot be injected via extra POST data."""
        self.client.login(username="student1", password="Test@12345")
        self.client.post(reverse("complaints:create"), {
            "category": self.category.pk,
            "title": "Ceiling fan not working",
            "description": "The fan in room 101 has stopped working entirely.",
            "location": "Block A, Room 101",
            "priority": "CRITICAL",
            "status": "RESOLVED",
            "assigned_to": self.staff.pk,
        })
        complaint = Complaint.objects.get()
        self.assertEqual(complaint.priority, "HIGH")      # from the category
        self.assertEqual(complaint.status, "NEW")
        self.assertIsNone(complaint.assigned_to)

    def test_logout_requires_post(self):
        self.client.login(username="student1", password="Test@12345")
        self.client.get(reverse("accounts:logout"))
        # Still logged in: a GET must not be able to log anyone out.
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 200)
