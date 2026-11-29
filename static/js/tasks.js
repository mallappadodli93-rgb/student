/* Smart Student Buddy — Task Management & Quick-Add Controller */

document.addEventListener("DOMContentLoaded", () => {
    const state = {
        tasks: loadInitialTasks(),
    };

    const modalEls = {
        backdrop: document.getElementById("taskModalBackdrop"),
        titleEl: document.getElementById("taskModalTitle"),
        form: document.getElementById("taskForm"),
        errorBox: document.getElementById("taskFormError"),
        closeBtn: document.getElementById("taskModalClose"),
        cancelBtn: document.getElementById("taskModalCancel"),
        submitBtn: document.getElementById("taskSubmitBtn"),
        idField: document.getElementById("taskIdField"),
        titleField: document.getElementById("taskTitleField"),
        subjectField: document.getElementById("taskSubjectField"),
        priorityField: document.getElementById("taskPriorityField"),
        dateField: document.getElementById("taskDateField"),
        deadlineField: document.getElementById("taskDeadlineField"),
        startTimeField: document.getElementById("taskStartTimeField"),
        endTimeField: document.getElementById("taskEndTimeField"),
        descriptionField: document.getElementById("taskDescriptionField"),
    };

    const pageEls = {
        quickAddBtn: document.getElementById("quickAddTaskBtn"),
        openAddBtn: document.getElementById("openAddTaskBtn"),
        tasksListContainer: document.getElementById("tasksListContainer"),
        searchInput: document.getElementById("taskSearchInput"),
        statusFilter: document.getElementById("taskStatusFilter"),
        priorityFilter: document.getElementById("taskPriorityFilter"),
        dateFilter: document.getElementById("taskDateFilter"),
        clearFiltersBtn: document.getElementById("clearFiltersBtn"),
        visibleCountEl: document.getElementById("tasksVisibleCount"),
        feedbackEl: document.getElementById("tasksFeedback"),
        totalCountEl: document.getElementById("summaryTotalCount"),
        completedCountEl: document.getElementById("summaryCompletedCount"),
        pendingCountEl: document.getElementById("summaryPendingCount"),
    };

    const isTasksPage = Boolean(pageEls.tasksListContainer);

    function loadInitialTasks() {
        const node = document.getElementById("initialTasksData");
        if (!node) {
            return [];
        }
        try {
            return JSON.parse(node.textContent || "[]");
        } catch (_err) {
            return [];
        }
    }

    function showFormError(message) {
        if (!modalEls.errorBox) {
            return;
        }
        modalEls.errorBox.textContent = message;
        modalEls.errorBox.hidden = false;
    }

    function clearFormError() {
        if (!modalEls.errorBox) {
            return;
        }
        modalEls.errorBox.textContent = "";
        modalEls.errorBox.hidden = true;
    }

    function showPageFeedback(message, isError = false) {
        if (!pageEls.feedbackEl) {
            return;
        }
        pageEls.feedbackEl.textContent = message;
        pageEls.feedbackEl.className = isError ? "form-alert" : "form-alert form-alert-success";
        pageEls.feedbackEl.hidden = false;
        window.setTimeout(() => {
            if (pageEls.feedbackEl) {
                pageEls.feedbackEl.hidden = true;
            }
        }, 4000);
    }

    function openModalForCreate(defaultDate = "") {
        if (!modalEls.backdrop || !modalEls.form) {
            return;
        }
        modalEls.form.reset();
        clearFormError();
        modalEls.idField.value = "";
        modalEls.titleEl.textContent = "Add New Task";
        modalEls.submitBtn.textContent = "Save Task";
        if (defaultDate) {
            modalEls.dateField.value = defaultDate;
        } else if (!modalEls.dateField.value) {
            modalEls.dateField.value = new Date().toISOString().slice(0, 10);
        }
        modalEls.priorityField.value = "Medium";
        modalEls.backdrop.hidden = false;
        modalEls.backdrop.setAttribute("aria-hidden", "false");
        modalEls.titleField.focus();
    }

    function openModalForEdit(task) {
        if (!modalEls.backdrop || !modalEls.form || !task) {
            return;
        }
        clearFormError();
        modalEls.idField.value = String(task.id);
        modalEls.titleEl.textContent = "Edit Task";
        modalEls.submitBtn.textContent = "Update Task";
        modalEls.titleField.value = task.title || "";
        modalEls.subjectField.value = task.subject || "";
        modalEls.priorityField.value = task.priority || "Medium";
        modalEls.dateField.value = task.task_date || "";
        modalEls.deadlineField.value = task.deadline || "";
        modalEls.startTimeField.value = task.start_time || "";
        modalEls.endTimeField.value = task.end_time || "";
        modalEls.descriptionField.value = task.description || "";
        modalEls.backdrop.hidden = false;
        modalEls.backdrop.setAttribute("aria-hidden", "false");
        modalEls.titleField.focus();
    }

    function closeModal() {
        if (!modalEls.backdrop) {
            return;
        }
        modalEls.backdrop.hidden = true;
        modalEls.backdrop.setAttribute("aria-hidden", "true");
        clearFormError();
    }

    function updateSummaryCounts(summary) {
        if (!summary) {
            return;
        }
        if (pageEls.totalCountEl) {
            pageEls.totalCountEl.textContent = String(summary.total);
        }
        if (pageEls.completedCountEl) {
            pageEls.completedCountEl.textContent = String(summary.completed);
        }
        if (pageEls.pendingCountEl) {
            pageEls.pendingCountEl.textContent = String(summary.pending);
        }
    }

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function renderTasksList(tasks) {
        if (!pageEls.tasksListContainer) {
            return;
        }
        if (pageEls.visibleCountEl) {
            pageEls.visibleCountEl.textContent = `${tasks.length} shown`;
        }

        if (!tasks.length) {
            pageEls.tasksListContainer.innerHTML = `
                <div class="empty-state">
                    <div class="empty-state-icon">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                            <path d="M9 11l3 3L22 4"/>
                            <path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>
                        </svg>
                    </div>
                    <p class="empty-state-title">No matching tasks found</p>
                    <p class="empty-state-desc">Try clearing filters or click 'Add New Task' to schedule a study task.</p>
                </div>
            `;
            return;
        }

        pageEls.tasksListContainer.innerHTML = tasks
            .map((task) => {
                const completedClass = task.is_completed ? "is-completed" : "";
                const checkedClass = task.is_completed ? "checked" : "";
                const toggleLabel = task.is_completed ? "Mark as pending" : "Mark as completed";
                const priorityClass = `priority-${String(task.priority || "Medium").toLowerCase()}`;
                const completedBadge = task.is_completed
                    ? '<span class="status-pill status-pill-success">Completed</span>'
                    : "";
                const descriptionHtml = task.description
                    ? `<p class="task-desc">${escapeHtml(task.description)}</p>`
                    : "";
                const deadlineHtml = task.deadline
                    ? `<span class="task-meta-item task-deadline">Deadline: <strong>${escapeHtml(task.deadline)}</strong></span>`
                    : "";

                return `
                    <article class="task-item ${completedClass}" data-task-id="${task.id}">
                        <div class="task-item-left">
                            <button
                                type="button"
                                class="task-check-btn ${checkedClass}"
                                data-action="toggle"
                                data-task-id="${task.id}"
                                aria-label="${toggleLabel}"
                                title="${toggleLabel}"
                            >
                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                                    <polyline points="20 6 9 17 4 12"/>
                                </svg>
                            </button>
                            <div class="task-item-body">
                                <div class="task-title-row">
                                    <h4 class="task-title">${escapeHtml(task.title)}</h4>
                                    <span class="subject-chip">${escapeHtml(task.subject)}</span>
                                    <span class="priority-badge ${priorityClass}">${escapeHtml(task.priority)}</span>
                                    ${completedBadge}
                                </div>
                                ${descriptionHtml}
                                <div class="task-meta-row">
                                    <span class="task-meta-item">Date: <strong>${escapeHtml(task.task_date)}</strong></span>
                                    <span class="task-meta-item">Time: <strong>${escapeHtml(task.start_time)} &ndash; ${escapeHtml(task.end_time)}</strong> (${escapeHtml(task.duration_hours)}h)</span>
                                    ${deadlineHtml}
                                </div>
                            </div>
                        </div>
                        <div class="task-item-actions">
                            <button type="button" class="btn-icon" data-action="edit" data-task-id="${task.id}" title="Edit task">Edit</button>
                            <button type="button" class="btn-icon btn-icon-danger" data-action="delete" data-task-id="${task.id}" title="Delete task">Delete</button>
                        </div>
                    </article>
                `;
            })
            .join("");
    }

    async function fetchFilteredTasks() {
        if (!isTasksPage) {
            return;
        }
        const params = new URLSearchParams();
        const q = pageEls.searchInput ? pageEls.searchInput.value.trim() : "";
        const status = pageEls.statusFilter ? pageEls.statusFilter.value : "all";
        const priority = pageEls.priorityFilter ? pageEls.priorityFilter.value : "all";
        const taskDate = pageEls.dateFilter ? pageEls.dateFilter.value : "";

        if (q) params.set("q", q);
        if (status && status !== "all") params.set("status", status);
        if (priority && priority !== "all") params.set("priority", priority);
        if (taskDate) params.set("date", taskDate);

        try {
            const response = await fetch(`/api/tasks?${params.toString()}`);
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.error || "Failed to load tasks.");
            }
            state.tasks = data.tasks || [];
            renderTasksList(state.tasks);
            updateSummaryCounts(data.summary);
        } catch (err) {
            showPageFeedback(err.message || "Could not load tasks.", true);
        }
    }

    async function handleFormSubmit(event) {
        event.preventDefault();
        clearFormError();

        const payload = {
            title: modalEls.titleField.value.trim(),
            subject: modalEls.subjectField.value.trim(),
            priority: modalEls.priorityField.value,
            task_date: modalEls.dateField.value,
            deadline: modalEls.deadlineField.value,
            start_time: modalEls.startTimeField.value,
            end_time: modalEls.endTimeField.value,
            description: modalEls.descriptionField.value.trim(),
        };

        if (!payload.title || !payload.subject || !payload.task_date || !payload.start_time || !payload.end_time) {
            showFormError("Please fill in title, subject, date, start time, and end time.");
            return;
        }

        if (payload.end_time <= payload.start_time) {
            showFormError("End time must be strictly after start time.");
            return;
        }

        const editingId = modalEls.idField.value.trim();
        const url = editingId ? `/api/tasks/${editingId}` : "/api/tasks";
        const method = editingId ? "PUT" : "POST";

        modalEls.submitBtn.disabled = true;
        try {
            const response = await fetch(url, {
                method,
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            const data = await response.json();
            if (!response.ok) {
                showFormError(data.error || "Could not save task.");
                return;
            }

            closeModal();
            if (isTasksPage) {
                await fetchFilteredTasks();
                showPageFeedback(editingId ? "Task updated successfully." : "Task added successfully.");
            } else {
                window.location.reload();
            }
        } catch (_err) {
            showFormError("Network error while saving task.");
        } finally {
            modalEls.submitBtn.disabled = false;
        }
    }

    async function toggleTask(taskId) {
        try {
            const response = await fetch(`/api/tasks/${taskId}/toggle`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
            });
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.error || "Failed to update task.");
            }
            if (isTasksPage) {
                await fetchFilteredTasks();
            } else {
                window.location.reload();
            }
        } catch (err) {
            showPageFeedback(err.message || "Could not update task status.", true);
        }
    }

    async function deleteTask(taskId) {
        try {
            const response = await fetch(`/api/tasks/${taskId}`, { method: "DELETE" });
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.error || "Failed to delete task.");
            }
            await fetchFilteredTasks();
            showPageFeedback("Task deleted.");
        } catch (err) {
            showPageFeedback(err.message || "Could not delete task.", true);
        }
    }

    if (pageEls.quickAddBtn) {
        pageEls.quickAddBtn.addEventListener("click", () => {
            openModalForCreate(pageEls.quickAddBtn.dataset.defaultDate || "");
        });
    }

    if (pageEls.openAddBtn) {
        pageEls.openAddBtn.addEventListener("click", () => openModalForCreate());
    }

    if (modalEls.closeBtn) modalEls.closeBtn.addEventListener("click", closeModal);
    if (modalEls.cancelBtn) modalEls.cancelBtn.addEventListener("click", closeModal);
    if (modalEls.backdrop) {
        modalEls.backdrop.addEventListener("click", (event) => {
            if (event.target === modalEls.backdrop) {
                closeModal();
            }
        });
    }
    if (modalEls.form) {
        modalEls.form.addEventListener("submit", handleFormSubmit);
    }

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && modalEls.backdrop && !modalEls.backdrop.hidden) {
            closeModal();
        }
    });

    if (pageEls.tasksListContainer) {
        pageEls.tasksListContainer.addEventListener("click", (event) => {
            const btn = event.target.closest("[data-action]");
            if (!btn) {
                return;
            }
            const action = btn.dataset.action;
            const taskId = Number(btn.dataset.taskId);
            if (!taskId) {
                return;
            }
            if (action === "toggle") {
                toggleTask(taskId);
            } else if (action === "edit") {
                const targetTask = state.tasks.find((item) => item.id === taskId);
                openModalForEdit(targetTask);
            } else if (action === "delete") {
                deleteTask(taskId);
            }
        });
    }

    document.querySelectorAll("[data-dashboard-toggle-id]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const taskId = Number(btn.dataset.dashboardToggleId);
            if (taskId) {
                toggleTask(taskId);
            }
        });
    });

    let searchTimer = null;
    if (pageEls.searchInput) {
        pageEls.searchInput.addEventListener("input", () => {
            window.clearTimeout(searchTimer);
            searchTimer = window.setTimeout(fetchFilteredTasks, 200);
        });
    }
    [pageEls.statusFilter, pageEls.priorityFilter, pageEls.dateFilter].forEach((el) => {
        if (el) {
            el.addEventListener("change", fetchFilteredTasks);
        }
    });
    if (pageEls.clearFiltersBtn) {
        pageEls.clearFiltersBtn.addEventListener("click", () => {
            if (pageEls.searchInput) pageEls.searchInput.value = "";
            if (pageEls.statusFilter) pageEls.statusFilter.value = "all";
            if (pageEls.priorityFilter) pageEls.priorityFilter.value = "all";
            if (pageEls.dateFilter) pageEls.dateFilter.value = "";
            fetchFilteredTasks();
        });
    }
});
