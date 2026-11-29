/* Smart Student Buddy — Global Notification, Audio, Vibration & PWA SW Controller */

document.addEventListener("DOMContentLoaded", () => {
    const store = {
        swRegistration: null,
        audioCtx: null,
        audioUnlocked: false,
        settings: null,
        activeAlerts: [],
        history: [],
        deadlines: [],
    };

    const globalEls = {
        tray: document.getElementById("globalReminderTray"),
    };

    const pageEls = {
        feedback: document.getElementById("notifPageFeedback"),
        reqPermBtn: document.getElementById("requestNotifPermBtn"),
        unlockAudioBtn: document.getElementById("unlockAudioTestBtn"),
        previewSoundBtn: document.getElementById("previewSelectedSoundBtn"),
        permStatus: document.getElementById("notifPermStatus"),
        swStatus: document.getElementById("swRegStatus"),
        audioStatus: document.getElementById("audioUnlockStatus"),
        vibrationStatus: document.getElementById("vibrationCapStatus"),
        settingsForm: document.getElementById("notifSettingsForm"),
        soundType: document.getElementById("settingSoundType"),
        repeatMins: document.getElementById("settingRepeatMins"),
        taskLeadMins: document.getElementById("settingTaskLeadMins"),
        deadlineHours: document.getElementById("settingDeadlineHours"),
        soundEnabled: document.getElementById("settingSoundEnabled"),
        vibrationEnabled: document.getElementById("settingVibrationEnabled"),
        browserEnabled: document.getElementById("settingBrowserEnabled"),
        alarmRepeat: document.getElementById("settingAlarmRepeat"),
        missedAlerts: document.getElementById("settingMissedAlerts"),
        breakAlerts: document.getElementById("settingBreakAlerts"),
        deadlineAlerts: document.getElementById("settingDeadlineAlerts"),
        deadlineForm: document.getElementById("deadlineForm"),
        dlKind: document.getElementById("dlKindInput"),
        dlSubject: document.getElementById("dlSubjectInput"),
        dlTitle: document.getElementById("dlTitleInput"),
        dlDate: document.getElementById("dlDateInput"),
        dlTime: document.getElementById("dlTimeInput"),
        deadlinesList: document.getElementById("deadlinesListContainer"),
        activeAlertsContainer: document.getElementById("activeAlertsContainer"),
        activeAlertsCount: document.getElementById("activeAlertsCount"),
        historyContainer: document.getElementById("notifHistoryContainer"),
        historyCount: document.getElementById("historyAlertsCount"),
    };

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function showPageFeedback(message, isError = false) {
        if (!pageEls.feedback) return;
        pageEls.feedback.textContent = message;
        pageEls.feedback.className = isError ? "form-alert" : "form-alert form-alert-success";
        pageEls.feedback.hidden = false;
        window.setTimeout(() => {
            pageEls.feedback.hidden = true;
        }, 4500);
    }

    // ======================================================================
    // Audio Synthesizer (Unlocked via User Interaction)
    // ======================================================================

    function unlockAudio() {
        const AudioCtor = window.AudioContext || window.webkitAudioContext;
        if (!AudioCtor) {
            return false;
        }
        if (!store.audioCtx) {
            store.audioCtx = new AudioCtor();
        }
        if (store.audioCtx.state === "suspended") {
            store.audioCtx.resume().catch(() => {});
        }
        store.audioUnlocked = store.audioCtx.state === "running";
        updateCapabilityCards();
        return true;
    }

    function playNotificationSound(soundType = "chime") {
        if (!unlockAudio() || !store.audioCtx) {
            return false;
        }
        const ctx = store.audioCtx;
        if (ctx.state === "suspended") {
            return false;
        }

        const now = ctx.currentTime;
        const playTone = (freq, startOffset, duration, type = "sine", peak = 0.16) => {
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = type;
            osc.frequency.setValueAtTime(freq, now + startOffset);
            gain.gain.setValueAtTime(0.0001, now + startOffset);
            gain.gain.exponentialRampToValueAtTime(peak, now + startOffset + 0.02);
            gain.gain.exponentialRampToValueAtTime(0.0001, now + startOffset + duration);
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start(now + startOffset);
            osc.stop(now + startOffset + duration + 0.02);
        };

        if (soundType === "alarm") {
            playTone(880, 0, 0.18, "square", 0.11);
            playTone(660, 0.22, 0.18, "square", 0.11);
            playTone(880, 0.44, 0.22, "square", 0.12);
        } else if (soundType === "bell") {
            playTone(1046.5, 0, 0.45, "triangle", 0.18);
            playTone(1567.98, 0.12, 0.5, "sine", 0.12);
        } else if (soundType === "soft") {
            playTone(523.25, 0, 0.25, "sine", 0.12);
        } else {
            // chime
            playTone(587.33, 0, 0.24, "sine", 0.15);
            playTone(880, 0.16, 0.34, "sine", 0.15);
        }
        return true;
    }

    function triggerVibration(isAlarm = false) {
        if (!("vibrate" in navigator)) {
            return;
        }
        try {
            navigator.vibrate(isAlarm ? [220, 100, 220, 100, 260] : [180, 80, 180]);
        } catch (_err) {
            /* Ignore browser vibration restrictions */
        }
    }

    // ======================================================================
    // Service Worker & Browser Web Notifications API
    // ======================================================================

    async function registerServiceWorker() {
        if (!("serviceWorker" in navigator)) {
            updateCapabilityCards();
            return;
        }
        try {
            store.swRegistration = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
            navigator.serviceWorker.addEventListener("message", (event) => {
                if (event.data && event.data.type === "SSB_NOTIFICATION_ACTION") {
                    pollNotifications();
                }
            });
        } catch (_err) {
            store.swRegistration = null;
        }
        updateCapabilityCards();
    }

    async function requestBrowserPermission() {
        if (!("Notification" in window)) {
            showPageFeedback("This browser does not support the Web Notifications API.", true);
            return;
        }
        try {
            const result = await Notification.requestPermission();
            updateCapabilityCards();
            if (result === "granted") {
                showPageFeedback("Browser notifications enabled!");
            } else {
                showPageFeedback(`Notification permission status: ${result}. In-app reminders remain active.`, true);
            }
        } catch (_err) {
            showPageFeedback("Could not request notification permission.", true);
        }
    }

    async function showSystemNotification(alertObj) {
        if (!("Notification" in window) || Notification.permission !== "granted") {
            return;
        }
        const tag = `ssb-event-${alertObj.id}`;
        const options = {
            body: alertObj.body,
            icon: "/static/images/logo.svg",
            badge: "/static/images/logo.svg",
            tag,
            renotify: true,
            requireInteraction: alertObj.category === "task_start" || alertObj.category === "task_missed",
            data: {
                event_id: alertObj.id,
                category: alertObj.category,
                related_task_id: alertObj.related_task_id,
            },
        };

        if (store.swRegistration && typeof store.swRegistration.showNotification === "function") {
            const actions = [];
            if (alertObj.related_task_id) {
                actions.push({ action: "start", title: "Start Task" });
                actions.push({ action: "complete", title: "Mark Done" });
            }
            actions.push({ action: "snooze", title: "Snooze 5m" });
            options.actions = actions.slice(0, 2);
            try {
                await store.swRegistration.showNotification(alertObj.title, options);
                return;
            } catch (_err) {
                /* Fallback to standard Notification constructor */
            }
        }

        try {
            const notif = new Notification(alertObj.title, options);
            notif.onclick = () => {
                window.focus();
                notif.close();
            };
        } catch (_err) {
            /* Ignore if blocked */
        }
    }

    function claimCrossTabDispatch(alertObj) {
        const key = `ssb-notif-fired:${alertObj.id}:${alertObj.repeat_count}`;
        try {
            if (localStorage.getItem(key)) {
                return false;
            }
            localStorage.setItem(key, String(Date.now()));
            return true;
        } catch (_err) {
            return true;
        }
    }

    async function dispatchTriggeredAlerts(triggeredList) {
        if (!triggeredList || !triggeredList.length) {
            return;
        }
        const settings = store.settings || {};

        for (const alertObj of triggeredList) {
            if (!claimCrossTabDispatch(alertObj)) {
                continue;
            }
            if (settings.sound_enabled) {
                playNotificationSound(settings.sound_type || "chime");
            }
            if (settings.vibration_enabled) {
                triggerVibration(Boolean(settings.alarm_repeat_enabled));
            }
            if (settings.browser_notifications_enabled !== false) {
                await showSystemNotification(alertObj);
            }
        }
    }

    // ======================================================================
    // UI Rendering (Global Banner + Notifications Page)
    // ======================================================================

    function updateCapabilityCards() {
        if (pageEls.permStatus) {
            if (!("Notification" in window)) {
                pageEls.permStatus.textContent = "Unsupported";
            } else {
                const perm = Notification.permission;
                pageEls.permStatus.textContent = perm.charAt(0).toUpperCase() + perm.slice(1);
            }
        }
        if (pageEls.swStatus) {
            if (!("serviceWorker" in navigator)) {
                pageEls.swStatus.textContent = "Unsupported";
            } else {
                pageEls.swStatus.textContent = store.swRegistration ? "Registered" : "Pending";
            }
        }
        if (pageEls.audioStatus) {
            pageEls.audioStatus.textContent =
                store.audioCtx && store.audioCtx.state === "running"
                    ? "Audio Ready"
                    : "Needs Click";
        }
        if (pageEls.vibrationStatus) {
            pageEls.vibrationStatus.textContent = "vibrate" in navigator ? "Supported" : "Unavailable";
        }
    }

    function renderAlertActionsHtml(alertObj) {
        const startBtn = alertObj.related_task_id
            ? `<button type="button" class="btn btn-surface btn-sm" data-notif-action="start" data-event-id="${alertObj.id}">Start Task</button>`
            : "";
        const completeBtn =
            alertObj.related_task_id || alertObj.related_deadline_id
                ? `<button type="button" class="btn btn-secondary btn-sm" data-notif-action="complete" data-event-id="${alertObj.id}">Mark Completed</button>`
                : "";
        return `
            <div class="reminder-actions">
                ${startBtn}
                <button type="button" class="btn btn-secondary btn-sm" data-notif-action="snooze" data-event-id="${alertObj.id}">Snooze 5m</button>
                ${completeBtn}
                <button type="button" class="btn-icon" data-notif-action="dismiss" data-event-id="${alertObj.id}">Dismiss</button>
            </div>
        `;
    }

    function renderGlobalTray() {
        if (!globalEls.tray) return;
        const alerts = store.activeAlerts || [];
        if (!alerts.length) {
            globalEls.tray.innerHTML = "";
            globalEls.tray.hidden = true;
            return;
        }
        globalEls.tray.hidden = false;
        globalEls.tray.innerHTML = alerts
            .slice(0, 3)
            .map(
                (a) => `
                <div class="global-reminder-banner category-${escapeHtml(a.category)}" role="alert">
                    <div class="reminder-banner-main">
                        <div class="reminder-banner-top">
                            <span class="status-pill status-pill-warning">${escapeHtml(a.category.replace("_", " ").toUpperCase())}</span>
                            <span class="reminder-repeat-tag">Alert #${a.repeat_count}</span>
                        </div>
                        <strong class="reminder-banner-title">${escapeHtml(a.title)}</strong>
                        <p class="reminder-banner-body">${escapeHtml(a.body)}</p>
                    </div>
                    ${renderAlertActionsHtml(a)}
                </div>
            `
            )
            .join("");
    }

    function renderNotificationsPageLists() {
        if (pageEls.activeAlertsCount) {
            pageEls.activeAlertsCount.textContent = String(store.activeAlerts.length);
        }
        if (pageEls.activeAlertsContainer) {
            if (!store.activeAlerts.length) {
                pageEls.activeAlertsContainer.innerHTML =
                    '<p class="empty-inline-note">No active reminders right now.</p>';
            } else {
                pageEls.activeAlertsContainer.innerHTML = store.activeAlerts
                    .map(
                        (a) => `
                        <article class="history-row reminder-card-item">
                            <div class="history-main">
                                <div class="history-title-row">
                                    <strong>${escapeHtml(a.title)}</strong>
                                    <span class="status-pill status-pill-warning">Repeat #${a.repeat_count}</span>
                                </div>
                                <p class="task-desc">${escapeHtml(a.body)}</p>
                                ${renderAlertActionsHtml(a)}
                            </div>
                        </article>
                    `
                    )
                    .join("");
            }
        }

        if (pageEls.historyCount) {
            pageEls.historyCount.textContent = String(store.history.length);
        }
        if (pageEls.historyContainer) {
            if (!store.history.length) {
                pageEls.historyContainer.innerHTML =
                    '<p class="empty-inline-note">No notifications recorded yet.</p>';
            } else {
                pageEls.historyContainer.innerHTML = store.history
                    .map(
                        (h) => `
                        <article class="history-row">
                            <div class="history-main">
                                <div class="history-title-row">
                                    <strong>${escapeHtml(h.title)}</strong>
                                    <span class="status-pill">${escapeHtml(h.status)}</span>
                                </div>
                                <div class="history-meta-row">
                                    <span>${escapeHtml(h.body)}</span>
                                </div>
                            </div>
                        </article>
                    `
                    )
                    .join("");
            }
        }
    }

    function renderDeadlinesList() {
        if (!pageEls.deadlinesList) return;
        if (!store.deadlines.length) {
            pageEls.deadlinesList.innerHTML =
                '<p class="empty-inline-note">No exam or assignment deadlines added yet.</p>';
            return;
        }
        pageEls.deadlinesList.innerHTML = store.deadlines
            .map((dl) => {
                const doneCls = dl.is_completed ? "is-completed" : "";
                const chkCls = dl.is_completed ? "checked" : "";
                return `
                    <article class="history-row ${doneCls}">
                        <div class="item-row-left">
                            <button type="button" class="task-check-btn ${chkCls}" data-dl-toggle="${dl.id}" aria-label="Toggle deadline completion">
                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                            </button>
                            <div class="history-main">
                                <div class="history-title-row">
                                    <strong class="task-title">${escapeHtml(dl.title)}</strong>
                                    <span class="subject-chip">${escapeHtml(dl.kind)}</span>
                                    <span class="status-pill">${escapeHtml(dl.subject)}</span>
                                </div>
                                <div class="history-meta-row">
                                    <span>Due: <strong>${escapeHtml(dl.due_date)} ${escapeHtml(dl.due_time)}</strong></span>
                                </div>
                            </div>
                        </div>
                        <button type="button" class="btn-icon btn-icon-danger" data-dl-delete="${dl.id}">Delete</button>
                    </article>
                `;
            })
            .join("");
    }

    // ======================================================================
    // API Polling & Action Handlers
    // ======================================================================

    async function pollNotifications() {
        try {
            const resp = await fetch("/api/notifications/poll");
            if (!resp.ok) return;
            const data = await resp.json();
            store.settings = data.settings;
            store.activeAlerts = data.active_alerts || [];
            store.history = data.history || [];
            renderGlobalTray();
            renderNotificationsPageLists();
            await dispatchTriggeredAlerts(data.trigger_alerts || []);
        } catch (_err) {
            /* Keep polling quietly */
        }
    }

    async function handleReminderAction(eventId, action) {
        try {
            const resp = await fetch(`/api/notifications/${eventId}/action`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ action }),
            });
            const data = await resp.json();
            if (!resp.ok) {
                throw new Error(data.error || "Action failed.");
            }
            if (data.state) {
                store.settings = data.state.settings;
                store.activeAlerts = data.state.active_alerts || [];
                store.history = data.state.history || [];
                renderGlobalTray();
                renderNotificationsPageLists();
            }
            if (action === "start") {
                window.location.href = "/focus";
                return;
            }
            if (action === "complete" && (window.location.pathname === "/" || window.location.pathname === "/tasks")) {
                window.location.reload();
            }
        } catch (err) {
            showPageFeedback(err.message, true);
        }
    }

    // Unlock audio naturally on first user gesture anywhere
    document.addEventListener("pointerdown", () => unlockAudio(), { once: true });

    document.addEventListener("click", (event) => {
        const actionBtn = event.target.closest("[data-notif-action]");
        if (actionBtn) {
            unlockAudio();
            const action = actionBtn.dataset.notifAction;
            const eventId = Number(actionBtn.dataset.eventId);
            if (eventId && action) {
                handleReminderAction(eventId, action);
            }
            return;
        }

        const dlToggle = event.target.closest("[data-dl-toggle]");
        if (dlToggle) {
            const dlId = Number(dlToggle.dataset.dlToggle);
            fetch(`/api/notifications/deadlines/${dlId}/toggle`, { method: "PATCH" })
                .then((r) => r.json())
                .then((d) => {
                    if (d.deadline) {
                        store.deadlines = store.deadlines.map((x) => (x.id === dlId ? d.deadline : x));
                        renderDeadlinesList();
                        pollNotifications();
                    }
                });
            return;
        }

        const dlDelete = event.target.closest("[data-dl-delete]");
        if (dlDelete) {
            const dlId = Number(dlDelete.dataset.dlDelete);
            fetch(`/api/notifications/deadlines/${dlId}`, { method: "DELETE" })
                .then((r) => {
                    if (r.ok) {
                        store.deadlines = store.deadlines.filter((x) => x.id !== dlId);
                        renderDeadlinesList();
                        pollNotifications();
                    }
                });
        }
    });

    if (pageEls.reqPermBtn) {
        pageEls.reqPermBtn.addEventListener("click", requestBrowserPermission);
    }

    if (pageEls.unlockAudioBtn) {
        pageEls.unlockAudioBtn.addEventListener("click", () => {
            const tone = pageEls.soundType ? pageEls.soundType.value : "chime";
            const played = playNotificationSound(tone);
            triggerVibration(false);
            updateCapabilityCards();
            if (played) {
                showPageFeedback(`Audio unlocked and played '${tone}' test alert.`);
            } else {
                showPageFeedback("Web Audio API could not start in this browser.", true);
            }
        });
    }

    if (pageEls.previewSoundBtn) {
        pageEls.previewSoundBtn.addEventListener("click", () => {
            const tone = pageEls.soundType ? pageEls.soundType.value : "chime";
            playNotificationSound(tone);
            updateCapabilityCards();
        });
    }

    if (pageEls.settingsForm) {
        pageEls.settingsForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            unlockAudio();
            const payload = {
                sound_type: pageEls.soundType.value,
                repeat_interval_minutes: Number(pageEls.repeatMins.value),
                lead_minutes_before_task: Number(pageEls.taskLeadMins.value),
                deadline_lead_hours: Number(pageEls.deadlineHours.value),
                sound_enabled: pageEls.soundEnabled.checked,
                vibration_enabled: pageEls.vibrationEnabled.checked,
                browser_notifications_enabled: pageEls.browserEnabled.checked,
                alarm_repeat_enabled: pageEls.alarmRepeat.checked,
                missed_task_alerts: pageEls.missedAlerts.checked,
                break_alerts: pageEls.breakAlerts.checked,
                deadline_alerts: pageEls.deadlineAlerts.checked,
            };
            try {
                const resp = await fetch("/api/notifications/settings", {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                const data = await resp.json();
                if (!resp.ok) {
                    throw new Error(data.error || "Could not save settings.");
                }
                store.settings = data.settings;
                showPageFeedback("Notification settings saved to SQLite.");
                pollNotifications();
            } catch (err) {
                showPageFeedback(err.message, true);
            }
        });
    }

    if (pageEls.deadlineForm) {
        pageEls.deadlineForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            const payload = {
                kind: pageEls.dlKind.value,
                subject: pageEls.dlSubject.value.trim(),
                title: pageEls.dlTitle.value.trim(),
                due_date: pageEls.dlDate.value,
                due_time: pageEls.dlTime.value,
            };
            try {
                const resp = await fetch("/api/notifications/deadlines", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                const data = await resp.json();
                if (!resp.ok) {
                    throw new Error(data.error || "Could not add deadline.");
                }
                store.deadlines.push(data.deadline);
                pageEls.dlTitle.value = "";
                pageEls.dlSubject.value = "";
                renderDeadlinesList();
                showPageFeedback("Deadline saved.");
                pollNotifications();
            } catch (err) {
                showPageFeedback(err.message, true);
            }
        });
    }

    // Hydrate initial page JSON if on /notifications
    const initNotifNode = document.getElementById("initialNotifState");
    const initDlNode = document.getElementById("initialDeadlinesData");
    if (initNotifNode) {
        try {
            const parsed = JSON.parse(initNotifNode.textContent || "{}");
            store.settings = parsed.settings || null;
            store.activeAlerts = parsed.active_alerts || [];
            store.history = parsed.history || [];
        } catch (_err) {}
    }
    if (initDlNode) {
        try {
            store.deadlines = JSON.parse(initDlNode.textContent || "[]");
        } catch (_err) {}
    }

    registerServiceWorker();
    updateCapabilityCards();
    renderGlobalTray();
    renderNotificationsPageLists();
    renderDeadlinesList();

    pollNotifications();
    window.setInterval(pollNotifications, 15000);
    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") {
            pollNotifications();
        }
    });
});
