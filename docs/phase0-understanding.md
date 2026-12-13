# SunoCampus — Phase 0: Problem Understanding & Scope

## 1. Problem Statement
Complaints in a college are currently *messages*, not *tracked records with an owner and a state*.
Informal channels (WhatsApp, email, phone, verbal, registers) store communication but not state:
there is no field anywhere that records `status`, `assigned_to`, or `history`.

## 2. Root Causes
1. No single intake point (6+ uncoordinated channels)
2. No ownership model (nobody is formally assigned)
3. No state machine (a complaint has no recorded lifecycle)

## 3. Stakeholders
| Stakeholder | Pain |
|---|---|
| Student | No visibility; must chase humans |
| Staff / technician | Unordered verbal tasks; no proof of work |
| Dept head / warden | No view of workload or backlog |
| Admin / management | No data for decisions |

## 4. Current (Manual) System — key flaw
No feedback path returns to the student. Information flows one way and stops.

## 5. Problems with the Current System
No tracking; loss of complaints; no accountability; duplicates; no prioritisation;
no history; no transparency; no measurement; no proof of resolution.

## 6. Problem -> Mechanism -> Implementation Mapping
| Problem | Mechanism | Implementation |
|---|---|---|
| No tracking | Complaint ID + status | Complaint.id, Complaint.status |
| Loss | Persistent storage | MySQL table |
| No accountability | Explicit assignment | Complaint.assigned_to (FK to Staff) |
| No prioritisation | Priority field + sorted queues | Complaint.priority |
| No history | Audit log of state changes | StatusHistory table |
| No transparency | Live status visible to owner | Student dashboard |
| No measurement | Aggregate queries | Admin dashboard (ORM aggregates) |
| No proof of work | Resolution notes | Complaint.resolution_note |
| Duplicates | Category + location grouping | Filters (full dedup = future scope) |

## 7. Scope — IN
- Auth: student registration, login/logout, sessions, 3 roles, role-based access control
- Complaints: create (category, title, description, location, optional image), list own,
  track status, cancel while NEW
- Staff: assigned queue, status updates, resolution notes, mark resolved
- Admin: manage users/departments/categories, view all, assign, set priority, statistics
- Feedback: rating (1-5) + comment after resolution
- Tech demos: Bootstrap responsive UI, JS validation, AJAX + JSON, Django MVT/ORM/Admin,
  MySQL, CSRF, password hashing, authorization checks

## 8. Scope — OUT (with reasons)
| Excluded | Reason |
|---|---|
| Email / SMS notifications | External SMTP dependency; in-app notifications teach the same concept |
| Mobile app | Responsive web is sufficient; separate project |
| Real-time chat / WebSockets | Out of syllabus; AJAX demonstrates async updates |
| Payments | No business reason |
| Multi-college tenancy | High complexity, no educational return |
| AI auto-categorisation | Explicit future scope; this is a Web Technology project |
| Anonymous complaints | Conflicts with tracking + feedback loop, the system's core value |
| Node.js / AngularJS in production code | Would duplicate Django's role; taught as separate exercises |

## 9. Roles (FINAL)
Exactly three: Student, Staff, Admin.
Rationale: add a role only when it needs capabilities no existing role has. A warden/HOD is a
filtered admin view, not a new role. Extra roles multiply dashboards, permissions and tests.

## 10. Core Workflow
Student registers/logs in -> submits complaint (NEW) -> Admin assigns + sets priority (ASSIGNED)
-> Staff picks up (IN_PROGRESS) -> Staff resolves with notes (RESOLVED) -> Student gives feedback
-> complaint CLOSED. Student can track status at every step.

## 11. Architecture Vision (three-tier)
Browser (HTML/CSS/Bootstrap/JS) --HTTP + AJAX/JSON--> Django (URLs/Views/Models/Templates)
--ORM/SQL--> MySQL.

## 12. Real-World Category
SunoCampus is a *ticketing system*: same domain model as Jira, ServiceNow, Zendesk, Freshdesk,
and municipal grievance portals (ticket -> category -> assignment -> state machine -> priority
-> resolution -> feedback).

---
Status: Phase 0 drafted. Pending confirmation of understanding before Phase 1 (Requirements).
