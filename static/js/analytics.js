/* Smart Student Buddy — Study Time Analytics Controller */

document.addEventListener("DOMContentLoaded", () => {
    const initialNode = document.getElementById("initialAnalyticsData");
    if (!initialNode) {
        return;
    }

    let initialData = {};
    try {
        initialData = JSON.parse(initialNode.textContent || "{}");
    } catch (_err) {
        initialData = {};
    }

    const store = {
        data: initialData,
        selectedDate: initialData.selected_date || new Date().toISOString().slice(0, 10),
        subjectScope: (initialData.subject_analysis && initialData.subject_analysis.scope) || "month",
        charts: {
            weekly: null,
            monthly: null,
            subject: null,
        },
    };

    const els = {
        dateInput: document.getElementById("analyticsDateInput"),
        prevDayBtn: document.getElementById("analyticsPrevDayBtn"),
        todayBtn: document.getElementById("analyticsTodayBtn"),
        nextDayBtn: document.getElementById("analyticsNextDayBtn"),
        refreshBtn: document.getElementById("analyticsRefreshBtn"),
        scopeSelect: document.getElementById("subjectScopeSelect"),
        dailyDateLabel: document.getElementById("dailyReportDateLabel"),
        dailyProdPill: document.getElementById("dailyProductivityPill"),
        dailyStudyVal: document.getElementById("dailyStudyTimeVal"),
        dailyBreakVal: document.getElementById("dailyBreakTimeVal"),
        dailyCompletedVal: document.getElementById("dailyCompletedVal"),
        dailyPendingVal: document.getElementById("dailyPendingVal"),
        dailyProdBadge: document.getElementById("dailyProdBadge"),
        dailyProdBar: document.getElementById("dailyProdBar"),
        dailyProdFormula: document.getElementById("dailyProdFormulaText"),
        dailySubjects: document.getElementById("dailySubjectsContainer"),
        weeklyRangeLabel: document.getElementById("weeklyRangeLabel"),
        weeklyTasksPill: document.getElementById("weeklyTasksPill"),
        weeklyTotalVal: document.getElementById("weeklyTotalVal"),
        weeklyAvgVal: document.getElementById("weeklyAvgVal"),
        weeklyCompletedVal: document.getElementById("weeklyCompletedVal"),
        weeklyPlannedCompareVal: document.getElementById("weeklyPlannedCompareVal"),
        weeklyBestDayVal: document.getElementById("weeklyBestDayVal"),
        weeklyLeastDayVal: document.getElementById("weeklyLeastDayVal"),
        weeklyPlannedTimeVal: document.getElementById("weeklyPlannedTimeVal"),
        weeklyActualTimeVal: document.getElementById("weeklyActualTimeVal"),
        monthlyLabel: document.getElementById("monthlyLabel"),
        monthlyComparePill: document.getElementById("monthlyComparePill"),
        monthlyTotalVal: document.getElementById("monthlyTotalVal"),
        monthlyAvgVal: document.getElementById("monthlyAvgVal"),
        monthlyBestDayVal: document.getElementById("monthlyBestDayVal"),
        subjectScopeLabel: document.getElementById("subjectScopeLabel"),
        subjectBucketsGrid: document.getElementById("subjectBucketsGrid"),
        rawSubjectsContainer: document.getElementById("rawSubjectsContainer"),
        weeklyCanvas: document.getElementById("weeklyAnalyticsChart"),
        monthlyCanvas: document.getElementById("monthlyAnalyticsChart"),
        subjectCanvas: document.getElementById("subjectAnalysisChart"),
    };

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function themeTokens() {
        const styles = getComputedStyle(document.documentElement);
        return {
            textMuted: styles.getPropertyValue("--text-muted").trim() || "#64748b",
            borderColor: styles.getPropertyValue("--border-color").trim() || "#e2e8f0",
            primary: styles.getPropertyValue("--primary").trim() || "#4f46e5",
            accent: styles.getPropertyValue("--accent").trim() || "#0ea5e9",
            success: styles.getPropertyValue("--success").trim() || "#059669",
            warning: styles.getPropertyValue("--warning").trim() || "#d97706",
            danger: styles.getPropertyValue("--danger").trim() || "#dc2626",
        };
    }

    function renderDom() {
        const d = store.data.daily || {};
        const w = store.data.weekly || {};
        const m = store.data.monthly || {};
        const s = store.data.subject_analysis || {};

        if (els.dateInput) els.dateInput.value = store.selectedDate;
        if (els.dailyDateLabel) els.dailyDateLabel.textContent = d.date_label || "";
        if (els.dailyProdPill) els.dailyProdPill.textContent = `${d.productivity_pct || 0}% Productivity`;
        if (els.dailyStudyVal) els.dailyStudyVal.textContent = d.total_study_formatted || "0h 0m";
        if (els.dailyBreakVal) els.dailyBreakVal.textContent = d.total_break_formatted || "0h 0m";
        if (els.dailyCompletedVal) els.dailyCompletedVal.textContent = String(d.completed_tasks || 0);
        if (els.dailyPendingVal) els.dailyPendingVal.textContent = String(d.pending_tasks || 0);
        if (els.dailyProdBadge) els.dailyProdBadge.textContent = `${d.productivity_pct || 0}%`;
        if (els.dailyProdBar) els.dailyProdBar.style.width = `${d.productivity_pct || 0}%`;
        if (els.dailyProdFormula) {
            els.dailyProdFormula.textContent = `${d.completed_tasks || 0} completed out of ${d.total_tasks || 0} total task(s) on this date.`;
        }

        if (els.dailySubjects) {
            const list = d.subjects || [];
            els.dailySubjects.innerHTML = list.length
                ? list
                      .map(
                          (item) => `
                        <div class="history-row">
                            <div class="history-title-row">
                                <strong>${escapeHtml(item.subject)}</strong>
                                <span class="subject-chip">${escapeHtml(item.category)}</span>
                            </div>
                            <span class="history-duration-val">${escapeHtml(item.formatted)} (${escapeHtml(item.hours)}h)</span>
                        </div>
                    `
                      )
                      .join("")
                : '<p class="empty-inline-note">No active study sessions logged on this date.</p>';
        }

        // Weekly
        if (els.weeklyRangeLabel) els.weeklyRangeLabel.textContent = w.week_label || "";
        if (els.weeklyTasksPill) {
            els.weeklyTasksPill.textContent = `${w.completed_tasks || 0} / ${w.total_tasks || 0} tasks completed`;
        }
        if (els.weeklyTotalVal) els.weeklyTotalVal.textContent = w.total_study_formatted || "0h 0m";
        if (els.weeklyAvgVal) els.weeklyAvgVal.textContent = w.average_daily_formatted || "0h 0m";
        if (els.weeklyCompletedVal) els.weeklyCompletedVal.textContent = String(w.completed_tasks || 0);
        if (els.weeklyPlannedCompareVal) {
            els.weeklyPlannedCompareVal.textContent = `${w.planned_vs_actual_pct || 0}%`;
        }
        if (els.weeklyBestDayVal) els.weeklyBestDayVal.textContent = w.best_day_label || "—";
        if (els.weeklyLeastDayVal) els.weeklyLeastDayVal.textContent = w.least_day_label || "—";
        if (els.weeklyPlannedTimeVal) els.weeklyPlannedTimeVal.textContent = w.planned_formatted || "0h 0m";
        if (els.weeklyActualTimeVal) els.weeklyActualTimeVal.textContent = w.total_study_formatted || "0h 0m";

        // Monthly
        if (els.monthlyLabel) els.monthlyLabel.textContent = m.month_label || "";
        if (els.monthlyComparePill) els.monthlyComparePill.textContent = m.comparison_label || "";
        if (els.monthlyTotalVal) els.monthlyTotalVal.textContent = m.total_study_formatted || "0h 0m";
        if (els.monthlyAvgVal) els.monthlyAvgVal.textContent = m.average_daily_formatted || "0h 0m";
        if (els.monthlyBestDayVal) els.monthlyBestDayVal.textContent = m.best_day_label || "—";

        // Subject Analysis
        if (els.subjectScopeLabel) els.subjectScopeLabel.textContent = s.scope_label || "";
        if (els.subjectBucketsGrid) {
            const buckets = s.buckets || [];
            els.subjectBucketsGrid.innerHTML = buckets
                .map(
                    (b) => `
                    <article class="card stat-card">
                        <span class="stat-title">${escapeHtml(b.name)}</span>
                        <p class="stat-value">${escapeHtml(b.formatted)}</p>
                        <p class="stat-meta">${escapeHtml(b.hours)} hrs</p>
                    </article>
                `
                )
                .join("");
        }

        if (els.rawSubjectsContainer) {
            const raw = s.raw_subjects || [];
            els.rawSubjectsContainer.innerHTML = raw.length
                ? raw
                      .map(
                          (item) => `
                        <div class="history-row">
                            <div class="history-title-row">
                                <strong>${escapeHtml(item.subject)}</strong>
                                <span class="subject-chip">${escapeHtml(item.category)}</span>
                            </div>
                            <span class="history-duration-val">${escapeHtml(item.formatted)} (${escapeHtml(item.hours)}h)</span>
                        </div>
                    `
                      )
                      .join("")
                : '<p class="empty-inline-note">Complete study sessions in Focus Room to see subject-level breakdowns.</p>';
        }
    }

    function renderCharts() {
        if (typeof Chart === "undefined") {
            return;
        }
        const tokens = themeTokens();
        const wChart = (store.data.weekly && store.data.weekly.chart) || {
            labels: [],
            actual_hours: [],
            planned_hours: [],
        };
        const mChart = (store.data.monthly && store.data.monthly.chart) || {
            labels: [],
            hours: [],
        };
        const sChart = (store.data.subject_analysis && store.data.subject_analysis.chart) || {
            labels: [],
            hours: [],
        };

        if (store.charts.weekly) store.charts.weekly.destroy();
        if (els.weeklyCanvas) {
            store.charts.weekly = new Chart(els.weeklyCanvas, {
                type: "bar",
                data: {
                    labels: wChart.labels,
                    datasets: [
                        {
                            label: "Actual Study (hrs)",
                            data: wChart.actual_hours,
                            backgroundColor: "rgba(79, 70, 229, 0.8)",
                            borderColor: tokens.primary,
                            borderWidth: 1.5,
                            borderRadius: 6,
                        },
                        {
                            label: "Planned Tasks (hrs)",
                            data: wChart.planned_hours,
                            backgroundColor: "rgba(14, 165, 233, 0.45)",
                            borderColor: tokens.accent,
                            borderWidth: 1.5,
                            borderRadius: 6,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { labels: { color: tokens.textMuted } },
                    },
                    scales: {
                        x: {
                            grid: { display: false },
                            ticks: { color: tokens.textMuted },
                        },
                        y: {
                            beginAtZero: true,
                            suggestedMax: 4,
                            grid: { color: tokens.borderColor },
                            ticks: {
                                color: tokens.textMuted,
                                callback: (v) => `${v}h`,
                            },
                        },
                    },
                },
            });
        }

        if (store.charts.monthly) store.charts.monthly.destroy();
        if (els.monthlyCanvas) {
            store.charts.monthly = new Chart(els.monthlyCanvas, {
                type: "line",
                data: {
                    labels: mChart.labels,
                    datasets: [
                        {
                            label: "Daily Study Hours",
                            data: mChart.hours,
                            borderColor: tokens.primary,
                            backgroundColor: "rgba(79, 70, 229, 0.14)",
                            fill: true,
                            tension: 0.3,
                            pointRadius: 3,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { labels: { color: tokens.textMuted } },
                    },
                    scales: {
                        x: {
                            grid: { display: false },
                            ticks: { color: tokens.textMuted },
                        },
                        y: {
                            beginAtZero: true,
                            suggestedMax: 4,
                            grid: { color: tokens.borderColor },
                            ticks: {
                                color: tokens.textMuted,
                                callback: (v) => `${v}h`,
                            },
                        },
                    },
                },
            });
        }

        if (store.charts.subject) store.charts.subject.destroy();
        if (els.subjectCanvas) {
            store.charts.subject = new Chart(els.subjectCanvas, {
                type: "doughnut",
                data: {
                    labels: sChart.labels,
                    datasets: [
                        {
                            data: sChart.hours,
                            backgroundColor: [
                                "#ef4444",
                                "#3b82f6",
                                "#10b981",
                                "#f59e0b",
                                "#8b5cf6",
                            ],
                            borderWidth: 1,
                        },
                    ],
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: "bottom",
                            labels: { color: tokens.textMuted },
                        },
                        tooltip: {
                            callbacks: {
                                label: (ctx) => `${ctx.label}: ${ctx.parsed} hrs`,
                            },
                        },
                    },
                },
            });
        }
    }

    async function fetchAnalytics(dateStr = store.selectedDate, scope = store.subjectScope) {
        const params = new URLSearchParams({
            date: dateStr,
            subject_scope: scope,
        });
        try {
            const resp = await fetch(`/api/analytics?${params.toString()}`);
            if (!resp.ok) return;
            const payload = await resp.json();
            store.data = payload;
            store.selectedDate = payload.selected_date;
            store.subjectScope = payload.subject_analysis.scope;
            renderDom();
            renderCharts();
        } catch (_err) {
            /* Keep current view */
        }
    }

    function shiftDay(delta) {
        const parts = store.selectedDate.split("-").map(Number);
        const dt = new Date(parts[0], parts[1] - 1, parts[2]);
        dt.setDate(dt.getDate() + delta);
        const iso = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
        fetchAnalytics(iso, store.subjectScope);
    }

    if (els.dateInput) {
        els.dateInput.addEventListener("change", () => {
            if (els.dateInput.value) {
                fetchAnalytics(els.dateInput.value, store.subjectScope);
            }
        });
    }
    if (els.prevDayBtn) els.prevDayBtn.addEventListener("click", () => shiftDay(-1));
    if (els.nextDayBtn) els.nextDayBtn.addEventListener("click", () => shiftDay(1));
    if (els.todayBtn) {
        els.todayBtn.addEventListener("click", () => {
            fetchAnalytics(new Date().toISOString().slice(0, 10), store.subjectScope);
        });
    }
    if (els.refreshBtn) {
        els.refreshBtn.addEventListener("click", () => fetchAnalytics(store.selectedDate, store.subjectScope));
    }
    if (els.scopeSelect) {
        els.scopeSelect.addEventListener("change", () => {
            fetchAnalytics(store.selectedDate, els.scopeSelect.value);
        });
    }

    // Re-theme charts when dark/light mode toggles
    const themeToggle = document.getElementById("themeToggle");
    if (themeToggle) {
        themeToggle.addEventListener("click", () => {
            window.setTimeout(renderCharts, 30);
        });
    }

    // Auto-update when study session completes in Focus Room (cross-tab or refocus)
    if ("BroadcastChannel" in window) {
        const channel = new BroadcastChannel("ssb-analytics");
        channel.addEventListener("message", () => {
            fetchAnalytics(store.selectedDate, store.subjectScope);
        });
    }
    window.addEventListener("storage", (event) => {
        if (event.key === "ssb-last-focus-completed") {
            fetchAnalytics(store.selectedDate, store.subjectScope);
        }
    });
    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") {
            fetchAnalytics(store.selectedDate, store.subjectScope);
        }
    });

    renderDom();
    renderCharts();
});
