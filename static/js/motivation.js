/* Smart Student Buddy — Motivation, Goals, Badges & Optional Leaderboard */

document.addEventListener("DOMContentLoaded", () => {
    const dataNode = document.getElementById("initialMotivationData");
    if (!dataNode) return;

    let state = {};
    try {
        state = JSON.parse(dataNode.textContent || "{}");
    } catch (_err) {
        state = {};
    }

    const els = {
        feedback: document.getElementById("motivationFeedback"),
        headline: document.getElementById("motHeadline"),
        message: document.getElementById("motMessage"),
        streakPill: document.getElementById("motStreakPill"),
        pointsVal: document.getElementById("motPointsVal"),
        streakVal: document.getElementById("motStreakVal"),
        goalsMetVal: document.getElementById("motGoalsMetVal"),
        badgesVal: document.getElementById("motBadgesVal"),
        goalsProgress: document.getElementById("goalsProgressContainer"),
        goalsForm: document.getElementById("goalsForm"),
        goalHours: document.getElementById("goalHoursInput"),
        goalTasks: document.getElementById("goalTasksInput"),
        goalDays: document.getElementById("goalDaysInput"),
        goalName: document.getElementById("goalDisplayName"),
        goalLeaderboard: document.getElementById("goalLeaderboardToggle"),
        recordsContainer: document.getElementById("recordsContainer"),
        badgesGrid: document.getElementById("badgesFullGrid"),
        weeklyCompBody: document.getElementById("weeklyComparisonBody"),
        monthlyReportBody: document.getElementById("monthlyReportBody"),
        leaderboardCard: document.getElementById("friendsLeaderboardCard"),
        addFriendForm: document.getElementById("addFriendForm"),
        friendName: document.getElementById("friendNameInput"),
        friendPoints: document.getElementById("friendPointsInput"),
        friendStreak: document.getElementById("friendStreakInput"),
        friendTasks: document.getElementById("friendTasksInput"),
        leaderboardList: document.getElementById("leaderboardListContainer"),
    };

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function showBanner(msg, isError = false) {
        if (!els.feedback) return;
        els.feedback.textContent = msg;
        els.feedback.className = isError ? "form-alert" : "form-alert form-alert-success";
        els.feedback.hidden = false;
        window.setTimeout(() => {
            els.feedback.hidden = true;
        }, 4500);
    }

    function renderAll() {
        const pts = state.points || { total: 0, breakdown: {} };
        const strk = state.streak || { current: 0, longest: 0 };
        const g = state.goals || {};
        const rec = state.records || {};
        const wc = state.weekly_comparison || {};
        const mr = state.monthly_report || {};
        const mot = state.motivational || {};

        if (els.headline) els.headline.textContent = mot.headline || "";
        if (els.message) els.message.textContent = mot.message || "";
        if (els.streakPill) {
            els.streakPill.textContent = `${strk.current}-Day Streak · ${pts.total} pts`;
        }
        if (els.pointsVal) els.pointsVal.textContent = `${pts.total} pts`;
        if (els.streakVal) els.streakVal.textContent = `${strk.current} day(s)`;
        if (els.goalsMetVal) els.goalsMetVal.textContent = `${g.goals_met_count || 0} / 3`;
        if (els.badgesVal) els.badgesVal.textContent = `${state.unlocked_count || 0} / ${state.total_badges || 0}`;

        if (els.goalsProgress) {
            els.goalsProgress.innerHTML = `
                <div class="goal-meter">
                    <div class="breakdown-row">
                        <span class="breakdown-label">Study Hours (${g.current_hours} / ${g.weekly_study_hours_goal} hrs)</span>
                        <span class="breakdown-value">${g.hours_pct}%</span>
                    </div>
                    <div class="progress-track"><div class="progress-fill" style="width: ${g.hours_pct}%;"></div></div>
                </div>
                <div class="goal-meter">
                    <div class="breakdown-row">
                        <span class="breakdown-label">Tasks Completed (${g.current_tasks} / ${g.weekly_tasks_goal} tasks)</span>
                        <span class="breakdown-value">${g.tasks_pct}%</span>
                    </div>
                    <div class="progress-track"><div class="progress-fill" style="width: ${g.tasks_pct}%;"></div></div>
                </div>
                <div class="goal-meter">
                    <div class="breakdown-row">
                        <span class="breakdown-label">Consistent Active Days (${g.current_active_days} / ${g.weekly_active_days_goal} days)</span>
                        <span class="breakdown-value">${g.days_pct}%</span>
                    </div>
                    <div class="progress-track"><div class="progress-fill" style="width: ${g.days_pct}%;"></div></div>
                </div>
            `;
        }

        if (els.recordsContainer) {
            const bd = pts.breakdown || {};
            els.recordsContainer.innerHTML = `
                <div class="breakdown-row"><span class="breakdown-label">Longest Daily Streak</span><span class="breakdown-value">${escapeHtml(rec.longest_streak)}</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Best Single Day Study</span><span class="breakdown-value">${escapeHtml(rec.best_study_day)}</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Most Tasks in One Day</span><span class="breakdown-value">${escapeHtml(rec.most_tasks_day)}</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Points from Completed Tasks</span><span class="breakdown-value">${bd.tasks || 0} pts</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Points from Assignments &amp; Revisions</span><span class="breakdown-value">${(bd.assignments || 0) + (bd.revisions || 0)} pts</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Focus Consistency (Daily Capped)</span><span class="breakdown-value">${bd.focus_consistency || 0} pts</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Streak &amp; Weekly Goal Bonuses</span><span class="breakdown-value">${(bd.streak_bonus || 0) + (bd.goal_bonus || 0)} pts</span></div>
            `;
        }

        if (els.badgesGrid) {
            els.badgesGrid.innerHTML = (state.badges || [])
                .map(
                    (b) => `
                    <article class="badge-card ${b.unlocked ? "is-unlocked" : "is-locked"}">
                        <div class="badge-card-top">
                            <span class="subject-chip">${escapeHtml(b.category)}</span>
                            <span class="status-pill ${b.unlocked ? "status-pill-success" : ""}">${b.unlocked ? "Unlocked" : "Locked"}</span>
                        </div>
                        <h4 class="badge-card-title">${escapeHtml(b.title)}</h4>
                        <p class="badge-card-desc">${escapeHtml(b.description)}</p>
                    </article>
                `
                )
                .join("");
        }

        if (els.weeklyCompBody) {
            els.weeklyCompBody.innerHTML = `
                <div class="breakdown-row"><span class="breakdown-label">This Week Study</span><span class="breakdown-value">${escapeHtml(wc.this_week_hours)}</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Last Week Study</span><span class="breakdown-value">${escapeHtml(wc.last_week_hours)}</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Hours Change</span><span class="breakdown-value">${wc.hours_delta >= 0 ? "+" : ""}${wc.hours_delta} hrs</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Completed Tasks (This vs Last)</span><span class="breakdown-value">${wc.this_week_tasks} vs ${wc.last_week_tasks}</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Active Days (This vs Last)</span><span class="breakdown-value">${wc.this_week_active_days} vs ${wc.last_week_active_days} days</span></div>
            `;
        }

        if (els.monthlyReportBody) {
            els.monthlyReportBody.innerHTML = `
                <div class="breakdown-row"><span class="breakdown-label">Monthly Study Total</span><span class="breakdown-value">${escapeHtml(mr.total_study_formatted)}</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Monthly Daily Average</span><span class="breakdown-value">${escapeHtml(mr.average_daily_formatted)}</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Best Study Day</span><span class="breakdown-value">${escapeHtml(mr.best_day_label)}</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Tasks Completed This Month</span><span class="breakdown-value">${mr.completed_tasks || 0}</span></div>
                <div class="breakdown-row"><span class="breakdown-label">Consistent Active Days</span><span class="breakdown-value">${mr.active_days || 0} days</span></div>
                <div class="breakdown-row"><span class="breakdown-label">vs Previous Month</span><span class="breakdown-value">${escapeHtml(mr.comparison_label)}</span></div>
            `;
        }

        if (els.leaderboardCard) {
            els.leaderboardCard.hidden = !g.leaderboard_enabled;
        }
        if (els.leaderboardList) {
            const entries = state.leaderboard || [];
            els.leaderboardList.innerHTML = entries
                .map((e, idx) => {
                    const selfCls = e.is_self ? "leaderboard-self" : "";
                    const removeBtn = !e.is_self
                        ? `<button type="button" class="btn-icon btn-icon-danger" data-friend-del="${e.id}">Remove</button>`
                        : '<span class="status-pill status-pill-info">You</span>';
                    return `
                        <div class="history-row ${selfCls}">
                            <div class="history-main">
                                <div class="history-title-row">
                                    <strong>#${idx + 1} ${escapeHtml(e.name)}</strong>
                                    <span class="subject-chip">${e.points} pts</span>
                                    <span class="status-pill">${e.streak_days}d streak</span>
                                    <span class="status-pill">${e.tasks_completed} tasks</span>
                                </div>
                            </div>
                            ${removeBtn}
                        </div>
                    `;
                })
                .join("");
        }
    }

    if (els.goalsForm) {
        els.goalsForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            try {
                const resp = await fetch("/api/motivation/goals", {
                    method: "PUT",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        weekly_study_hours_goal: Number(els.goalHours.value),
                        weekly_tasks_goal: Number(els.goalTasks.value),
                        weekly_active_days_goal: Number(els.goalDays.value),
                        display_name: els.goalName.value.trim(),
                        leaderboard_enabled: els.goalLeaderboard.checked,
                    }),
                });
                const data = await resp.json();
                if (!resp.ok) throw new Error(data.error || "Could not save goals.");
                state = data;
                renderAll();
                showBanner("Weekly goals and preferences saved to SQLite.");
            } catch (err) {
                showBanner(err.message, true);
            }
        });
    }

    if (els.addFriendForm) {
        els.addFriendForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            try {
                const resp = await fetch("/api/motivation/friends", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        friend_name: els.friendName.value.trim(),
                        points: Number(els.friendPoints.value),
                        streak_days: Number(els.friendStreak.value),
                        tasks_completed: Number(els.friendTasks.value),
                    }),
                });
                const data = await resp.json();
                if (!resp.ok) throw new Error(data.error || "Could not add friend.");
                state = data.motivation;
                els.friendName.value = "";
                renderAll();
                showBanner("Friend added to leaderboard.");
            } catch (err) {
                showBanner(err.message, true);
            }
        });
    }

    if (els.leaderboardList) {
        els.leaderboardList.addEventListener("click", async (e) => {
            const delBtn = e.target.closest("[data-friend-del]");
            if (!delBtn) return;
            try {
                const resp = await fetch(`/api/motivation/friends/${delBtn.dataset.friendDel}`, {
                    method: "DELETE",
                });
                const data = await resp.json();
                if (!resp.ok) throw new Error(data.error || "Could not remove friend.");
                state = data.motivation;
                renderAll();
            } catch (err) {
                showBanner(err.message, true);
            }
        });
    }

    renderAll();
});
