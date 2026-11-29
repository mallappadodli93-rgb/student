/* Smart Student Buddy — Smart Timetable, Drag-Drop Rescheduling & Smart Scheduler */

document.addEventListener("DOMContentLoaded", () => {
    const dataNode = document.getElementById("initialTimetableData");
    if (!dataNode) {
        return;
    }

    let initialData = {};
    try {
        initialData = JSON.parse(dataNode.textContent || "{}");
    } catch (_err) {
        initialData = {};
    }

    const state = {
        view: "daily",
        selectedDate: initialData.selected_date || new Date().toISOString().slice(0, 10),
        data: initialData,
        dragTaskId: null,
        pendingSmartPayload: null,
    };

    const els = {
        feedback: document.getElementById("timetableFeedback"),
        conflictBanner: document.getElementById("timetableConflictBanner"),
        conflictText: document.getElementById("timetableConflictText"),
        datePicker: document.getElementById("timetableDatePicker"),
        navPrev: document.getElementById("navPrevBtn"),
        navToday: document.getElementById("navTodayBtn"),
        navNext: document.getElementById("navNextBtn"),
        viewTabs: document.querySelectorAll(".view-tab"),
        dailyPanel: document.getElementById("dailyViewPanel"),
        weeklyPanel: document.getElementById("weeklyViewPanel"),
        calendarPanel: document.getElementById("calendarViewPanel"),
        dailyHeading: document.getElementById("dailyHeading"),
        dailyCountBadge: document.getElementById("dailyCountBadge"),
        dailyTimelineGrid: document.getElementById("dailyTimelineGrid"),
        weeklyHeading: document.getElementById("weeklyHeading"),
        weeklyGrid: document.getElementById("weeklyGrid"),
        calendarHeading: document.getElementById("calendarHeading"),
        calendarGrid: document.getElementById("calendarGrid"),
        upcomingBody: document.getElementById("upcomingTasksBody"),
        upcomingCount: document.getElementById("upcomingTasksCount"),
        unfinishedBody: document.getElementById("unfinishedTasksBody"),
        unfinishedCount: document.getElementById("unfinishedTasksCount"),
        addTaskBtn: document.getElementById("timetableAddTaskBtn"),
        toggleSchedBtn: document.getElementById("toggleSmartSchedulerBtn"),
        closeSchedBtn: document.getElementById("closeSmartSchedulerBtn"),
        schedSection: document.getElementById("smartSchedulerSection"),
        schedForm: document.getElementById("smartScheduleForm"),
        schedError: document.getElementById("smartScheduleError"),
        schedDate: document.getElementById("schedDateInput"),
        schedHours: document.getElementById("schedHoursInput"),
        schedWinStart: document.getElementById("schedWindowStart"),
        schedWinEnd: document.getElementById("schedWindowEnd"),
        schedSessionMins: document.getElementById("schedSessionMins"),
        schedBreakMins: document.getElementById("schedBreakMins"),
        schedOverwrite: document.getElementById("schedOverwriteCheckbox"),
        schedSubjectsList: document.getElementById("smartSubjectsList"),
        addSubjectRowBtn: document.getElementById("addSubjectRowBtn"),
        generateBtn: document.getElementById("generateScheduleBtn"),
        confirmBackdrop: document.getElementById("overwriteConfirmBackdrop"),
        confirmMessage: document.getElementById("overwriteConfirmMessage"),
        confirmClose: document.getElementById("overwriteConfirmClose"),
        confirmCancel: document.getElementById("overwriteCancelBtn"),
        confirmProceed: document.getElementById("overwriteProceedBtn"),
    };

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function showFeedback(message, isError = false) {
        if (!els.feedback) {
            return;
        }
        els.feedback.textContent = message;
        els.feedback.className = isError ? "form-alert" : "form-alert form-alert-success";
        els.feedback.hidden = false;
        window.setTimeout(() => {
            if (els.feedback) {
                els.feedback.hidden = true;
            }
        }, 4500);
    }

    function showSchedulerError(message) {
        if (!els.schedError) {
            return;
        }
        els.schedError.textContent = message;
        els.schedError.hidden = false;
    }

    function clearSchedulerError() {
        if (!els.schedError) {
            return;
        }
        els.schedError.textContent = "";
        els.schedError.hidden = true;
    }

    function priorityClass(priority) {
        return `priority-block-${String(priority || "Medium").toLowerCase()}`;
    }

    function getSubjectIconPath(subject) {
        const s = String(subject || "").toLowerCase();
        if (s.includes("java") && !s.includes("javascript")) {
            return "/static/images/subjects/java.svg";
        }
        if (s.includes("python")) {
            return "/static/images/subjects/python.svg";
        }
        if (s.includes("dsa") || s.includes("data structure") || s.includes("algorithm")) {
            return "/static/images/subjects/dsa.svg";
        }
        if (/\bos\b/.test(s) || s.includes("operating system")) {
            return "/static/images/subjects/os.svg";
        }
        return "/static/images/subjects/coding.svg";
    }

    function subjectIconImg(subject) {
        const src = getSubjectIconPath(subject);
        return `<img class="tt-subject-icon" src="${src}" alt="" onerror="this.onerror=null;this.src='/static/images/subjects/coding.svg';">`;
    }

    async function refreshTimetableData(targetDate = state.selectedDate) {
        try {
            const response = await fetch(`/api/timetable/data?date=${encodeURIComponent(targetDate)}`);
            const payload = await response.json();
            if (!response.ok) {
                throw new Error(payload.error || "Failed to refresh timetable.");
            }
            state.data = payload;
            state.selectedDate = payload.selected_date;
            if (els.datePicker) {
                els.datePicker.value = state.selectedDate;
            }
            if (els.schedDate) {
                els.schedDate.value = state.selectedDate;
            }
            renderAll();
        } catch (err) {
            showFeedback(err.message || "Could not refresh timetable data.", true);
        }
    }

    async function rescheduleTask(taskId, newDate, newStartTime = null) {
        const body = { task_date: newDate };
        if (newStartTime) {
            body.start_time = newStartTime;
        }

        try {
            const response = await fetch(`/api/timetable/reschedule/${taskId}`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
            });
            const payload = await response.json();
            if (!response.ok) {
                showFeedback(payload.error || "Cannot reschedule task here.", true);
                return;
            }
            await refreshTimetableData(state.selectedDate);
            const t = payload.task;
            showFeedback(`Rescheduled '${t.title}' to ${t.task_date} (${t.start_time}–${t.end_time}).`);
        } catch (_err) {
            showFeedback("Network error while rescheduling task.", true);
        }
    }

    async function toggleTaskCompletion(taskId) {
        try {
            const response = await fetch(`/api/tasks/${taskId}/toggle`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
            });
            if (!response.ok) {
                throw new Error("Could not update task status.");
            }
            await refreshTimetableData(state.selectedDate);
        } catch (err) {
            showFeedback(err.message, true);
        }
    }

    async function deleteBreakBlock(breakId) {
        try {
            const response = await fetch(`/api/timetable/breaks/${breakId}`, {
                method: "DELETE",
            });
            if (!response.ok) {
                throw new Error("Could not remove break block.");
            }
            await refreshTimetableData(state.selectedDate);
            showFeedback("Reserved break removed.");
        } catch (err) {
            showFeedback(err.message, true);
        }
    }

    function renderConflictsBanner() {
        const conflicts = state.data.conflicts || [];
        if (!els.conflictBanner || !els.conflictText) {
            return;
        }
        if (conflicts.length) {
            els.conflictText.textContent = conflicts[0].message;
            els.conflictBanner.hidden = false;
        } else {
            els.conflictBanner.hidden = true;
        }
    }

    function renderDailyView() {
        if (!els.dailyTimelineGrid) {
            return;
        }
        const tasks = state.data.daily_tasks || [];
        const breaks = state.data.daily_breaks || [];

        if (els.dailyHeading) {
            els.dailyHeading.textContent = state.data.selected_label || state.selectedDate;
        }
        if (els.dailyCountBadge) {
            els.dailyCountBadge.textContent = `${tasks.length} task(s), ${breaks.length} break(s)`;
        }

        // Build hour slots 06:00 through 22:00 (plus early slot if needed)
        const hours = [];
        const hasEarly = tasks.some((t) => Number(t.start_time.slice(0, 2)) < 6) ||
            breaks.some((b) => Number(b.start_time.slice(0, 2)) < 6);
        const startHour = hasEarly ? 0 : 6;
        for (let h = startHour; h <= 22; h += 1) {
            hours.push(`${String(h).padStart(2, "0")}:00`);
        }

        els.dailyTimelineGrid.innerHTML = hours
            .map((hourLabel) => {
                const hourPrefix = hourLabel.slice(0, 2);
                const hourTasks = tasks.filter((t) => t.start_time.slice(0, 2) === hourPrefix);
                const hourBreaks = breaks.filter((b) => b.start_time.slice(0, 2) === hourPrefix);

                const combined = [
                    ...hourTasks.map((t) => ({ kind: "task", start: t.start_time, item: t })),
                    ...hourBreaks.map((b) => ({ kind: "break", start: b.start_time, item: b })),
                ].sort((a, b) => a.start.localeCompare(b.start));

                const itemsHtml = combined.length
                    ? combined
                          .map((entry) => {
                              if (entry.kind === "break") {
                                  const b = entry.item;
                                  return `
                                      <div class="tt-block tt-block-break">
                                          <div class="tt-block-main">
                                              <span class="tt-time">${escapeHtml(b.start_time)} &ndash; ${escapeHtml(b.end_time)}</span>
                                              <strong class="tt-title">${escapeHtml(b.title)}</strong>
                                              <span class="tt-meta">Reserved Break (${escapeHtml(b.duration_hours)}h)</span>
                                          </div>
                                          <button type="button" class="btn-icon btn-icon-danger" data-delete-break="${b.id}" title="Remove break">&times;</button>
                                      </div>
                                  `;
                              }

                              const t = entry.item;
                              const doneCls = t.is_completed ? "is-completed" : "";
                              const chkCls = t.is_completed ? "checked" : "";
                              return `
                                  <div
                                      class="tt-block ${priorityClass(t.priority)} ${doneCls}"
                                      draggable="true"
                                      data-drag-task-id="${t.id}"
                                      title="Drag onto another hour slot to reschedule"
                                  >
                                      <div class="tt-block-left">
                                          <button
                                              type="button"
                                              class="task-check-btn ${chkCls}"
                                              data-toggle-task="${t.id}"
                                              aria-label="Toggle task completion"
                                          >
                                              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                                                  <polyline points="20 6 9 17 4 12"/>
                                              </svg>
                                          </button>
                                          <div class="tt-block-main">
                                              <div class="tt-block-top">
                                                  ${subjectIconImg(t.subject)}
                                                  <span class="tt-time">${escapeHtml(t.start_time)} &ndash; ${escapeHtml(t.end_time)}</span>
                                                  <span class="subject-chip">${escapeHtml(t.subject)}</span>
                                                  <span class="priority-badge priority-${escapeHtml(t.priority.toLowerCase())}">${escapeHtml(t.priority)}</span>
                                              </div>
                                              <strong class="tt-title">${escapeHtml(t.title)}</strong>
                                          </div>
                                      </div>
                                      <span class="drag-handle" aria-hidden="true">&#8942;&#8942;</span>
                                  </div>
                              `;
                          })
                          .join("")
                    : '<span class="slot-empty-hint">Drop task here to schedule at ' + hourLabel + "</span>";

                return `
                    <div class="daily-slot-row" data-drop-hour="${hourLabel}">
                        <div class="daily-slot-hour">${hourLabel}</div>
                        <div class="daily-slot-content">${itemsHtml}</div>
                    </div>
                `;
            })
            .join("");
    }

    function renderWeeklyView() {
        if (!els.weeklyGrid) {
            return;
        }
        if (els.weeklyHeading) {
            els.weeklyHeading.textContent = `Week of ${state.data.week_label || ""}`;
        }
        const days = state.data.week_days || [];
        els.weeklyGrid.innerHTML = days
            .map((day) => {
                const combined = [
                    ...(day.tasks || []).map((t) => ({ kind: "task", start: t.start_time, item: t })),
                    ...(day.breaks || []).map((b) => ({ kind: "break", start: b.start_time, item: b })),
                ].sort((a, b) => a.start.localeCompare(b.start));

                const itemsHtml = combined.length
                    ? combined
                          .map((entry) => {
                              if (entry.kind === "break") {
                                  const b = entry.item;
                                  return `
                                      <div class="week-card week-card-break">
                                          <span class="tt-time">${escapeHtml(b.start_time)}&ndash;${escapeHtml(b.end_time)}</span>
                                          <div class="week-card-title">${escapeHtml(b.title)}</div>
                                      </div>
                                  `;
                              }
                              const t = entry.item;
                              return `
                                  <div
                                      class="week-card ${priorityClass(t.priority)} ${t.is_completed ? "is-completed" : ""}"
                                      draggable="true"
                                      data-drag-task-id="${t.id}"
                                      title="Drag to another day column to reschedule"
                                  >
                                      <div class="week-card-top">
                                          <span class="tt-time">${escapeHtml(t.start_time)}&ndash;${escapeHtml(t.end_time)}</span>
                                          <span class="priority-badge priority-${escapeHtml(t.priority.toLowerCase())}">${escapeHtml(t.priority)}</span>
                                      </div>
                                      <div class="week-card-title">${escapeHtml(t.title)}</div>
                                      <div class="week-card-sub week-card-sub-with-icon">${subjectIconImg(t.subject)}<span>${escapeHtml(t.subject)}</span></div>
                                  </div>
                              `;
                          })
                          .join("")
                    : '<div class="week-empty-visual"><img src="/static/images/timetable-illustration.svg" alt="" onerror="this.style.display=\'none\'"><p class="week-empty-note">Free day</p></div>';

                return `
                    <div class="week-col ${day.is_today ? "is-today" : ""}" data-drop-date="${day.date}">
                        <button type="button" class="week-col-header" data-jump-date="${day.date}">
                            <span class="week-day-name">${escapeHtml(day.label)}</span>
                            <span class="week-day-date">${escapeHtml(day.short_date)}</span>
                        </button>
                        <div class="week-col-body">${itemsHtml}</div>
                    </div>
                `;
            })
            .join("");
    }

    function renderCalendarView() {
        if (!els.calendarGrid) {
            return;
        }
        if (els.calendarHeading) {
            els.calendarHeading.textContent = state.data.month_label || "";
        }

        const weekdayNames = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
        const headerHtml = weekdayNames
            .map((name) => `<div class="cal-weekday-head">${name}</div>`)
            .join("");

        const weeks = state.data.calendar_weeks || [];
        const cellsHtml = weeks
            .flat()
            .map((cell) => {
                const tasks = cell.tasks || [];
                const breaks = cell.breaks || [];
                const chipsHtml = tasks
                    .slice(0, 3)
                    .map(
                        (t) => `
                        <div
                            class="cal-task-chip ${priorityClass(t.priority)} ${t.is_completed ? "is-completed" : ""}"
                            draggable="true"
                            data-drag-task-id="${t.id}"
                            title="${escapeHtml(t.title)} (${escapeHtml(t.start_time)}–${escapeHtml(t.end_time)})"
                        >
                            <span class="cal-chip-time">${escapeHtml(t.start_time)}</span>
                            <span class="cal-chip-title">${escapeHtml(t.title)}</span>
                        </div>
                    `
                    )
                    .join("");

                const extraCount = tasks.length > 3 ? `<span class="cal-more">+${tasks.length - 3} more</span>` : "";
                const breakNote = breaks.length ? `<span class="cal-break-tag">${breaks.length} break</span>` : "";

                return `
                    <div
                        class="cal-cell ${cell.in_month ? "" : "is-outside"} ${cell.is_today ? "is-today" : ""} ${cell.is_selected ? "is-selected" : ""}"
                        data-drop-date="${cell.date}"
                    >
                        <div class="cal-cell-top">
                            <button type="button" class="cal-day-btn" data-jump-date="${cell.date}">${cell.day}</button>
                            ${breakNote}
                        </div>
                        <div class="cal-cell-tasks">${chipsHtml}${extraCount}</div>
                    </div>
                `;
            })
            .join("");

        els.calendarGrid.innerHTML = headerHtml + cellsHtml;
    }

    function renderTaskLists() {
        const upcoming = state.data.upcoming_tasks || [];
        const unfinished = state.data.unfinished_tasks || [];
        const todayIso = state.data.today_iso || "";

        if (els.upcomingCount) {
            els.upcomingCount.textContent = String(upcoming.length);
        }
        if (els.unfinishedCount) {
            els.unfinishedCount.textContent = String(unfinished.length);
        }

        if (els.upcomingBody) {
            if (!upcoming.length) {
                els.upcomingBody.innerHTML = `
                    <div class="empty-visual-box">
                        <img src="/static/images/books-notes.svg" alt="Books and study schedule" onerror="this.style.display='none'">
                        <p class="empty-inline-note">No upcoming scheduled tasks from today onward.</p>
                    </div>
                `;
            } else {
                els.upcomingBody.innerHTML = `<ul class="item-list">${upcoming
                    .map(
                        (t) => `
                        <li class="item-row ${priorityClass(t.priority)}">
                            <div class="item-row-left">
                                <button type="button" class="task-check-btn" data-toggle-task="${t.id}" aria-label="Mark completed">
                                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                                </button>
                                ${subjectIconImg(t.subject)}
                                <div class="item-main">
                                    <span class="item-title">${escapeHtml(t.title)}</span>
                                    <span class="item-meta">${escapeHtml(t.subject)} &middot; ${escapeHtml(t.task_date)} (${escapeHtml(t.start_time)}&ndash;${escapeHtml(t.end_time)})</span>
                                </div>
                            </div>
                            <span class="priority-badge priority-${escapeHtml(t.priority.toLowerCase())}">${escapeHtml(t.priority)}</span>
                        </li>
                    `
                    )
                    .join("")}</ul>`;
            }
        }

        if (els.unfinishedBody) {
            if (!unfinished.length) {
                els.unfinishedBody.innerHTML = `
                    <div class="empty-visual-box">
                        <img src="/static/images/productivity-trophy.svg" alt="All tasks completed" onerror="this.style.display='none'">
                        <p class="empty-inline-note">All scheduled tasks are completed.</p>
                    </div>
                `;
            } else {
                els.unfinishedBody.innerHTML = `<ul class="item-list">${unfinished
                    .map((t) => {
                        const isOverdue = t.task_date < todayIso;
                        const overdueBadge = isOverdue ? '<span class="status-pill status-pill-danger">Past Due</span>' : "";
                        return `
                            <li class="item-row ${priorityClass(t.priority)}">
                                <div class="item-row-left">
                                    <button type="button" class="task-check-btn" data-toggle-task="${t.id}" aria-label="Mark completed">
                                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                                    </button>
                                    ${subjectIconImg(t.subject)}
                                    <div class="item-main">
                                        <span class="item-title">${escapeHtml(t.title)} ${overdueBadge}</span>
                                        <span class="item-meta">${escapeHtml(t.subject)} &middot; ${escapeHtml(t.task_date)} (${escapeHtml(t.start_time)}&ndash;${escapeHtml(t.end_time)})</span>
                                    </div>
                                </div>
                                <button type="button" class="btn-icon" data-jump-date="${t.task_date}">View Day</button>
                            </li>
                        `;
                    })
                    .join("")}</ul>`;
            }
        }
    }

    function renderAll() {
        renderConflictsBanner();
        renderDailyView();
        renderWeeklyView();
        renderCalendarView();
        renderTaskLists();
    }

    function switchView(nextView) {
        state.view = nextView;
        els.viewTabs.forEach((tab) => {
            const active = tab.dataset.view === nextView;
            tab.classList.toggle("active", active);
            tab.setAttribute("aria-selected", String(active));
        });
        if (els.dailyPanel) els.dailyPanel.hidden = nextView !== "daily";
        if (els.weeklyPanel) els.weeklyPanel.hidden = nextView !== "weekly";
        if (els.calendarPanel) els.calendarPanel.hidden = nextView !== "calendar";
    }

    function shiftSelectedDate(direction) {
        const parts = state.selectedDate.split("-").map(Number);
        const dt = new Date(parts[0], parts[1] - 1, parts[2]);
        if (state.view === "weekly") {
            dt.setDate(dt.getDate() + direction * 7);
        } else if (state.view === "calendar") {
            dt.setMonth(dt.getMonth() + direction);
        } else {
            dt.setDate(dt.getDate() + direction);
        }
        const nextIso = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
        refreshTimetableData(nextIso);
    }

    // Smart Scheduler Subject Rows
    function addSubjectRow(name = "", priority = "Medium", title = "") {
        if (!els.schedSubjectsList) {
            return;
        }
        const row = document.createElement("div");
        row.className = "smart-subject-row";
        row.innerHTML = `
            <input type="text" class="sched-subj-name" placeholder="Subject (e.g. Mathematics)" value="${escapeHtml(name)}" required>
            <select class="sched-subj-prio">
                <option value="High" ${priority === "High" ? "selected" : ""}>High Priority</option>
                <option value="Medium" ${priority === "Medium" ? "selected" : ""}>Medium Priority</option>
                <option value="Low" ${priority === "Low" ? "selected" : ""}>Low Priority</option>
            </select>
            <input type="text" class="sched-subj-title" placeholder="Optional focus topic" value="${escapeHtml(title)}">
            <button type="button" class="btn-icon btn-icon-danger sched-remove-row" title="Remove subject">&times;</button>
        `;
        row.querySelector(".sched-remove-row").addEventListener("click", () => {
            if (els.schedSubjectsList.children.length > 1) {
                row.remove();
            }
        });
        els.schedSubjectsList.appendChild(row);
    }

    function initDefaultSubjectRows() {
        if (!els.schedSubjectsList || els.schedSubjectsList.children.length > 0) {
            return;
        }
        const existingSubjects = state.data.subjects || [];
        if (existingSubjects.length >= 2) {
            addSubjectRow(existingSubjects[0], "High");
            addSubjectRow(existingSubjects[1], "Medium");
        } else {
            addSubjectRow(existingSubjects[0] || "Mathematics", "High");
            addSubjectRow("Computer Science", "Medium");
        }
    }

    function collectSmartSchedulePayload(confirmed = false) {
        const subjectRows = Array.from(
            els.schedSubjectsList ? els.schedSubjectsList.querySelectorAll(".smart-subject-row") : []
        );
        const subjects = subjectRows
            .map((row) => ({
                name: row.querySelector(".sched-subj-name").value.trim(),
                priority: row.querySelector(".sched-subj-prio").value,
                title: row.querySelector(".sched-subj-title").value.trim(),
            }))
            .filter((s) => s.name.length > 0);

        return {
            target_date: els.schedDate.value,
            available_hours: Number(els.schedHours.value),
            day_start: els.schedWinStart.value,
            day_end: els.schedWinEnd.value,
            session_minutes: Number(els.schedSessionMins.value),
            break_minutes: Number(els.schedBreakMins.value),
            subjects,
            overwrite_existing: Boolean(els.schedOverwrite && els.schedOverwrite.checked),
            confirmed,
        };
    }

    function openOverwriteModal(message) {
        if (!els.confirmBackdrop) {
            return;
        }
        els.confirmMessage.textContent = message;
        els.confirmBackdrop.hidden = false;
        els.confirmBackdrop.setAttribute("aria-hidden", "false");
    }

    function closeOverwriteModal() {
        if (!els.confirmBackdrop) {
            return;
        }
        els.confirmBackdrop.hidden = true;
        els.confirmBackdrop.setAttribute("aria-hidden", "true");
    }

    async function submitSmartSchedule(payload) {
        clearSchedulerError();
        if (!payload.subjects.length) {
            showSchedulerError("Add at least one subject to generate a timetable.");
            return;
        }

        els.generateBtn.disabled = true;
        try {
            const response = await fetch("/api/timetable/smart-schedule", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            const data = await response.json();

            if (response.status === 409 && data.requires_confirmation) {
                state.pendingSmartPayload = payload;
                openOverwriteModal(data.message);
                return;
            }

            if (!response.ok) {
                showSchedulerError(data.error || "Could not generate smart timetable.");
                return;
            }

            closeOverwriteModal();
            state.pendingSmartPayload = null;
            if (els.schedOverwrite) {
                els.schedOverwrite.checked = false;
            }
            await refreshTimetableData(payload.target_date);
            showFeedback(
                `Generated ${data.created_tasks.length} study session(s) (${data.scheduled_hours} hrs) and ${data.created_breaks.length} break(s) on ${data.target_date}.`
            );
        } catch (_err) {
            showSchedulerError("Network error while generating schedule.");
        } finally {
            els.generateBtn.disabled = false;
        }
    }

    // Event Bindings
    els.viewTabs.forEach((tab) => {
        tab.addEventListener("click", () => switchView(tab.dataset.view));
    });

    if (els.navPrev) els.navPrev.addEventListener("click", () => shiftSelectedDate(-1));
    if (els.navNext) els.navNext.addEventListener("click", () => shiftSelectedDate(1));
    if (els.navToday) els.navToday.addEventListener("click", () => refreshTimetableData(state.data.today_iso || ""));
    if (els.datePicker) {
        els.datePicker.addEventListener("change", () => {
            if (els.datePicker.value) {
                refreshTimetableData(els.datePicker.value);
            }
        });
    }

    if (els.addTaskBtn) {
        els.addTaskBtn.addEventListener("click", () => {
            const backdrop = document.getElementById("taskModalBackdrop");
            const dateField = document.getElementById("taskDateField");
            const form = document.getElementById("taskForm");
            const idField = document.getElementById("taskIdField");
            const titleEl = document.getElementById("taskModalTitle");
            const submitBtn = document.getElementById("taskSubmitBtn");
            const errorBox = document.getElementById("taskFormError");
            if (backdrop && form) {
                form.reset();
                if (errorBox) errorBox.hidden = true;
                if (idField) idField.value = "";
                if (titleEl) titleEl.textContent = "Add New Task";
                if (submitBtn) submitBtn.textContent = "Save Task";
                if (dateField) dateField.value = state.selectedDate;
                backdrop.hidden = false;
                backdrop.setAttribute("aria-hidden", "false");
            }
        });
    }

    if (els.toggleSchedBtn && els.schedSection) {
        els.toggleSchedBtn.addEventListener("click", () => {
            els.schedSection.hidden = !els.schedSection.hidden;
            if (!els.schedSection.hidden) {
                initDefaultSubjectRows();
            }
        });
    }

    if (els.closeSchedBtn && els.schedSection) {
        els.closeSchedBtn.addEventListener("click", () => {
            els.schedSection.hidden = true;
        });
    }

    if (els.addSubjectRowBtn) {
        els.addSubjectRowBtn.addEventListener("click", () => addSubjectRow("", "Medium", ""));
    }

    if (els.schedForm) {
        els.schedForm.addEventListener("submit", (event) => {
            event.preventDefault();
            submitSmartSchedule(collectSmartSchedulePayload(false));
        });
    }

    if (els.confirmClose) els.confirmClose.addEventListener("click", closeOverwriteModal);
    if (els.confirmCancel) els.confirmCancel.addEventListener("click", closeOverwriteModal);
    if (els.confirmProceed) {
        els.confirmProceed.addEventListener("click", () => {
            if (state.pendingSmartPayload) {
                submitSmartSchedule({ ...state.pendingSmartPayload, confirmed: true });
            }
        });
    }

    // Delegated clicks for jump-to-date, task completion toggle, and break delete
    document.addEventListener("click", (event) => {
        const jumpBtn = event.target.closest("[data-jump-date]");
        if (jumpBtn) {
            const targetDate = jumpBtn.dataset.jumpDate;
            if (targetDate) {
                switchView("daily");
                refreshTimetableData(targetDate);
            }
            return;
        }

        const toggleBtn = event.target.closest("[data-toggle-task]");
        if (toggleBtn) {
            const taskId = Number(toggleBtn.dataset.toggleTask);
            if (taskId) {
                toggleTaskCompletion(taskId);
            }
            return;
        }

        const breakDelBtn = event.target.closest("[data-delete-break]");
        if (breakDelBtn) {
            const breakId = Number(breakDelBtn.dataset.deleteBreak);
            if (breakId) {
                deleteBreakBlock(breakId);
            }
        }
    });

    // Drag and Drop Rescheduling across Daily, Weekly, and Calendar Views
    document.addEventListener("dragstart", (event) => {
        const draggable = event.target.closest("[data-drag-task-id]");
        if (!draggable) {
            return;
        }
        state.dragTaskId = Number(draggable.dataset.dragTaskId);
        draggable.classList.add("is-dragging");
        if (event.dataTransfer) {
            event.dataTransfer.effectAllowed = "move";
            event.dataTransfer.setData("text/plain", String(state.dragTaskId));
        }
    });

    document.addEventListener("dragend", (event) => {
        const draggable = event.target.closest("[data-drag-task-id]");
        if (draggable) {
            draggable.classList.remove("is-dragging");
        }
        document.querySelectorAll(".drop-active").forEach((el) => el.classList.remove("drop-active"));
        state.dragTaskId = null;
    });

    document.addEventListener("dragover", (event) => {
        const dropZone = event.target.closest("[data-drop-hour], [data-drop-date]");
        if (!dropZone || !state.dragTaskId) {
            return;
        }
        event.preventDefault();
        if (event.dataTransfer) {
            event.dataTransfer.dropEffect = "move";
        }
        dropZone.classList.add("drop-active");
    });

    document.addEventListener("dragleave", (event) => {
        const dropZone = event.target.closest("[data-drop-hour], [data-drop-date]");
        if (dropZone && !dropZone.contains(event.relatedTarget)) {
            dropZone.classList.remove("drop-active");
        }
    });

    document.addEventListener("drop", (event) => {
        const dropZone = event.target.closest("[data-drop-hour], [data-drop-date]");
        if (!dropZone) {
            return;
        }
        event.preventDefault();
        dropZone.classList.remove("drop-active");

        const taskId = state.dragTaskId || Number(event.dataTransfer ? event.dataTransfer.getData("text/plain") : 0);
        if (!taskId) {
            return;
        }

        if (dropZone.dataset.dropHour) {
            rescheduleTask(taskId, state.selectedDate, dropZone.dataset.dropHour);
        } else if (dropZone.dataset.dropDate) {
            rescheduleTask(taskId, dropZone.dataset.dropDate, null);
        }
    });

    renderAll();
});
