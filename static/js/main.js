/* Smart Student Buddy — Client UI Controllers */

let weeklyChartInstance = null;

document.addEventListener("DOMContentLoaded", () => {
    initSidebarDrawer();
    initThemeToggle();
    initLiveDateTime();
    initWeeklyStudyChart();
});

function initSidebarDrawer() {
    const toggleBtn = document.getElementById("menuToggle");
    const closeBtn = document.getElementById("sidebarClose");
    const sidebar = document.getElementById("appSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");

    if (!toggleBtn || !sidebar) {
        return;
    }

    const setOpen = (isOpen) => {
        sidebar.classList.toggle("open", isOpen);
        toggleBtn.setAttribute("aria-expanded", String(isOpen));
        if (backdrop) {
            backdrop.classList.toggle("visible", isOpen);
        }
    };

    toggleBtn.addEventListener("click", () => {
        setOpen(!sidebar.classList.contains("open"));
    });

    if (closeBtn) {
        closeBtn.addEventListener("click", () => setOpen(false));
    }

    if (backdrop) {
        backdrop.addEventListener("click", () => setOpen(false));
    }

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && sidebar.classList.contains("open")) {
            setOpen(false);
        }
    });
}

function initThemeToggle() {
    const toggleBtn = document.getElementById("themeToggle");
    const label = document.getElementById("themeLabel");
    const root = document.documentElement;

    const syncThemeLabel = (theme) => {
        if (label) {
            label.textContent = theme === "dark" ? "Light Mode" : "Dark Mode";
        }
    };

    const currentTheme = root.getAttribute("data-theme") || "light";
    syncThemeLabel(currentTheme);

    if (!toggleBtn) {
        return;
    }

    toggleBtn.addEventListener("click", () => {
        const active = root.getAttribute("data-theme") === "dark" ? "dark" : "light";
        const nextTheme = active === "dark" ? "light" : "dark";
        root.setAttribute("data-theme", nextTheme);
        try {
            localStorage.setItem("ssb-theme", nextTheme);
        } catch (_err) {
            /* Ignore storage restriction errors */
        }
        syncThemeLabel(nextTheme);
        updateChartTheme();
    });
}

function initLiveDateTime() {
    const liveClockEl = document.getElementById("liveDateTime");
    const welcomeDateEl = document.getElementById("welcomeDateDisplay");

    const updateClock = () => {
        const now = new Date();
        const datePart = new Intl.DateTimeFormat(undefined, {
            weekday: "short",
            month: "short",
            day: "numeric",
            year: "numeric",
        }).format(now);

        const timePart = new Intl.DateTimeFormat(undefined, {
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
        }).format(now);

        if (liveClockEl) {
            liveClockEl.textContent = `${datePart} • ${timePart}`;
        }

        if (welcomeDateEl) {
            welcomeDateEl.textContent = `${datePart} · ${timePart}`;
        }
    };

    updateClock();
    window.setInterval(updateClock, 1000);
}

function getChartThemeTokens() {
    const styles = getComputedStyle(document.documentElement);
    return {
        textMuted: styles.getPropertyValue("--text-muted").trim() || "#64748b",
        borderColor: styles.getPropertyValue("--border-color").trim() || "#e2e8f0",
        primary: styles.getPropertyValue("--primary").trim() || "#4f46e5",
    };
}

function initWeeklyStudyChart() {
    const canvas = document.getElementById("weeklyStudyChart");
    const dataNode = document.getElementById("weeklyStudyChartData");
    const badgeEl = document.getElementById("chartStatusBadge");

    if (!canvas || !dataNode) {
        return;
    }

    if (typeof Chart === "undefined") {
        if (badgeEl) {
            badgeEl.textContent = "Chart.js Offline";
            badgeEl.className = "status-pill status-pill-warning";
        }
        return;
    }

    let chartPayload = {
        labels: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        hours: [0, 0, 0, 0, 0, 0, 0],
    };

    try {
        chartPayload = JSON.parse(dataNode.textContent || "{}");
    } catch (_err) {
        /* Fallback to zeroed week */
    }

    const tokens = getChartThemeTokens();

    weeklyChartInstance = new Chart(canvas, {
        type: "bar",
        data: {
            labels: chartPayload.labels,
            datasets: [
                {
                    label: "Study Hours",
                    data: chartPayload.hours,
                    backgroundColor: "rgba(79, 70, 229, 0.78)",
                    borderColor: tokens.primary,
                    borderWidth: 1.5,
                    borderRadius: 8,
                    maxBarThickness: 42,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    display: false,
                },
                tooltip: {
                    callbacks: {
                        label: (ctx) => `${ctx.parsed.y} hrs`,
                    },
                },
            },
            scales: {
                x: {
                    grid: {
                        display: false,
                    },
                    ticks: {
                        color: tokens.textMuted,
                    },
                },
                y: {
                    beginAtZero: true,
                    suggestedMax: 4,
                    grid: {
                        color: tokens.borderColor,
                    },
                    ticks: {
                        color: tokens.textMuted,
                        callback: (value) => `${value}h`,
                    },
                },
            },
        },
    });
}

function updateChartTheme() {
    if (!weeklyChartInstance) {
        return;
    }
    const tokens = getChartThemeTokens();
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";

    weeklyChartInstance.data.datasets[0].borderColor = tokens.primary;
    weeklyChartInstance.data.datasets[0].backgroundColor = isDark
        ? "rgba(129, 140, 248, 0.72)"
        : "rgba(79, 70, 229, 0.78)";
    weeklyChartInstance.options.scales.x.ticks.color = tokens.textMuted;
    weeklyChartInstance.options.scales.y.ticks.color = tokens.textMuted;
    weeklyChartInstance.options.scales.y.grid.color = tokens.borderColor;
    weeklyChartInstance.update();
}
