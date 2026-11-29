/* Smart Student Buddy — Focus Room & Break Manager Controller */

document.addEventListener("DOMContentLoaded", () => {
    const initialNode = document.getElementById("initialFocusState");
    if (!initialNode) {
        return;
    }

    let initialState = {};
    try {
        initialState = JSON.parse(initialNode.textContent || "{}");
    } catch (_err) {
        initialState = {};
    }

    const store = {
        state: initialState,
        serverOffsetMs: initialState.server_epoch ? initialState.server_epoch * 1000 - Date.now() : 0,
        selectedFocusMinutes: 25,
        selectedFocusLabel: "25 min Pomodoro",
        isCustomPreset: false,
        selectedBreakMinutes: 5,
        selectedBreakLabel: "Short Break (5 min)",
        suggestedBreak: null,
        completingFocusId: null,
        completingBreakId: null,
    };

    const focusEls = {
        feedback: document.getElementById("focusFeedback"),
        statusBadge: document.getElementById("focusStatusBadge"),
        activeMeta: document.getElementById("focusActiveMeta"),
        presetBtns: document.querySelectorAll(".preset-btn"),
        subjectInput: document.getElementById("focusSubjectInput"),
        customWrap: document.getElementById("customMinutesWrap"),
        customInput: document.getElementById("focusCustomMinutes"),
        countdown: document.getElementById("focusCountdownDisplay"),
        progressBar: document.getElementById("focusProgressBar"),
        timestampNote: document.getElementById("focusTimestampNote"),
        startBtn: document.getElementById("focusStartBtn"),
        pauseBtn: document.getElementById("focusPauseBtn"),
        resumeBtn: document.getElementById("focusResumeBtn"),
        finishBtn: document.getElementById("focusFinishBtn"),
        resetBtn: document.getElementById("focusResetBtn"),
        suggestionCard: document.getElementById("breakSuggestionCard"),
        suggestionTitle: document.getElementById("breakSuggestionTitle"),
        suggestionReason: document.getElementById("breakSuggestionReason"),
        suggestionReminders: document.getElementById("breakSuggestionReminders"),
        acceptSuggestionBtn: document.getElementById("acceptSuggestedBreakBtn"),
        dismissSuggestionBtn: document.getElementById("dismissSuggestionBtn"),
        miniBreakBody: document.getElementById("focusMiniBreakBody"),
        todayMinutesVal: document.getElementById("focusTodayMinutesVal"),
        todayCountVal: document.getElementById("focusTodayCountVal"),
        historyContainer: document.getElementById("focusHistoryContainer"),
        historyCount: document.getElementById("focusHistoryCount"),
    };

    const breakEls = {
        feedback: document.getElementById("breakFeedback"),
        statusBadge: document.getElementById("breakStatusBadge"),
        activeMeta: document.getElementById("breakActiveMeta"),
        presetBtns: document.querySelectorAll(".break-preset-btn"),
        countdown: document.getElementById("breakCountdownDisplay"),
        progressBar: document.getElementById("breakProgressBar"),
        timestampNote: document.getElementById("breakTimestampNote"),
        startBtn: document.getElementById("breakStartBtn"),
        pauseBtn: document.getElementById("breakPauseBtn"),
        resumeBtn: document.getElementById("breakResumeBtn"),
        completeBtn: document.getElementById("breakCompleteBtn"),
        resetBtn: document.getElementById("breakResetBtn"),
        hydrationCheck: document.getElementById("wellnessHydrationCheck"),
        stretchCheck: document.getElementById("wellnessStretchCheck"),
        historyContainer: document.getElementById("breakHistoryContainer"),
        historyCount: document.getElementById("breakHistoryCount"),
    };

    function serverNowEpoch() {
        return (Date.now() + store.serverOffsetMs) / 1000;
    }

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function formatDuration(totalSeconds) {
        const secs = Math.max(0, Math.floor(totalSeconds));
        const hrs = Math.floor(secs / 3600);
        const mins = Math.floor((secs % 3600) / 60);
        const remSecs = secs % 60;
        if (hrs > 0) {
            return `${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(remSecs).padStart(2, "0")}`;
        }
        return `${String(mins).padStart(2, "0")}:${String(remSecs).padStart(2, "0")}`;
    }

    function formatHumanDuration(totalSeconds) {
        const secs = Math.max(0, Math.round(totalSeconds));
        const mins = Math.floor(secs / 60);
        const rem = secs % 60;
        if (mins === 0) return `${rem}s`;
        if (rem === 0) return `${mins}m`;
        return `${mins}m ${rem}s`;
    }

    function formatTimestampLocal(isoStr) {
        if (!isoStr) return "—";
        const dt = new Date(isoStr);
        if (Number.isNaN(dt.getTime())) return isoStr;
        return new Intl.DateTimeFormat(undefined, {
            month: "short",
            day: "numeric",
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
        }).format(dt);
    }

    function showBanner(el, message, isError = false) {
        if (!el) return;
        el.textContent = message;
        el.className = isError ? "form-alert" : "form-alert form-alert-success";
        el.hidden = false;
        window.setTimeout(() => {
            el.hidden = true;
        }, 5000);
    }

    function computeRemaining(session) {
        if (!session) return { remaining: 0, elapsed: 0 };
        const target = Number(session.target_duration_seconds || 0);
        const started = Number(session.started_epoch || 0);
        const pausedAcc = Number(session.accumulated_paused_seconds || 0);

        if (session.status === "running") {
            const elapsedRaw = Math.max(0, serverNowEpoch() - started - pausedAcc);
            return {
                elapsed: Math.min(target, elapsedRaw),
                remaining: Math.max(0, target - elapsedRaw),
            };
        }
        if (session.status === "paused") {
            const pausedAt = Number(session.last_paused_epoch || serverNowEpoch());
            const elapsedRaw = Math.max(0, pausedAt - started - pausedAcc);
            return {
                elapsed: Math.min(target, elapsedRaw),
                remaining: Math.max(0, target - elapsedRaw),
            };
        }
        return { elapsed: target, remaining: 0 };
    }

    function applyNewState(nextState) {
        if (!nextState) return;
        store.state = nextState;
        if (nextState.server_epoch) {
            store.serverOffsetMs = nextState.server_epoch * 1000 - Date.now();
        }
        if (nextState.auto_completed_focus && nextState.auto_completed_focus.suggested_break) {
            showBreakSuggestion(nextState.auto_completed_focus.suggested_break);
        }
        renderStaticSections();
        tickTimers();
    }

    function showBreakSuggestion(suggestion) {
        if (!suggestion || !focusEls.suggestionCard) return;
        store.suggestedBreak = suggestion;
        focusEls.suggestionTitle.textContent = suggestion.label;
        focusEls.suggestionReason.textContent = suggestion.reason;
        focusEls.suggestionReminders.innerHTML = (suggestion.reminders || [])
            .map((tip) => `<li>${escapeHtml(tip)}</li>`)
            .join("");
        focusEls.acceptSuggestionBtn.textContent = `Start ${suggestion.minutes}-Minute Break`;
        focusEls.suggestionCard.hidden = false;
    }

    async function postJson(url, body = {}) {
        const resp = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
        const data = await resp.json();
        if (!resp.ok) {
            throw new Error(data.error || "Request failed.");
        }
        return data;
    }

    async function patchJson(url, body = {}) {
        const resp = await fetch(url, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
        const data = await resp.json();
        if (!resp.ok) {
            throw new Error(data.error || "Request failed.");
        }
        return data;
    }

    // ======================================================================
    // Focus Room Rendering & Actions
    // ======================================================================

    function renderFocusHistory() {
        if (!focusEls.historyContainer) return;
        const history = store.state.focus_history || [];
        if (focusEls.historyCount) {
            focusEls.historyCount.textContent = `${history.length} sessions`;
        }
        if (!history.length) {
            focusEls.historyContainer.innerHTML =
                '<p class="empty-inline-note">No focus sessions saved yet. Click Start Session to record your first study block.</p>';
            return;
        }

        focusEls.historyContainer.innerHTML = history
            .map((item) => {
                const pauses = item.pauses || [];
                const pausedTotal = Math.round(Number(item.accumulated_paused_seconds || 0));
                const statusBadgeCls =
                    item.status === "completed"
                        ? "status-pill-success"
                        : item.status === "reset"
                        ? "status-pill-danger"
                        : "status-pill-info";
                return `
                    <article class="history-row">
                        <div class="history-main">
                            <div class="history-title-row">
                                <strong>${escapeHtml(item.subject)}</strong>
                                <span class="subject-chip">${escapeHtml(item.mode_label)}</span>
                                <span class="status-pill ${statusBadgeCls}">${escapeHtml(item.status)}</span>
                            </div>
                            <div class="history-meta-row">
                                <span>Start: <strong>${escapeHtml(formatTimestampLocal(item.started_at))}</strong></span>
                                <span>End: <strong>${escapeHtml(formatTimestampLocal(item.ended_at))}</strong></span>
                                <span>Pauses: <strong>${pauses.length}</strong> (${formatHumanDuration(pausedTotal)} excluded)</span>
                            </div>
                        </div>
                        <div class="history-duration">
                            <span class="history-duration-val">${formatHumanDuration(item.active_seconds)}</span>
                            <span class="history-duration-label">Active Study</span>
                        </div>
                    </article>
                `;
            })
            .join("");
    }

    function renderFocusSummary() {
        const summary = store.state.today_summary;
        if (!summary) return;
        if (focusEls.todayMinutesVal) {
            focusEls.todayMinutesVal.textContent = `${summary.active_minutes} min`;
        }
        if (focusEls.todayCountVal) {
            focusEls.todayCountVal.textContent = String(summary.completed_sessions);
        }
    }

    function renderMiniBreakCard() {
        if (!focusEls.miniBreakBody) return;
        const brk = store.state.active_break;
        if (!brk) {
            focusEls.miniBreakBody.innerHTML =
                '<p class="empty-inline-note">No break running. Take 5, 10, or 15 minute breaks after sessions.</p>';
            return;
        }
        const { remaining } = computeRemaining(brk);
        focusEls.miniBreakBody.innerHTML = `
            <div class="mini-break-live">
                <div>
                    <strong>${escapeHtml(brk.break_type)}</strong>
                    <p class="card-subheading">Drink water &amp; stretch your shoulders</p>
                </div>
                <span class="mini-break-clock" id="miniBreakClock">${formatDuration(remaining)}</span>
            </div>
        `;
    }

    function renderBreakHistory() {
        if (!breakEls.historyContainer) return;
        const history = store.state.break_history || [];
        if (breakEls.historyCount) {
            breakEls.historyCount.textContent = `${history.length} breaks`;
        }
        if (!history.length) {
            breakEls.historyContainer.innerHTML =
                '<p class="empty-inline-note">No completed breaks logged yet.</p>';
            return;
        }
        breakEls.historyContainer.innerHTML = history
            .map((b) => {
                const waterTag = b.hydration_done ? '<span class="status-pill status-pill-success">Water Done</span>' : "";
                const stretchTag = b.stretch_done ? '<span class="status-pill status-pill-success">Stretch Done</span>' : "";
                return `
                    <article class="history-row">
                        <div class="history-main">
                            <div class="history-title-row">
                                <strong>${escapeHtml(b.break_type)}</strong>
                                <span class="status-pill">${escapeHtml(b.status)}</span>
                                ${waterTag}
                                ${stretchTag}
                            </div>
                            <div class="history-meta-row">
                                <span>Start: <strong>${escapeHtml(formatTimestampLocal(b.started_at))}</strong></span>
                                <span>End: <strong>${escapeHtml(formatTimestampLocal(b.ended_at))}</strong></span>
                            </div>
                        </div>
                        <div class="history-duration">
                            <span class="history-duration-val">${Math.round(b.target_minutes)}m</span>
                            <span class="history-duration-label">Not in study hrs</span>
                        </div>
                    </article>
                `;
            })
            .join("");
    }

    function renderWellnessCheckboxes() {
        if (!breakEls.hydrationCheck || !breakEls.stretchCheck) return;
        const brk = store.state.active_break;
        const hasActive = Boolean(brk);
        breakEls.hydrationCheck.disabled = !hasActive;
        breakEls.stretchCheck.disabled = !hasActive;
        breakEls.hydrationCheck.checked = hasActive ? Boolean(brk.hydration_done) : false;
        breakEls.stretchCheck.checked = hasActive ? Boolean(brk.stretch_done) : false;
    }

    function renderStaticSections() {
        renderFocusHistory();
        renderFocusSummary();
        renderMiniBreakCard();
        renderBreakHistory();
        renderWellnessCheckboxes();
    }

    function tickTimers() {
        // 1. Focus Timer UI
        if (focusEls.countdown) {
            const activeFocus = store.state.active_focus;
            if (activeFocus) {
                const { elapsed, remaining } = computeRemaining(activeFocus);
                const target = Number(activeFocus.target_duration_seconds || 1);
                const pct = Math.min(100, Math.round((elapsed / target) * 100));

                focusEls.countdown.textContent = formatDuration(remaining);
                focusEls.progressBar.style.width = `${pct}%`;

                const isRunning = activeFocus.status === "running";
                focusEls.statusBadge.textContent = isRunning ? "Focusing" : "Paused";
                focusEls.statusBadge.className = isRunning
                    ? "status-pill status-pill-success"
                    : "status-pill status-pill-warning";
                focusEls.activeMeta.textContent = `${activeFocus.subject} · ${activeFocus.mode_label}`;
                focusEls.timestampNote.textContent = `Started ${formatTimestampLocal(activeFocus.started_at)} · Paused time excluded: ${formatHumanDuration(activeFocus.accumulated_paused_seconds)}`;

                focusEls.startBtn.hidden = true;
                focusEls.pauseBtn.hidden = !isRunning;
                focusEls.resumeBtn.hidden = isRunning;
                focusEls.finishBtn.hidden = false;
                focusEls.resetBtn.hidden = false;

                focusEls.presetBtns.forEach((b) => (b.disabled = true));
                if (focusEls.subjectInput) focusEls.subjectInput.disabled = true;
                if (focusEls.customInput) focusEls.customInput.disabled = true;

                if (isRunning && remaining <= 0 && store.completingFocusId !== activeFocus.id) {
                    store.completingFocusId = activeFocus.id;
                    finishFocus(activeFocus.id, "complete");
                }
            } else {
                const mins = store.isCustomPreset
                    ? Math.max(1, Math.min(180, Number(focusEls.customInput ? focusEls.customInput.value : 35) || 35))
                    : store.selectedFocusMinutes;
                focusEls.countdown.textContent = formatDuration(mins * 60);
                focusEls.progressBar.style.width = "0%";
                focusEls.statusBadge.textContent = "Ready";
                focusEls.statusBadge.className = "status-pill status-pill-info";
                focusEls.activeMeta.textContent = store.isCustomPreset
                    ? `Custom Timer (${mins} min)`
                    : store.selectedFocusLabel;
                focusEls.timestampNote.textContent =
                    "Active study time is calculated from saved start, pause, and resume timestamps.";

                focusEls.startBtn.hidden = false;
                focusEls.pauseBtn.hidden = true;
                focusEls.resumeBtn.hidden = true;
                focusEls.finishBtn.hidden = true;
                focusEls.resetBtn.hidden = true;

                focusEls.presetBtns.forEach((b) => (b.disabled = false));
                if (focusEls.subjectInput) focusEls.subjectInput.disabled = false;
                if (focusEls.customInput) focusEls.customInput.disabled = false;
            }
        }

        // 2. Mini Break Clock on Focus Room
        const miniClock = document.getElementById("miniBreakClock");
        if (miniClock && store.state.active_break) {
            const { remaining } = computeRemaining(store.state.active_break);
            miniClock.textContent = formatDuration(remaining);
            if (store.state.active_break.status === "running" && remaining <= 0 && store.completingBreakId !== store.state.active_break.id) {
                store.completingBreakId = store.state.active_break.id;
                finishBreak(store.state.active_break.id, "complete");
            }
        }

        // 3. Break Manager Countdown UI
        if (breakEls.countdown) {
            const activeBrk = store.state.active_break;
            if (activeBrk) {
                const { elapsed, remaining } = computeRemaining(activeBrk);
                const target = Number(activeBrk.target_duration_seconds || 1);
                const pct = Math.min(100, Math.round((elapsed / target) * 100));

                breakEls.countdown.textContent = formatDuration(remaining);
                breakEls.progressBar.style.width = `${pct}%`;

                const isRunning = activeBrk.status === "running";
                breakEls.statusBadge.textContent = isRunning ? "On Break" : "Paused";
                breakEls.statusBadge.className = isRunning
                    ? "status-pill status-pill-success"
                    : "status-pill status-pill-warning";
                breakEls.activeMeta.textContent = activeBrk.break_type;
                breakEls.timestampNote.textContent = `Started ${formatTimestampLocal(activeBrk.started_at)} · Hydrate and stretch!`;

                breakEls.startBtn.hidden = true;
                breakEls.pauseBtn.hidden = !isRunning;
                breakEls.resumeBtn.hidden = isRunning;
                breakEls.completeBtn.hidden = false;
                breakEls.resetBtn.hidden = false;
                breakEls.presetBtns.forEach((b) => (b.disabled = true));

                if (isRunning && remaining <= 0 && store.completingBreakId !== activeBrk.id) {
                    store.completingBreakId = activeBrk.id;
                    finishBreak(activeBrk.id, "complete");
                }
            } else {
                breakEls.countdown.textContent = formatDuration(store.selectedBreakMinutes * 60);
                breakEls.progressBar.style.width = "0%";
                breakEls.statusBadge.textContent = "Ready";
                breakEls.statusBadge.className = "status-pill status-pill-info";
                breakEls.activeMeta.textContent = store.selectedBreakLabel;
                breakEls.timestampNote.textContent =
                    "Break countdown restores from SQLite timestamps if you refresh the page.";

                breakEls.startBtn.hidden = false;
                breakEls.pauseBtn.hidden = true;
                breakEls.resumeBtn.hidden = true;
                breakEls.completeBtn.hidden = true;
                breakEls.resetBtn.hidden = true;
                breakEls.presetBtns.forEach((b) => (b.disabled = false));
            }
        }
    }

    async function finishFocus(sessionId, action) {
        try {
            const data = await postJson(`/api/focus/${sessionId}/finish`, { action });
            applyNewState(data.state);
            if (data.suggested_break) {
                showBreakSuggestion(data.suggested_break);
            }
            if (action === "reset") {
                showBanner(focusEls.feedback, "Timer reset. Session was not counted toward study hours.");
            } else {
                try {
                    localStorage.setItem("ssb-last-focus-completed", String(Date.now()));
                } catch (_err) {}
                if ("BroadcastChannel" in window) {
                    new BroadcastChannel("ssb-analytics").postMessage({ type: "session_completed" });
                }
                showBanner(
                    focusEls.feedback,
                    `Session saved! Active study duration: ${formatHumanDuration(data.session.active_seconds)}.`
                );
            }
        } catch (err) {
            showBanner(focusEls.feedback, err.message, true);
        } finally {
            store.completingFocusId = null;
        }
    }

    async function startBreak(minutes, label) {
        try {
            const data = await postJson("/api/breaks/start", {
                duration_minutes: minutes,
                break_type: label,
            });
            if (focusEls.suggestionCard) {
                focusEls.suggestionCard.hidden = true;
            }
            applyNewState(data.state);
            showBanner(
                focusEls.feedback || breakEls.feedback,
                `${data.break_session.break_type} started! Remember to drink water and stretch.`
            );
        } catch (err) {
            showBanner(focusEls.feedback || breakEls.feedback, err.message, true);
        }
    }

    async function finishBreak(breakId, action) {
        try {
            const data = await postJson(`/api/breaks/${breakId}/finish`, { action });
            applyNewState(data.state);
            showBanner(
                breakEls.feedback || focusEls.feedback,
                action === "reset" ? "Break timer reset." : "Break completed! Ready for your next focus session."
            );
        } catch (err) {
            showBanner(breakEls.feedback || focusEls.feedback, err.message, true);
        } finally {
            store.completingBreakId = null;
        }
    }

    // Event bindings — Focus Room
    focusEls.presetBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            focusEls.presetBtns.forEach((b) => b.classList.remove("active"));
            btn.classList.add("active");
            const val = btn.dataset.presetMinutes;
            if (val === "custom") {
                store.isCustomPreset = true;
                if (focusEls.customWrap) focusEls.customWrap.hidden = false;
            } else {
                store.isCustomPreset = false;
                store.selectedFocusMinutes = Number(val) || 25;
                store.selectedFocusLabel = btn.dataset.presetLabel || `${val} min Focus`;
                if (focusEls.customWrap) focusEls.customWrap.hidden = true;
            }
            tickTimers();
        });
    });

    if (focusEls.customInput) {
        focusEls.customInput.addEventListener("input", tickTimers);
    }

    if (focusEls.startBtn) {
        focusEls.startBtn.addEventListener("click", async () => {
            const mins = store.isCustomPreset
                ? Number(focusEls.customInput.value)
                : store.selectedFocusMinutes;
            const modeLabel = store.isCustomPreset
                ? `Custom Timer (${mins} min)`
                : store.selectedFocusLabel;
            const subject = focusEls.subjectInput ? focusEls.subjectInput.value.trim() : "General Study";

            try {
                const data = await postJson("/api/focus/start", {
                    duration_minutes: mins,
                    subject: subject || "General Study",
                    mode_label: modeLabel,
                });
                applyNewState(data.state);
                showBanner(focusEls.feedback, "Study session started and timestamp saved.");
            } catch (err) {
                showBanner(focusEls.feedback, err.message, true);
            }
        });
    }

    if (focusEls.pauseBtn) {
        focusEls.pauseBtn.addEventListener("click", async () => {
            const active = store.state.active_focus;
            if (!active) return;
            try {
                const data = await postJson(`/api/focus/${active.id}/pause`);
                applyNewState(data.state);
                showBanner(focusEls.feedback, "Session paused. Paused duration will not be counted.");
            } catch (err) {
                showBanner(focusEls.feedback, err.message, true);
            }
        });
    }

    if (focusEls.resumeBtn) {
        focusEls.resumeBtn.addEventListener("click", async () => {
            const active = store.state.active_focus;
            if (!active) return;
            try {
                const data = await postJson(`/api/focus/${active.id}/resume`);
                applyNewState(data.state);
                showBanner(focusEls.feedback, "Session resumed.");
            } catch (err) {
                showBanner(focusEls.feedback, err.message, true);
            }
        });
    }

    if (focusEls.finishBtn) {
        focusEls.finishBtn.addEventListener("click", () => {
            const active = store.state.active_focus;
            if (active) finishFocus(active.id, "complete");
        });
    }

    if (focusEls.resetBtn) {
        focusEls.resetBtn.addEventListener("click", () => {
            const active = store.state.active_focus;
            if (active) finishFocus(active.id, "reset");
        });
    }

    if (focusEls.acceptSuggestionBtn) {
        focusEls.acceptSuggestionBtn.addEventListener("click", () => {
            if (store.suggestedBreak) {
                startBreak(store.suggestedBreak.minutes, store.suggestedBreak.label);
            }
        });
    }

    if (focusEls.dismissSuggestionBtn) {
        focusEls.dismissSuggestionBtn.addEventListener("click", () => {
            if (focusEls.suggestionCard) focusEls.suggestionCard.hidden = true;
        });
    }

    // Event bindings — Break Manager
    breakEls.presetBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            breakEls.presetBtns.forEach((b) => b.classList.remove("active"));
            btn.classList.add("active");
            store.selectedBreakMinutes = Number(btn.dataset.breakMinutes) || 5;
            store.selectedBreakLabel = btn.dataset.breakLabel || `${store.selectedBreakMinutes} min Break`;
            tickTimers();
        });
    });

    if (breakEls.startBtn) {
        breakEls.startBtn.addEventListener("click", () => {
            startBreak(store.selectedBreakMinutes, store.selectedBreakLabel);
        });
    }

    if (breakEls.pauseBtn) {
        breakEls.pauseBtn.addEventListener("click", async () => {
            const brk = store.state.active_break;
            if (!brk) return;
            try {
                const data = await postJson(`/api/breaks/${brk.id}/pause`);
                applyNewState(data.state);
            } catch (err) {
                showBanner(breakEls.feedback, err.message, true);
            }
        });
    }

    if (breakEls.resumeBtn) {
        breakEls.resumeBtn.addEventListener("click", async () => {
            const brk = store.state.active_break;
            if (!brk) return;
            try {
                const data = await postJson(`/api/breaks/${brk.id}/resume`);
                applyNewState(data.state);
            } catch (err) {
                showBanner(breakEls.feedback, err.message, true);
            }
        });
    }

    if (breakEls.completeBtn) {
        breakEls.completeBtn.addEventListener("click", () => {
            const brk = store.state.active_break;
            if (brk) finishBreak(brk.id, "complete");
        });
    }

    if (breakEls.resetBtn) {
        breakEls.resetBtn.addEventListener("click", () => {
            const brk = store.state.active_break;
            if (brk) finishBreak(brk.id, "reset");
        });
    }

    if (breakEls.hydrationCheck) {
        breakEls.hydrationCheck.addEventListener("change", async () => {
            const brk = store.state.active_break;
            if (!brk) return;
            try {
                const data = await patchJson(`/api/breaks/${brk.id}/wellness`, {
                    hydration_done: breakEls.hydrationCheck.checked,
                });
                applyNewState(data.state);
            } catch (err) {
                showBanner(breakEls.feedback, err.message, true);
            }
        });
    }

    if (breakEls.stretchCheck) {
        breakEls.stretchCheck.addEventListener("change", async () => {
            const brk = store.state.active_break;
            if (!brk) return;
            try {
                const data = await patchJson(`/api/breaks/${brk.id}/wellness`, {
                    stretch_done: breakEls.stretchCheck.checked,
                });
                applyNewState(data.state);
            } catch (err) {
                showBanner(breakEls.feedback, err.message, true);
            }
        });
    }

    // Initialize state + automatic break prompt if session expired while away
    applyNewState(store.state);
    window.setInterval(tickTimers, 250);
});
