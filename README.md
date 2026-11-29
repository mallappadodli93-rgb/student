# Smart Student Buddy

A modular Student Productivity and Academic Management System built with **Flask**, **SQLite**, **HTML/CSS/JavaScript**, **Chart.js**, **Web Notifications & Service Worker**, and **Gemini API** backend integration.

## Project Structure

```text
student/
├── app.py                              # Flask app factory, dashboard, settings, error handlers
├── config.py                           # Environment config & optional .env loader
├── requirements.txt                    # Python dependencies (Flask>=3.0.0)
├── README.md
├── ai_engine/
│   ├── __init__.py
│   ├── gemini_client.py                # Backend Gemini API client & SQLite offline fallback
│   └── study_context.py                # SQLite student context builder & AI history
├── database/
│   ├── __init__.py
│   ├── db.py                           # Request-scoped SQLite connection & init-db CLI
│   ├── schema.sql                      # Full SQLite schema (14 tables)
│   ├── tasks_repo.py                   # Task CRUD, overlap checks & dashboard metrics
│   ├── timetable_repo.py               # Daily/Weekly/Calendar, drag-drop & Smart Scheduler
│   ├── focus_repo.py                   # Timestamp-restored Focus Room & Break Manager
│   ├── notifications_repo.py           # Settings, deduplicated alerts, snooze & deadlines
│   ├── analytics_repo.py               # Daily, Weekly, Monthly & Subject analytics
│   ├── academics_repo.py               # Attendance, Exams, Assignments, Notes & Revisions
│   └── motivation_repo.py              # Balanced points, streaks, goals, badges & leaderboard
├── routes/
│   ├── __init__.py
│   ├── tasks.py
│   ├── timetable.py
│   ├── focus.py
│   ├── notifications.py
│   ├── analytics.py
│   ├── ai.py
│   ├── academics.py
│   └── motivation.py
├── static/
│   ├── css/style.css                   # Light & Dark themes, responsive grids & animations
│   ├── images/logo.svg
│   ├── sw.js                           # Root-scoped PWA Service Worker
│   └── js/
│       ├── main.js                     # Theme switcher, drawer, live clock, dashboard chart
│       ├── tasks.js
│       ├── timetable.js
│       ├── focus.js
│       ├── notifications.js            # Web Notifications, Web Audio, Vibration & polling
│       ├── analytics.js
│       ├── ai_assistant.js
│       ├── academics.js
│       └── motivation.js
└── templates/
    ├── base.html
    ├── index.html                      # Main Dashboard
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
    ├── settings.html                   # System & Theme Settings
    ├── components/
    │   ├── macros.html
    │   ├── sidebar.html
    │   ├── task_modal.html
    │   └── topbar.html
    └── errors/
        ├── 404.html
        └── 500.html
```

## Requirements

- **Python** 3.10+ (tested on Python 3.15.0)
- **Flask** `>=3.0.0` (see `requirements.txt`)
- Modern browser with JavaScript enabled (Chart.js loaded via CDN; Web Notifications, Service Worker, Web Audio API, and Vibration API used where supported)
- Optional: `GEMINI_API_KEY` environment variable for live Gemini AI responses

## Installation & Database Setup

```bash
cd /Users/mallappasdodli/student
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
.venv/bin/flask --app app init-db
```

## Running the Application

```bash
cd /Users/mallappasdodli/student
source .venv/bin/activate
# Optional: enable live Gemini AI responses on backend
# export GEMINI_API_KEY="your-api-key"
.venv/bin/flask --app app run --host 127.0.0.1 --port 5050
```

> Note: Port `5050` avoids conflict with macOS Control Center (AirPlay Receiver) on port `5000`.

Open `http://127.0.0.1:5050/` in your browser.

## Known Limitations

1. **Closed-Tab Browser Notifications**: Without a remote Web Push server (`VAPID`), browsers stop local JavaScript polling and audio timers when all Smart Student Buddy tabs are completely closed. When you reopen the app, it immediately evaluates SQLite and surfaces missed tasks and approaching deadlines.
2. **Browser Audio Autoplay Policy**: Browsers block synthesized audio alerts until the user interacts with the page (e.g., clicking **Unlock & Test Sound** on the Notifications page or clicking anywhere in the workspace).
3. **Vibration API Support**: `navigator.vibrate()` is supported primarily on Android mobile browsers; desktop browsers and iOS Safari ignore vibration calls gracefully.
4. **External CDN & Gemini Network Dependency**: Chart.js is loaded from jsDelivr CDN (showing an offline badge if offline), and live Gemini AI calls require `GEMINI_API_KEY` plus internet access (automatically falling back to local SQLite analysis when offline or unconfigured).
