"""
Custom management command: python manage.py seed_data

Fills an empty database with departments, categories, users and a realistic
spread of complaints so the system can be demonstrated immediately.

A management command is the right place for this kind of one-off script: it
runs inside Django, so it has the ORM and settings available, and it can be
re-run safely because every create is guarded by get_or_create().
"""

import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Department, StaffProfile, StudentProfile, User
from complaints.models import Category, Complaint, Feedback, StatusHistory

DEPARTMENTS = [
    ("Hostel Administration", "HOST", "Rooms, furniture, mess and hostel facilities"),
    ("Electrical Maintenance", "ELEC", "Lighting, fans, wiring and power supply"),
    ("Plumbing & Water", "WATR", "Water supply, taps, drainage and sanitation"),
    ("IT & Networking", "IT", "Wi-Fi, campus network, computer labs"),
    ("Housekeeping", "HKPG", "Cleaning, waste disposal and hygiene"),
    ("Civil & Infrastructure", "CIVL", "Buildings, furniture, roads and repairs"),
    ("Security", "SECR", "Campus safety, access control and lost property"),
]

CATEGORIES = [
    ("Electricity", "ELEC", "bi-lightning-charge", "HIGH",
     "Power cuts, faulty fans, lights and sockets"),
    ("Water Supply", "WATR", "bi-droplet", "HIGH",
     "No water, leaking taps, drainage problems"),
    ("Internet / Wi-Fi", "IT", "bi-wifi", "MEDIUM",
     "Campus Wi-Fi and network connectivity"),
    ("Hostel Room", "HOST", "bi-house-door", "MEDIUM",
     "Room furniture, doors, windows and fittings"),
    ("Mess & Canteen", "HOST", "bi-cup-hot", "MEDIUM",
     "Food quality, hygiene and mess timings"),
    ("Cleanliness", "HKPG", "bi-trash", "MEDIUM",
     "Waste, unclean washrooms and common areas"),
    ("Classroom", "CIVL", "bi-easel", "MEDIUM",
     "Projectors, benches, boards and classroom facilities"),
    ("Laboratory", "CIVL", "bi-beaker", "HIGH",
     "Lab equipment, safety and consumables"),
    ("Library", "CIVL", "bi-book", "LOW",
     "Books, reading rooms and library services"),
    ("Security", "SECR", "bi-shield-check", "CRITICAL",
     "Safety concerns, theft and access control"),
    ("Infrastructure", "CIVL", "bi-building", "MEDIUM",
     "Buildings, roads, lifts and general repairs"),
    ("Other", "HOST", "bi-three-dots", "LOW",
     "Anything that does not fit the categories above"),
]

STUDENTS = [
    ("aarav.sharma", "Aarav", "Sharma", "2023CS001", "B.Tech CSE", 3, "Block A", "204"),
    ("diya.patel", "Diya", "Patel", "2023EC014", "B.Tech ECE", 3, "Block C", "112"),
    ("rohan.verma", "Rohan", "Verma", "2022ME045", "B.Tech ME", 4, "Block B", "308"),
    ("ananya.iyer", "Ananya", "Iyer", "2024CS102", "B.Tech CSE", 2, "Block C", "017"),
    ("kabir.singh", "Kabir", "Singh", "2023CE022", "B.Tech Civil", 3, "Block A", "121"),
    ("meera.nair", "Meera", "Nair", "2024IT077", "B.Tech IT", 2, "Block D", "233"),
]

STAFF = [
    ("r.kumar", "Ramesh", "Kumar", "EMP1001", "ELEC", "Senior Electrician"),
    ("s.das", "Sunil", "Das", "EMP1002", "WATR", "Plumbing Supervisor"),
    ("n.joshi", "Neha", "Joshi", "EMP1003", "IT", "Network Engineer"),
    ("p.mehta", "Priya", "Mehta", "EMP1004", "HKPG", "Housekeeping Supervisor"),
    ("a.khan", "Arif", "Khan", "EMP1005", "HOST", "Hostel Caretaker"),
    ("v.rao", "Vikram", "Rao", "EMP1006", "CIVL", "Maintenance Engineer"),
]

COMPLAINTS = [
    ("Electricity", "Ceiling fan not working in room B-308",
     "The ceiling fan stopped working two days ago. It makes a humming sound but "
     "the blades do not move at all. The room gets very hot in the afternoon.",
     "Hostel Block B, Room 308"),
    ("Electricity", "Corridor lights fused on the second floor",
     "Four tube lights in the second floor corridor have been fused for over a "
     "week. The corridor is completely dark after 7 pm which is unsafe.",
     "Academic Block, Second Floor Corridor"),
    ("Water Supply", "No water supply in Block C washrooms since morning",
     "There has been no water in the Block C washrooms since 6 am today. Around "
     "forty students on this floor are affected.",
     "Hostel Block C, Ground Floor Washroom"),
    ("Water Supply", "Tap leaking continuously in the mess washing area",
     "The third tap in the mess hand-washing area does not close fully and water "
     "runs continuously. A large amount of water is being wasted every day.",
     "Central Mess, Washing Area"),
    ("Internet / Wi-Fi", "Wi-Fi keeps disconnecting in the library reading hall",
     "The campus Wi-Fi disconnects every few minutes in the first floor reading "
     "hall. It reconnects on its own but online classes keep dropping.",
     "Central Library, First Floor Reading Hall"),
    ("Internet / Wi-Fi", "No network coverage in hostel Block D top floor",
     "There is almost no Wi-Fi signal on the fourth floor of Block D. We have to "
     "walk down two floors to attend online sessions.",
     "Hostel Block D, Fourth Floor"),
    ("Hostel Room", "Broken window latch in room A-204",
     "The window latch in my room is broken and the window does not stay closed. "
     "Rain water comes in during the night and it is also a safety concern.",
     "Hostel Block A, Room 204"),
    ("Hostel Room", "Study table drawer damaged and unusable",
     "The bottom drawer of the study table is broken at the rail and falls out "
     "whenever it is opened. It needs repair or replacement.",
     "Hostel Block C, Room 112"),
    ("Cleanliness", "Garbage not collected behind the canteen for four days",
     "The garbage bins behind the canteen have not been emptied for four days. "
     "There is a strong smell and stray animals are gathering there.",
     "Behind the Main Canteen"),
    ("Cleanliness", "Washroom on the first floor needs urgent cleaning",
     "The first floor washroom in the academic block has not been cleaned since "
     "yesterday morning. It is currently unusable.",
     "Academic Block, First Floor Washroom"),
    ("Classroom", "Projector not switching on in lecture hall LH-3",
     "The projector in LH-3 does not power on. The indicator light is off even "
     "though the wall socket is working. Two classes were affected today.",
     "Academic Block, Lecture Hall LH-3"),
    ("Classroom", "Several benches broken in classroom 214",
     "Three benches in classroom 214 have broken supports and wobble badly. "
     "Students at the back have nowhere proper to sit.",
     "Academic Block, Room 214"),
    ("Laboratory", "Fume hood not working in the chemistry laboratory",
     "The exhaust fan of the fume hood in the chemistry lab is not working. "
     "Practical sessions involving volatile chemicals cannot be conducted safely.",
     "Science Block, Chemistry Laboratory"),
    ("Library", "Air conditioning not cooling in the reference section",
     "The air conditioner in the reference section runs but does not cool. The "
     "section becomes uncomfortable in the afternoon.",
     "Central Library, Reference Section"),
    ("Security", "Main gate side entrance left unlocked at night",
     "The side entrance near the main gate was found unlocked at 11 pm on two "
     "consecutive nights. Anyone can enter the campus through it.",
     "Main Gate, Side Entrance"),
    ("Mess & Canteen", "Food quality has dropped in the evening meal",
     "For the past week the evening meal has been served cold and the vegetables "
     "appear stale. Several students have complained of stomach upset.",
     "Central Mess"),
    ("Infrastructure", "Large pothole on the road near the sports complex",
     "There is a deep pothole on the approach road to the sports complex. Two "
     "cyclists have already fallen there after dark.",
     "Approach Road, Sports Complex"),
    ("Electricity", "Frequent power trips in the computer laboratory",
     "The power in computer lab 2 trips three or four times a day. Unsaved work "
     "is lost every time and it may damage the machines.",
     "Academic Block, Computer Laboratory 2"),
]

RESOLUTION_NOTES = [
    "Replaced the faulty capacitor and tested the unit. Working normally now.",
    "Cleared the blockage and replaced the damaged washer. Checked for leaks.",
    "Reset the access point and updated its firmware. Signal verified on site.",
    "Repaired the fitting and tightened all fixings. Inspected by the supervisor.",
    "Cleaned the area thoroughly and added it to the daily cleaning schedule.",
    "Replaced the damaged part from stores and confirmed with the complainant.",
]

FEEDBACK_COMMENTS = [
    "Fixed quickly, thank you.",
    "Took a few days but the work was done properly.",
    "Good response from the staff.",
    "Resolved, though it could have been faster.",
    "Very satisfied with how this was handled.",
    "",
]


class Command(BaseCommand):
    help = "Populate the database with demonstration data for SunoCampus."

    def add_arguments(self, parser):
        parser.add_argument(
            "--flush-complaints",
            action="store_true",
            help="Delete existing complaints before seeding.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        self.stdout.write(self.style.MIGRATE_HEADING("Seeding SunoCampus data..."))

        if options["flush_complaints"]:
            Complaint.objects.all().delete()
            self.stdout.write("  Existing complaints deleted.")

        departments = self._create_departments()
        categories = self._create_categories(departments)
        admin = self._create_admin()
        staff = self._create_staff(departments)
        students = self._create_students()
        self._create_complaints(categories, students, staff, admin)

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Done. Demonstration accounts:"))
        self.stdout.write("  Admin    admin      / Admin@2026")
        self.stdout.write("  Staff    r.kumar    / Staff@2026")
        self.stdout.write("  Student  aarav.sharma / Student@2026")
        self.stdout.write("")
        self.stdout.write("  All staff and student accounts use the same pattern.")

    # -- builders ---------------------------------------------------------

    def _create_departments(self):
        result = {}
        for name, code, description in DEPARTMENTS:
            department, created = Department.objects.get_or_create(
                code=code,
                defaults={"name": name, "description": description},
            )
            result[code] = department
            if created:
                self.stdout.write(f"  Department: {name}")
        return result

    def _create_categories(self, departments):
        result = {}
        for name, dept_code, icon, priority, description in CATEGORIES:
            category, created = Category.objects.get_or_create(
                name=name,
                defaults={
                    "department": departments[dept_code],
                    "icon": icon,
                    "default_priority": priority,
                    "description": description,
                },
            )
            result[name] = category
            if created:
                self.stdout.write(f"  Category: {name}")
        return result

    def _create_admin(self):
        admin = User.objects.filter(username="admin").first()
        if admin is None:
            admin = User.objects.create_superuser(
                username="admin",
                email="admin@sunocampus.edu",
                password="Admin@2026",
                first_name="System",
                last_name="Administrator",
                role=User.Role.ADMIN,
            )
            self.stdout.write("  Admin account created.")
        return admin

    def _create_staff(self, departments):
        members = []
        for username, first, last, emp_id, dept_code, designation in STAFF:
            user = User.objects.filter(username=username).first()
            if user is None:
                user = User.objects.create_user(
                    username=username,
                    email=f"{username}@sunocampus.edu",
                    password="Staff@2026",
                    first_name=first,
                    last_name=last,
                    role=User.Role.STAFF,
                )
                StaffProfile.objects.create(
                    user=user,
                    employee_id=emp_id,
                    department=departments[dept_code],
                    designation=designation,
                )
                self.stdout.write(f"  Staff: {first} {last} ({dept_code})")
            members.append(user)
        return members

    def _create_students(self):
        members = []
        for username, first, last, roll, course, year, block, room in STUDENTS:
            user = User.objects.filter(username=username).first()
            if user is None:
                user = User.objects.create_user(
                    username=username,
                    email=f"{username}@student.sunocampus.edu",
                    password="Student@2026",
                    first_name=first,
                    last_name=last,
                    role=User.Role.STUDENT,
                )
                StudentProfile.objects.create(
                    user=user,
                    roll_number=roll,
                    course=course,
                    year_of_study=year,
                    hostel_block=block,
                    room_number=room,
                )
                self.stdout.write(f"  Student: {first} {last} ({roll})")
            members.append(user)
        return members

    def _create_complaints(self, categories, students, staff, admin):
        if Complaint.objects.exists():
            self.stdout.write("  Complaints already present - skipping.")
            return

        # A realistic spread of outcomes rather than everything in one state.
        outcomes = (
            ["NEW"] * 4 + ["ASSIGNED"] * 3 + ["IN_PROGRESS"] * 3
            + ["RESOLVED"] * 3 + ["CLOSED"] * 4 + ["REJECTED"]
        )
        random.shuffle(outcomes)
        now = timezone.now()

        for index, (category_name, title, description, location) in enumerate(COMPLAINTS):
            category = categories[category_name]
            student = students[index % len(students)]
            target = outcomes[index % len(outcomes)]
            created = now - timedelta(days=random.randint(1, 30),
                                      hours=random.randint(0, 23))

            complaint = Complaint(
                student=student,
                category=category,
                title=title,
                description=description,
                location=location,
                priority=category.default_priority,
                status=Complaint.Status.NEW,
            )
            complaint.save()
            # created_at is auto_now_add, so it must be overwritten afterwards.
            Complaint.objects.filter(pk=complaint.pk).update(created_at=created)
            complaint.refresh_from_db()

            StatusHistory.objects.create(
                complaint=complaint, old_status="", new_status="NEW",
                changed_by=student, note="Complaint submitted.",
            )

            if target == "NEW":
                continue

            # Assign to a staff member from the right department.
            candidates = [
                s for s in staff
                if s.department and s.department.id == category.department_id
            ] or staff
            handler = random.choice(candidates)

            assigned_at = created + timedelta(hours=random.randint(2, 24))
            complaint.assigned_to = handler
            complaint.assigned_at = assigned_at
            complaint.status = Complaint.Status.ASSIGNED
            complaint.save()
            StatusHistory.objects.create(
                complaint=complaint, old_status="NEW", new_status="ASSIGNED",
                changed_by=admin, note=f"Assigned to {handler.display_name}.",
            )

            if target == "ASSIGNED":
                continue

            if target == "REJECTED":
                complaint.status = Complaint.Status.REJECTED
                complaint.save()
                StatusHistory.objects.create(
                    complaint=complaint, old_status="ASSIGNED", new_status="REJECTED",
                    changed_by=admin,
                    note="Rejected: duplicate of an existing complaint for the same issue.",
                )
                continue

            started_at = assigned_at + timedelta(hours=random.randint(2, 30))
            complaint.status = Complaint.Status.IN_PROGRESS
            complaint.save()
            StatusHistory.objects.create(
                complaint=complaint, old_status="ASSIGNED", new_status="IN_PROGRESS",
                changed_by=handler, note="Inspected the site, work has started.",
            )

            if target == "IN_PROGRESS":
                continue

            resolved_at = started_at + timedelta(hours=random.randint(3, 60))
            note = random.choice(RESOLUTION_NOTES)
            complaint.status = Complaint.Status.RESOLVED
            complaint.resolved_at = resolved_at
            complaint.resolution_note = note
            complaint.save()
            StatusHistory.objects.create(
                complaint=complaint, old_status="IN_PROGRESS", new_status="RESOLVED",
                changed_by=handler, note=note,
            )

            if target == "RESOLVED":
                continue

            rating = random.choice([5, 5, 4, 4, 4, 3])
            Feedback.objects.create(
                complaint=complaint,
                rating=rating,
                comment=random.choice(FEEDBACK_COMMENTS),
            )
            complaint.status = Complaint.Status.CLOSED
            complaint.closed_at = resolved_at + timedelta(hours=random.randint(1, 20))
            complaint.save()
            StatusHistory.objects.create(
                complaint=complaint, old_status="RESOLVED", new_status="CLOSED",
                changed_by=complaint.student,
                note=f"Closed by the student with a rating of {rating}/5.",
            )

        self.stdout.write(f"  {Complaint.objects.count()} complaints created.")
