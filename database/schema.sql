-- Schema for Smart Student Buddy.

CREATE TABLE IF NOT EXISTS app_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO app_metadata (key, value)
VALUES ('schema_version', '8');

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    subject TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    task_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT 'Medium' CHECK (priority IN ('High', 'Medium', 'Low')),
    deadline TEXT NOT NULL DEFAULT '',
    is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_tasks_chrono
ON tasks (task_date ASC, start_time ASC, end_time ASC);

CREATE TABLE IF NOT EXISTS timetable_breaks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT 'Study Break',
    break_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_breaks_chrono
ON timetable_breaks (break_date ASC, start_time ASC, end_time ASC);

CREATE TABLE IF NOT EXISTS focus_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject TEXT NOT NULL DEFAULT 'General Study',
    mode_label TEXT NOT NULL DEFAULT '25 min Pomodoro',
    target_duration_seconds INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('running', 'paused', 'completed', 'stopped', 'reset')),
    started_at TEXT NOT NULL,
    started_epoch REAL NOT NULL,
    last_paused_epoch REAL,
    accumulated_paused_seconds REAL NOT NULL DEFAULT 0,
    ended_at TEXT,
    ended_epoch REAL,
    active_seconds INTEGER NOT NULL DEFAULT 0,
    session_date TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_focus_sessions_date
ON focus_sessions (session_date DESC, id DESC);

CREATE TABLE IF NOT EXISTS focus_pauses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    paused_at TEXT NOT NULL,
    paused_epoch REAL NOT NULL,
    resumed_at TEXT,
    resumed_epoch REAL,
    duration_seconds REAL NOT NULL DEFAULT 0,
    FOREIGN KEY (session_id) REFERENCES focus_sessions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS break_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    break_type TEXT NOT NULL DEFAULT 'Short Break',
    target_duration_seconds INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('running', 'paused', 'completed', 'reset')),
    started_at TEXT NOT NULL,
    started_epoch REAL NOT NULL,
    last_paused_epoch REAL,
    accumulated_paused_seconds REAL NOT NULL DEFAULT 0,
    ended_at TEXT,
    ended_epoch REAL,
    hydration_done INTEGER NOT NULL DEFAULT 0 CHECK (hydration_done IN (0, 1)),
    stretch_done INTEGER NOT NULL DEFAULT 0 CHECK (stretch_done IN (0, 1)),
    break_date TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_break_sessions_date
ON break_sessions (break_date DESC, id DESC);

CREATE TABLE IF NOT EXISTS notification_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    sound_enabled INTEGER NOT NULL DEFAULT 1 CHECK (sound_enabled IN (0, 1)),
    sound_type TEXT NOT NULL DEFAULT 'chime' CHECK (sound_type IN ('chime', 'bell', 'alarm', 'soft')),
    vibration_enabled INTEGER NOT NULL DEFAULT 1 CHECK (vibration_enabled IN (0, 1)),
    browser_notifications_enabled INTEGER NOT NULL DEFAULT 1 CHECK (browser_notifications_enabled IN (0, 1)),
    alarm_repeat_enabled INTEGER NOT NULL DEFAULT 1 CHECK (alarm_repeat_enabled IN (0, 1)),
    repeat_interval_minutes INTEGER NOT NULL DEFAULT 2,
    lead_minutes_before_task INTEGER NOT NULL DEFAULT 0,
    missed_task_alerts INTEGER NOT NULL DEFAULT 1 CHECK (missed_task_alerts IN (0, 1)),
    break_alerts INTEGER NOT NULL DEFAULT 1 CHECK (break_alerts IN (0, 1)),
    deadline_alerts INTEGER NOT NULL DEFAULT 1 CHECK (deadline_alerts IN (0, 1)),
    deadline_lead_hours INTEGER NOT NULL DEFAULT 24,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO notification_settings (id) VALUES (1);

CREATE TABLE IF NOT EXISTS deadline_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK (kind IN ('Exam', 'Assignment')),
    title TEXT NOT NULL,
    subject TEXT NOT NULL,
    due_date TEXT NOT NULL,
    due_time TEXT NOT NULL DEFAULT '23:59',
    is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_deadlines_due
ON deadline_items (due_date ASC, due_time ASC);

CREATE TABLE IF NOT EXISTS notification_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dedupe_key TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL CHECK (category IN ('task_start', 'task_missed', 'break_end', 'deadline')),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    related_task_id INTEGER,
    related_deadline_id INTEGER,
    related_break_id INTEGER,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'snoozed', 'completed', 'started', 'dismissed')),
    snoozed_until_epoch REAL,
    repeat_count INTEGER NOT NULL DEFAULT 1,
    last_notified_epoch REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_notification_events_status
ON notification_events (status, last_notified_epoch DESC);

CREATE TABLE IF NOT EXISTS ai_conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    feature_type TEXT NOT NULL DEFAULT 'chat',
    user_prompt TEXT NOT NULL,
    ai_response TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'gemini' CHECK (source IN ('gemini', 'local_fallback')),
    warning TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_ai_conversations_recent
ON ai_conversations (id DESC);

-- 1. Attendance Manager
CREATE TABLE IF NOT EXISTS attendance_subjects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_name TEXT NOT NULL UNIQUE,
    min_percentage REAL NOT NULL DEFAULT 75.0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS attendance_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id INTEGER NOT NULL,
    attendance_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Present', 'Absent')),
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (subject_id) REFERENCES attendance_subjects(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_attendance_records_subj
ON attendance_records (subject_id, attendance_date DESC, id DESC);

-- 2. Exam Preparation
CREATE TABLE IF NOT EXISTS exams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    subject TEXT NOT NULL,
    exam_date TEXT NOT NULL,
    exam_time TEXT NOT NULL DEFAULT '09:00',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_exams_date
ON exams (exam_date ASC, exam_time ASC);

CREATE TABLE IF NOT EXISTS exam_topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_id INTEGER NOT NULL,
    topic_name TEXT NOT NULL,
    is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE
);

-- 3. Assignment Manager
CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    subject TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    due_date TEXT NOT NULL,
    due_time TEXT NOT NULL DEFAULT '23:59',
    is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_assignments_due
ON assignments (is_completed ASC, due_date ASC, due_time ASC);

-- 4. Notes Manager
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    subject TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_notes_updated
ON notes (updated_at DESC, id DESC);

-- 5. Revision Manager (1-day, 3-day, 7-day spaced repetition)
CREATE TABLE IF NOT EXISTS revision_topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    subject TEXT NOT NULL,
    studied_date TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS revision_schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER NOT NULL,
    interval_days INTEGER NOT NULL CHECK (interval_days IN (1, 3, 7)),
    scheduled_date TEXT NOT NULL,
    is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
    completed_at TEXT,
    FOREIGN KEY (topic_id) REFERENCES revision_topics(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_revisions_date
ON revision_schedules (is_completed ASC, scheduled_date ASC, interval_days ASC);

-- Student Motivation & Productivity
CREATE TABLE IF NOT EXISTS productivity_goals (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    weekly_study_hours_goal REAL NOT NULL DEFAULT 14.0,
    weekly_tasks_goal INTEGER NOT NULL DEFAULT 10,
    weekly_active_days_goal INTEGER NOT NULL DEFAULT 5,
    leaderboard_enabled INTEGER NOT NULL DEFAULT 0 CHECK (leaderboard_enabled IN (0, 1)),
    display_name TEXT NOT NULL DEFAULT 'You',
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO productivity_goals (id) VALUES (1);

CREATE TABLE IF NOT EXISTS friend_leaderboard (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    friend_name TEXT NOT NULL UNIQUE,
    points INTEGER NOT NULL DEFAULT 0,
    streak_days INTEGER NOT NULL DEFAULT 0,
    tasks_completed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
