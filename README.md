# SunoCampus

**A College Complaint & Service Request Management System**

Report it. Track it. Get it fixed.

SunoCampus replaces scattered WhatsApp messages, emails and phone calls with a
single system where every complaint has a **tracking reference**, an **owner**,
a **status** and a **full audit trail**.

---

## Technology stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, Bootstrap 5, JavaScript (ES6), Bootstrap Icons |
| Backend | Python 3.11, Django 5.0 (MVT architecture) |
| Database | MySQL 8 (SQLite fallback for development) |
| Data exchange | JSON over AJAX (`fetch`) |
| Media | Pillow (image uploads) |

---

## Quick start

From the project folder (`D:\DATA\sunocampus-project`):

```bash
venv\Scripts\activate
```

```bash
python manage.py runserver
```

Then open <http://127.0.0.1:8000/>.

The database already contains demonstration data. If you ever need to rebuild
it from scratch:

```bash
python manage.py migrate
```

```bash
python manage.py seed_data
```

### Setting up on a different machine

```bash
python -m venv venv
```

```bash
venv\Scripts\python.exe -m pip install -r requirements.txt
```

```bash
venv\Scripts\python.exe manage.py migrate
```

```bash
venv\Scripts\python.exe manage.py seed_data
```

---

## Demonstration accounts

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `Admin@2026` |
| Staff (Electrical) | `r.kumar` | `Staff@2026` |
| Staff (Plumbing) | `s.das` | `Staff@2026` |
| Staff (IT) | `n.joshi` | `Staff@2026` |
| Staff (Housekeeping) | `p.mehta` | `Staff@2026` |
| Student | `aarav.sharma` | `Student@2026` |
| Student | `diya.patel` | `Student@2026` |

All staff accounts use `Staff@2026`; all student accounts use `Student@2026`.
Full lists are in `complaints/management/commands/seed_data.py`.

---

## Switching to MySQL

The project is written for MySQL and falls back to SQLite only so it runs on a
machine without a database server. To use MySQL:

1. Install MySQL Server 8 and start the service.
2. Create the database:

```sql
CREATE DATABASE sunocampus_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

3. Edit `.env`:

```
DB_ENGINE=mysql
DB_NAME=sunocampus_db
DB_USER=root
DB_PASSWORD=your_password
DB_HOST=127.0.0.1
DB_PORT=3306
```

4. Build the tables and reload the demo data:

```bash
python manage.py migrate
```

```bash
python manage.py seed_data
```

The `mysqlclient` driver is already installed in the virtual environment.
The full MySQL schema, with an explanation of every table and foreign key, is
in [`docs/schema_mysql.sql`](docs/schema_mysql.sql).

---

## Running the tests

```bash
python manage.py test
```

47 tests cover the state machine, authorization rules, forms, the complaint
workflow, the JSON endpoints and the security controls.

---

## Project structure

```
sunocampus-project/
├── manage.py                  Django's command-line entry point
├── requirements.txt
├── .env                       Local configuration (never committed)
│
├── sunocampus/                Project configuration
│   ├── settings.py            Apps, database, auth, static/media paths
│   ├── urls.py                Root URL switchboard
│   └── wsgi.py                Web-server entry point
│
├── accounts/                  Users, roles, departments, profiles, auth
│   ├── models.py              User, Department, StudentProfile, StaffProfile
│   ├── forms.py               Registration, login, profile, staff creation
│   ├── views.py               Auth views + admin user management
│   ├── decorators.py          Role-based access control
│   ├── admin.py
│   └── urls.py
│
├── complaints/                The core domain
│   ├── models.py              Category, Complaint, StatusHistory,
│   │                          Feedback, Notification
│   ├── services.py            Status transitions, assignment, notifications
│   ├── forms.py               Complaint, staff update, feedback, filters
│   ├── views.py               Page views + AJAX/JSON endpoints
│   ├── tests.py               47 automated tests
│   ├── admin.py
│   ├── urls.py
│   └── management/commands/seed_data.py
│
├── dashboard/                 Role dashboards, statistics, notifications
│   ├── views.py
│   ├── context_processors.py  Unread-notification count for every template
│   └── urls.py
│
├── templates/                 All HTML
│   ├── base.html              Navbar, notification bell, messages, footer
│   ├── landing.html
│   ├── accounts/              login, register, profile, users, departments
│   ├── complaints/            create, lists, detail, feedback, categories
│   └── dashboard/             student, staff, admin, notifications
│
├── static/
│   ├── css/style.css
│   └── js/
│       ├── main.js            CSRF-aware AJAX helper, notifications, toasts
│       ├── validation.js      Client-side form validation
│       ├── dashboard.js       Live statistics
│       └── complaints.js      Live filtering, assignment, status updates
│
├── media/                     Uploaded complaint photographs
└── docs/
    ├── phase0-understanding.md
    └── schema_mysql.sql
```

---

## Architecture

```
        ┌───────────────────────────────────────┐
        │            BROWSER                    │
        │  HTML + CSS + Bootstrap + JavaScript  │
        └───────────────┬───────────────────────┘
                        │ HTTP (GET / POST)
                        │ AJAX -> JSON
                        ▼
        ┌───────────────────────────────────────┐
        │              DJANGO                   │
        │  urls.py -> views.py -> models.py     │
        │              -> templates             │
        │            (MVT architecture)         │
        └───────────────┬───────────────────────┘
                        │ Django ORM -> SQL
                        ▼
        ┌───────────────────────────────────────┐
        │              MySQL                    │
        └───────────────────────────────────────┘
```

---

## Complaint lifecycle

```
   NEW ──► ASSIGNED ──► IN_PROGRESS ──► RESOLVED ──► CLOSED
    │           │             ▲             │
    │           │             └─────────────┘  (student reopens)
    │           │
    ├──► CANCELLED  (student withdraws, only while NEW)
    └──► REJECTED   (duplicate / invalid / not our responsibility)
```

Legal transitions are declared once, in `Complaint.ALLOWED_TRANSITIONS`, and
every status change goes through `complaints/services.py:change_status()`, which
validates the move, stamps the right timestamp, writes an audit-log row and
sends the notifications. No view is allowed to change a status directly.

---

## What each role can do

**Student** — register, log in, submit a complaint (category, title, location,
description, optional photo), track live status, withdraw a complaint before
work starts, reopen a resolution they disagree with, rate a resolution.

**Staff** — see a prioritised queue of assigned work, claim unassigned
complaints in their own department, start work, resolve with a mandatory note,
reject, and see their average student rating.

**Admin** — see every complaint, assign to staff (AJAX), change priority (AJAX),
reject, manage users, departments and categories, and view live statistics:
status breakdown, top categories, load per department, average resolution time
and average rating.

---

## Where each syllabus topic appears

| Module | Topic | Where it lives |
|---|---|---|
| 1 | HTML, tables, lists, links, navigation | All templates; `base.html` navbar |
| 2 | CSS, selectors, box model, layout | `static/css/style.css` |
| 3 | JavaScript, DOM, events, validation | `static/js/validation.js`, `complaints.js` |
| 4 | Bootstrap grid, cards, forms, modals, alerts | Every template |
| 5 | Python web programming, GET/POST, request/response | All `views.py` |
| 6 | MySQL, CRUD, SQL, connectivity | `settings.py`, `docs/schema_mysql.sql` |
| 7 | JSON, AJAX | `views.py` `*_api` endpoints, `static/js/` |
| 9 | Django MVT, models, views, templates, URLs, ORM, admin | Whole project |

Module 8 (Node.js, AngularJS) is deliberately **not** used in the application:
both would duplicate work Django already does. They are better demonstrated as
small standalone examples than bolted onto a working Django project.

---

## Security measures implemented

- **Password hashing** — PBKDF2 with a per-user salt; the database never stores
  a readable password.
- **CSRF protection** — enabled on every POST, including AJAX (the JavaScript
  sends the `X-CSRFToken` header).
- **SQL injection prevention** — every query goes through the Django ORM, which
  parameterises values. There is no hand-built SQL string anywhere.
- **Authorization** — `accounts/decorators.py` enforces role rules; a student
  requesting another student's complaint gets HTTP 403.
- **Mass-assignment prevention** — `status`, `priority` and `assigned_to` are
  absent from the student's form, so they cannot be injected via extra POST
  fields (there is a test for exactly this).
- **Session security** — HttpOnly session cookie, session key rotated on login,
  8-hour expiry, `X-Frame-Options: DENY`.
- **Upload validation** — file size and content type checked on the server, not
  only by the browser's `accept` attribute.
- **Logout requires POST** — a GET logout would let another site log you out.

This is student-project hardening, not a professional security audit. Before
any real deployment the system would need a proper review, HTTPS, `DEBUG=False`
and a fresh `SECRET_KEY`.
