# Smart Student Buddy – Your AI-Powered Student Assistant

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.0%2B-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/Database-SQLite3-003B57?logo=sqlite&logoColor=white)
![Chart.js](https://img.shields.io/badge/Charts-Chart.js%204.4-FF6384?logo=chartdotjs&logoColor=white)
![Gemini AI](https://img.shields.io/badge/AI-Gemini%20API%20%2B%20Offline%20Fallback-4285F4?logo=googlegemini&logoColor=white)
![PWA](https://img.shields.io/badge/PWA-Service%20Worker-5A0FC8)

A modular, local-first student productivity and academic management platform built with **Flask**, **SQLite**, **vanilla HTML/CSS/JavaScript**, **Chart.js**, **Web Notifications & PWA Service Worker**, and **backend Gemini API integration**.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Key Features](#key-features)
- [Screenshots](#screenshots)
- [Technology Stack](#technology-stack)
- [Project Architecture](#project-architecture)
- [Installation Guide](#installation-guide)
- [Running the Application](#running-the-application)
- [Project Folder Structure](#project-folder-structure)
- [Configuration](#configuration)
- [Future Improvements](#future-improvements)
- [Contribution](#contribution)
- [License](#license)

---

## Project Overview

**Smart Student Buddy** brings daily planning, deep-focus timing, wellness breaks, academic tracking, and AI-guided study advice into one unified workspace backed by a local SQLite database.

Instead of scattering tasks, lecture notes, attendance logs, and exam schedules across separate tools, every module in Smart Student Buddy reads from and writes to the same SQLite store (`database/student_buddy.db`). When you log focus sessions, schedule tasks, or add exam and assignment deadlines, your analytics, notifications, spaced-repetition reviews, and AI Study Assistant recommendations update automatically.

---

## Key Features

### 1. Student Dashboard (`/`)
- Personalized welcome banner with live local date/time clock and **Quick Add Task** modal.
- Real-time summary cards for **Today's Study Hours**, **Completed Tasks**, **Pending Tasks**, and **Study Progress %**.
- **Weekly Study Hours** bar chart powered by Chart.js (`Mon–Sun`) and subject progress breakdown.
- Persistent **Light / Dark theme** toggle stored in browser `localStorage` with system-preference fallback.

### 2. Task Management (`/tasks`)
- Create, edit, complete/reopen, and delete study tasks via RESTful endpoints (`/api/tasks`).
- Priority levels (`High`, `Medium`, `Low`), optional deadline dates, subject tags, and notes.
- Search by keyword and filter by completion status, priority, or date.
- Built-in **time-slot overlap protection** so newly scheduled or edited tasks cannot silently collide with existing tasks.

### 3. Smart Timetable (`/timetable`)
- Switch between **Daily**, **Weekly**, and **Calendar** views.
- Drag-and-drop or manually reschedule tasks across dates and time slots (`/api/timetable/reschedule/<id>`) with conflict detection alerts.
- **Smart Schedule Generator** (`/api/timetable/smart-schedule`) automatically arranges study blocks within your chosen time window (`30`, `45`, or longer blocks) prioritized by urgency while inserting reserved break blocks (`timetable_breaks`) without overlaps.

### 4. Focus Timer – Focus Room (`/focus`)
- Study presets for **25 min Pomodoro**, **50 min Deep Work**, and **Custom (1–180 min)** sessions.
- Start, pause, resume, complete, stop early, and reset controls persisted in SQLite (`focus_sessions` and `focus_pauses`).
- **Timestamp-driven restoration**: active and paused timers survive page refreshes and calculate only active study seconds (excluding paused intervals).
- Automatically suggests a **5, 10, or 15 minute** break with wellness reminders upon completing a session.

### 5. Break Manager (`/breaks`)
- Structured **5 min Short**, **10 min Standard**, and **15 min Long** break countdowns persisted in SQLite (`break_sessions`).
- Interactive **Water & Stretching Reminders** checklist (`hydration_done`, `stretch_done`).
- Break durations are tracked separately and are never counted toward active study hours.

### 6. Smart Notifications & Deadlines (`/notifications`)
- Browser **Web Notifications API** integration paired with a root-scoped PWA Service Worker (`/sw.js`) and Web App Manifest (`/manifest.webmanifest`).
- Synthesized **Web Audio API** sound alerts (`chime`, `bell`, `alarm`, `soft`) and **Vibration API** haptics on supported devices.
- Configurable task lead times, missed-task alerts, break-end alerts, deadline lead hours, and repeat alarm intervals saved in `notification_settings`.
- Deduplicated alert history (`notification_events`) with quick actions: **Snooze**, **Start Task**, **Mark Completed**, and **Dismiss**.
- Dedicated **Exam & Assignment Deadlines** manager (`deadline_items`).

> **Browser Notification Note:** Because alerts are driven locally without a remote Web Push (`VAPID`) server, polling and audio run while at least one Smart Student Buddy tab is open. When you reopen a closed browser, the app immediately evaluates SQLite and surfaces missed tasks and approaching deadlines. Browsers also require one user click (such as **Unlock & Test Sound**) before allowing Web Audio playback.

### 7. Study Time Analytics (`/analytics`)
- **Daily, Weekly, Monthly, and Subject** reports computed directly from SQLite focus sessions, break sessions, and tasks.
- Tracks active study time, break time, planned vs. actual hours, productivity percentage, and subject distribution (`Java`, `Python`, `DSA`, `OS`, `Other`).
- Interactive date navigation (`Prev Day`, `Today`, `Next Day`, date picker) and Chart.js visualizations.

### 8. AI Study Assistant (`/ai`)
- Server-side **Gemini API** integration (`gemini-2.5-flash` by default) grounded in your live SQLite context (`ai_engine/study_context.py`)—including pending/overdue tasks, upcoming deadlines, today's study time, weekly analytics, and recent focus sessions.
- **Automatic Offline Fallback:** If `GEMINI_API_KEY` is not set or the network is unavailable, `ai_engine/gemini_client.py` automatically runs a deterministic SQLite local analysis engine so every AI tool remains usable.
- Includes free-form chat plus dedicated quick actions:
  - *What Should I Study Now?* (`next_task`)
  - *AI Daily Timetable* (`daily_timetable`) & *AI Weekly Timetable* (`weekly_timetable`)
  - *Analyze Unfinished Tasks* (`unfinished_analysis`) & *Suggest Rescheduling* (`reschedule`)
  - *Divide Large Task* (`divide_task`)
  - *Recommend Revision Sessions* (`revision`) & *Exam Preparation Schedule* (`exam_prep`)
  - *Analyze Weekly Productivity* (`weekly_productivity`) & *Personalized Study Suggestions* (`personalized_tips`)
- Stores conversation history in `ai_conversations` with an option to clear history.

### 9. Exam Preparation (`/exams`)
- Track upcoming exams with live **days-left countdowns**, dates, times, and notes.
- Add syllabus topics per exam (`exam_topics`), toggle topic completion, and track syllabus completion percentage.
- Generate non-overlapping **exam revision timetables** directly into your task schedule (`/api/exams/<id>/revision-timetable`).

### 10. Spaced Revision Manager (`/revisions`)
- Enter any studied topic and date to automatically generate **+1 day**, **+3 day**, and **+7 day** spaced-repetition review schedules (`revision_topics` and `revision_schedules`).
- Filter reviews by `All`, `Pending`, or `Completed` and toggle completion.

### 11. Assignment Management (`/assignments`)
- Create and track coursework assignments with subject, due date/time, and rubric/submission notes.
- Filter by `All`, `Pending`, or `Completed`; pending assignments feed directly into the reminder engine and AI Study Assistant context.

### 12. Attendance Tracking (`/attendance`)
- Add subjects with customizable minimum attendance targets (default **75%**).
- Log `Present` or `Absent` records by date with optional notes (`attendance_records`).
- Calculates live attendance percentages and highlights subjects falling below their target threshold.

### 13. Notes Management (`/notes`)
- Create, edit, and delete subject-tagged study notes persisted in SQLite (`notes`).
- Filter notes by subject and search by keyword.

### 14. Achievements, Goals & System Settings (`/motivation`, `/settings`, `/health`)
- **Achievements & Goals (`/motivation`):** Balanced points system, daily & longest study streaks, configurable weekly goals (study hours, completed tasks, active days), achievement badges, and an optional opt-in friend leaderboard.
- **Settings & Diagnostics (`/settings`, `/health`):** Theme controls, shortcuts to notification and goal preferences, live SQLite schema/connection status, Gemini configuration status (API keys never leave the server), and a JSON health endpoint at `/health`.

---

## Screenshots

No application screenshots are currently committed in this repository.

Once you capture screenshots of the running application (for example, storing them in a `docs/screenshots/` folder), you can link them here:

| View | Planned Screenshot Location | Route |
| :--- | :--- | :--- |
| Student Dashboard (Light & Dark) | *Not yet added* | `/` |
| Smart Timetable & Smart Scheduler | *Not yet added* | `/timetable` |
| Focus Room & Break Manager | *Not yet added* | `/focus`, `/breaks` |
| Study Analytics | *Not yet added* | `/analytics` |
| AI Study Assistant | *Not yet added* | `/ai` |

---

## Technology Stack

| Layer | Technology | Details |
| :--- | :--- | :--- |
| **Backend** | Python 3.10+ & Flask (`>=3.0.0`) | Modular Blueprint architecture (`app.py`, `routes/*.py`), Jinja2 server-side rendering, JSON REST APIs |
| **Database** | SQLite 3 (`sqlite3` stdlib) | 20-table relational schema (`database/schema.sql`), request-scoped connections (`database/db.py`), repository modules (`database/*_repo.py`) |
| **Frontend** | HTML5, CSS3, Vanilla JavaScript | Custom responsive Light/Dark design system (`static/css/style.css`), modular ES scripts (`static/js/*.js`) |
| **Charts** | Chart.js `4.4.3` | Loaded via jsDelivr CDN (`templates/base.html`) for dashboard and analytics graphs |
| **PWA & Alerts** | Web APIs + Service Worker | `static/sw.js`, `/manifest.webmanifest`, Web Notifications API, Web Audio API, Vibration API, `localStorage` |
| **AI Engine** | Google Gemini REST API + Local Fallback | `urllib.request` client calling `gemini-2.5-flash` (`x-goog-api-key` header) with SQLite offline fallback |

---

## Project Architecture

Smart Student Buddy follows a layered monolithic MVC-style architecture where Flask serves both Jinja2 HTML views and JSON API endpoints backed by dedicated SQLite repositories:

```mermaid
flowchart LR
    subgraph Client ["Browser & PWA Layer"]
        UI["Jinja2 Templates + CSS<br/>(Light/Dark Theme)"]
        JS["Modular Vanilla JS<br/>(tasks, timetable, focus, analytics, ai)"]
        Charts["Chart.js 4.4.3"]
        SW["Service Worker (/sw.js)<br/>Web Notifications & Web Audio"]
    end

    subgraph Backend ["Flask Application (app.py)"]
        BP["8 Feature Blueprints<br/>(routes/*.py)"]
        Ctx["Study Context Builder<br/>(ai_engine/study_context.py)"]
        AI["GeminiStudyAssistant<br/>(ai_engine/gemini_client.py)"]
    end

    subgraph Storage ["Persistence & External Services"]
        Repos["SQLite Repositories<br/>(database/*_repo.py)"]
        DB[("SQLite Database<br/>database/student_buddy.db<br/>(20 Tables)")]
        Gemini["Google Gemini REST API<br/>(Optional, Server-Side Only)"]
    end

    UI --> JS
    JS --> Charts
    JS --> SW
    JS <-->|"HTML Pages & JSON REST APIs"| BP
    BP <--> Repos
    Repos <--> DB
    BP --> Ctx
    Ctx --> Repos
    BP --> AI
    AI -->|"When GEMINI_API_KEY set"| Gemini
    AI -.->|"Offline / Unconfigured Fallback"| Ctx
```

### How Components Communicate
1. **Browser -> Flask Blueprints:** Page routes render Jinja2 templates pre-populated with initial SQLite data; interactive actions send `fetch()` requests to `/api/*` endpoints.
2. **Blueprints -> Repositories:** Each blueprint in `routes/` delegates validation and queries to its corresponding repository in `database/`. Request-scoped SQLite connections are managed automatically via `database/db.py` (`g.db` + `teardown_appcontext`).
3. **AI Pipeline (`ai_engine/`):** When a user triggers `/api/ai/ask`, `build_student_context()` aggregates live pending/overdue tasks, exams, assignments, breaks, focus logs, and analytics from SQLite. `GeminiStudyAssistant` sends this context to the Gemini REST API if `GEMINI_API_KEY` is configured—or computes an immediate response locally from SQLite if unconfigured or offline—and saves the exchange to `ai_conversations`.
4. **Notification Loop:** `static/js/notifications.js` registers `/sw.js` and polls `/api/notifications/poll` to evaluate upcoming tasks, missed tasks, break completions, and deadlines, deduplicating events in SQLite across open tabs.

---

## Installation Guide

### Prerequisites
- **Python 3.10 or higher** (tested on Python 3.15.0)
- **pip** (included with Python)
- A modern web browser (Chrome, Edge, Firefox, or Safari)

### 1. Clone or Open the Repository

```bash
git clone <your-repository-url>
cd student
```

*(If you already have the project folder locally, `cd` into the project root directory, e.g. `cd /path/to/student`.)*

### 2. Create and Activate a Virtual Environment

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```cmd
python -m venv .venv
.venv\Scripts\activate.bat
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Initialize the SQLite Database

**macOS / Linux:**
```bash
.venv/bin/flask --app app init-db
```

**Windows:**
```powershell
.venv\Scripts\flask --app app init-db
```

*(Note: `create_app()` in `app.py` also runs `database.init_db()` on startup, and `schema.sql` uses `CREATE TABLE IF NOT EXISTS` so running `init-db` is safe and idempotent.)*

---

## Running the Application

### Recommended Command (Port `5050`)

Port `5050` is recommended on macOS to avoid conflicts with Control Center (AirPlay Receiver) on port `5000`.

**macOS / Linux:**
```bash
.venv/bin/flask --app app run --host 127.0.0.1 --port 5050
```

**Windows:**
```powershell
.venv\Scripts\flask --app app run --host 127.0.0.1 --port 5050
```

### Alternative: Direct Python Entry Point

You can also run `app.py` directly (defaults to port `5000` unless `PORT` is set):

```bash
PORT=5050 python app.py
```

### Verify It Is Running

1. Open **`http://127.0.0.1:5050/`** in your browser to view the Student Dashboard.
2. Open **`http://127.0.0.1:5050/health`** to verify the JSON health check:

```json
{
  "app": "Smart Student Buddy",
  "status": "ok",
  "database": {
    "healthy": true,
    "detail": "SQLite connected (schema v8)"
  }
}
```

*(If you ran an earlier schema version on an existing `student_buddy.db`, `app_metadata.schema_version` retains its initial value while `CREATE TABLE IF NOT EXISTS` ensures all 20 tables are present.)*

---

## Project Folder Structure

```text
student/
├── app.py                              # Flask app factory, dashboard, settings, /health & error handlers
├── config.py                           # Environment config & automatic .env loader
├── requirements.txt                    # Python dependencies (Flask>=3.0.0)
├── package-lock.json                   # Empty npm lockfile (no Node dependencies required)
├── README.md                           # Project documentation
├── ai_engine/
│   ├── __init__.py
│   ├── gemini_client.py                # Backend Gemini API REST client & SQLite offline fallback
│   └── study_context.py                # SQLite student context aggregator & AI history store
├── database/
│   ├── __init__.py
│   ├── db.py                           # Request-scoped SQLite connection, health check & init-db CLI
│   ├── schema.sql                      # Full SQLite schema (20 tables)
│   ├── student_buddy.db                # Local SQLite database file (created/updated at runtime)
│   ├── tasks_repo.py                   # Task CRUD, overlap validation & dashboard metrics
│   ├── timetable_repo.py               # Daily/Weekly/Calendar, rescheduling & Smart Scheduler
│   ├── focus_repo.py                   # Timestamp-restored Focus Room & Break Manager engine
│   ├── notifications_repo.py           # Alert settings, deduplicated events, snooze & deadlines
│   ├── analytics_repo.py               # Daily, Weekly, Monthly & Subject analytics calculations
│   ├── academics_repo.py               # Attendance, Exams, Assignments, Notes & Spaced Revisions
│   └── motivation_repo.py              # Points, streaks, weekly goals, badges & leaderboard
├── routes/
│   ├── __init__.py
│   ├── tasks.py                        # /tasks and /api/tasks*
│   ├── timetable.py                    # /timetable and /api/timetable*
│   ├── focus.py                        # /focus, /breaks, /api/focus*, /api/breaks*
│   ├── notifications.py                # /notifications, /sw.js, /manifest.webmanifest, /api/notifications*
│   ├── analytics.py                    # /analytics and /api/analytics
│   ├── ai.py                           # /ai and /api/ai*
│   ├── academics.py                    # /attendance, /exams, /assignments, /notes, /revisions & APIs
│   └── motivation.py                   # /motivation and /api/motivation*
├── static/
│   ├── sw.js                           # Root-scoped PWA Service Worker for notification clicks
│   ├── css/
│   │   └── style.css                   # Light & Dark theme design system
│   ├── images/                         # SVG illustrations, subject icons & hero artwork
│   └── js/
│       ├── main.js                     # Theme switcher, sidebar drawer, live clock, dashboard chart
│       ├── tasks.js
│       ├── timetable.js
│       ├── focus.js
│       ├── notifications.js            # Web Notifications, Web Audio, Vibration & polling loop
│       ├── analytics.js
│       ├── ai_assistant.js
│       ├── academics.js
│       └── motivation.js
└── templates/
    ├── base.html                       # Shared layout, Chart.js CDN, theme loader & global scripts
    ├── index.html                      # Student Dashboard
    ├── tasks.html                      # My Tasks
    ├── timetable.html                  # Smart Timetable
    ├── focus.html                      # Focus Room
    ├── breaks.html                     # Break Manager
    ├── notifications.html              # Notifications & Deadlines
    ├── analytics.html                  # Study Time Analytics
    ├── motivation.html                 # Achievements, Goals & Leaderboard
    ├── ai_assistant.html               # AI Study Assistant
    ├── attendance.html                 # Attendance Manager
    ├── exams.html                      # Exam Preparation
    ├── revisions.html                  # Spaced Revision Manager (1d/3d/7d)
    ├── assignments.html                # Assignment Manager
    ├── notes.html                      # Notes Manager
    ├── settings.html                   # System & Workspace Settings
    ├── components/
    │   ├── macros.html
    │   ├── sidebar.html
    │   ├── task_modal.html
    │   └── topbar.html
    └── errors/
        ├── 404.html
        └── 500.html
```

---

## Configuration

Application settings are defined in `config.py`. On startup, `config.py` automatically loads key-value pairs from a `.env` file in the project root (without overriding already-exported shell environment variables).

### Supported Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `FLASK_ENV` | `default` (`DevelopmentConfig`) | Environment preset: `development`, `production`, or `default` |
| `SECRET_KEY` | `dev-secret-key-change-in-production` | Flask session secret key (always override in production) |
| `DATABASE_PATH` | `database/student_buddy.db` | Path to the SQLite database file |
| `GEMINI_API_KEY` | `""` (empty) | Optional Google Gemini API key; stays strictly server-side |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model ID used by `GeminiStudyAssistant` |
| `PORT` | `5000` | Port used only when running `python app.py` directly |

### Setting Up `.env` Safely

Create a `.env` file in the project root (never commit `.env` or real API keys to version control):

```ini
FLASK_ENV=development
SECRET_KEY=replace-with-a-random-secret-string
GEMINI_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-2.5-flash
```

Or export variables directly in your terminal session:

**macOS / Linux:**
```bash
export GEMINI_API_KEY="your-gemini-api-key-here"
```

**Windows (PowerShell):**
```powershell
$env:GEMINI_API_KEY="your-gemini-api-key-here"
```

If `GEMINI_API_KEY` is omitted, the AI Study Assistant continues working using its built-in SQLite offline analysis engine.

---

## Future Improvements

The following enhancements are planned or noted in the codebase and are **not yet implemented**:

- **Official `google-genai` SDK Migration:** `requirements.txt` notes a planned dependency on `google-genai>=1.0.0` (currently the backend uses Python's built-in `urllib.request` against the Gemini REST endpoint).
- **Remote Web Push (`VAPID`) Server:** Enable background push notifications even when all browser tabs are completely closed.
- **Local Chart.js Fallback Bundle:** Host `chart.umd.min.js` locally in `static/` so charts also render in completely offline environments.
- **Automated Test Suite:** Add `pytest` unit and integration tests covering repository overlap logic, Smart Scheduler, Focus Room state restoration, and API endpoints.
- **Data Export & Backup:** Add CSV/JSON export and import for tasks, notes, and study analytics.

---

## Contribution

Contributions are welcome! To contribute cleanly to this codebase:

1. **Fork the repository** and create a feature branch (`git checkout -b feature/your-feature-name`).
2. **Follow the existing architecture:**
   - Put database queries and validation in `database/*_repo.py` (raising `TaskValidationError` for client validation errors).
   - Keep HTTP route handlers concise inside `routes/*.py`.
   - Place page-specific client behavior in `static/js/*.js` and templates in `templates/`.
3. **Keep secrets out of Git:** Never commit `.env` files, API keys, or local test databases with personal data.
4. **Verify your changes locally** by starting the Flask server, checking `/health`, and testing affected UI views and `/api/*` endpoints.
5. **Open a Pull Request** with a clear summary of what was changed and how it was verified.

---

## License

No `LICENSE` file currently exists in this repository.

If you plan to publish, share, or accept external contributions to **Smart Student Buddy**, choose an open-source license (such as the **MIT License**, **Apache License 2.0**, or **GNU GPLv3**) and add a `LICENSE` file to the project root.
