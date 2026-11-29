/* Smart Student Buddy — Attendance, Exams, Assignments, Notes & Revisions */

document.addEventListener("DOMContentLoaded", () => {
    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function readJsonNode(id, fallback) {
        const node = document.getElementById(id);
        if (!node) return fallback;
        try {
            return JSON.parse(node.textContent || "");
        } catch (_err) {
            return fallback;
        }
    }

    function showBanner(el, message, isError = false) {
        if (!el) return;
        el.textContent = message;
        el.className = isError ? "form-alert" : "form-alert form-alert-success";
        el.hidden = false;
        window.setTimeout(() => {
            el.hidden = true;
        }, 4500);
    }

    async function apiRequest(url, method = "GET", body = null) {
        const opts = { method, headers: {} };
        if (body !== null) {
            opts.headers["Content-Type"] = "application/json";
            opts.body = JSON.stringify(body);
        }
        const resp = await fetch(url, opts);
        const data = await resp.json();
        if (!resp.ok) {
            throw new Error(data.error || "Request failed.");
        }
        return data;
    }

    // ======================================================================
    // 1. Attendance Manager
    // ======================================================================
    const attContainer = document.getElementById("attendanceSubjectsContainer");
    if (attContainer) {
        let subjects = readJsonNode("initialAttendanceData", []);
        const attForm = document.getElementById("addAttendanceSubjectForm");
        const attFeedback = document.getElementById("attendanceFeedback");
        const attDefaultDate = document.getElementById("attDefaultDate");

        function renderAttendance() {
            if (!subjects.length) {
                attContainer.innerHTML =
                    '<article class="card"><p class="empty-inline-note">No subjects added yet. Add a subject above to start recording attendance.</p></article>';
                return;
            }
            attContainer.innerHTML = subjects
                .map((s) => {
                    const warnHtml = s.warning
                        ? `<div class="ai-warning-note">${escapeHtml(s.warning_message)}</div>`
                        : "";
                    const badgeCls = s.warning ? "status-pill-danger" : "status-pill-success";
                    const recentHtml = (s.recent_records || [])
                        .slice(0, 4)
                        .map(
                            (r) =>
                                `<span class="pill">${escapeHtml(r.attendance_date)}: ${escapeHtml(r.status)}</span>`
                        )
                        .join(" ");

                    return `
                        <article class="card academic-card">
                            <div class="card-header">
                                <div>
                                    <h3 class="card-heading">${escapeHtml(s.subject_name)}</h3>
                                    <p class="card-subheading">Target: ${escapeHtml(s.min_percentage)}% &middot; ${s.present_classes}/${s.total_classes} attended</p>
                                </div>
                                <span class="status-pill ${badgeCls}">${escapeHtml(s.percentage)}%</span>
                            </div>
                            <div class="progress-track" style="margin-bottom: 0.75rem;">
                                <div class="progress-fill" style="width: ${Math.min(100, s.percentage)}%;"></div>
                            </div>
                            ${warnHtml}
                            <div class="academic-actions-row">
                                <button type="button" class="btn btn-surface btn-sm" data-att-record="Present" data-subj-id="${s.id}">+ Present</button>
                                <button type="button" class="btn btn-secondary btn-sm" data-att-record="Absent" data-subj-id="${s.id}">+ Absent</button>
                                <button type="button" class="btn-icon btn-icon-danger" data-att-delete="${s.id}">Delete</button>
                            </div>
                            <div class="recent-pills-row">${recentHtml}</div>
                        </article>
                    `;
                })
                .join("");
        }

        if (attForm) {
            attForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                try {
                    const data = await apiRequest("/api/attendance/subjects", "POST", {
                        subject_name: document.getElementById("attSubjectName").value.trim(),
                        min_percentage: Number(document.getElementById("attMinPct").value),
                    });
                    subjects = data.subjects;
                    document.getElementById("attSubjectName").value = "";
                    renderAttendance();
                    showBanner(attFeedback, "Subject added.");
                } catch (err) {
                    showBanner(attFeedback, err.message, true);
                }
            });
        }

        attContainer.addEventListener("click", async (e) => {
            const recBtn = e.target.closest("[data-att-record]");
            if (recBtn) {
                try {
                    const data = await apiRequest(
                        `/api/attendance/subjects/${recBtn.dataset.subjId}/record`,
                        "POST",
                        {
                            status: recBtn.dataset.attRecord,
                            attendance_date: attDefaultDate ? attDefaultDate.value : "",
                        }
                    );
                    subjects = data.subjects;
                    renderAttendance();
                } catch (err) {
                    showBanner(attFeedback, err.message, true);
                }
                return;
            }
            const delBtn = e.target.closest("[data-att-delete]");
            if (delBtn) {
                try {
                    const data = await apiRequest(
                        `/api/attendance/subjects/${delBtn.dataset.attDelete}`,
                        "DELETE"
                    );
                    subjects = data.subjects;
                    renderAttendance();
                } catch (err) {
                    showBanner(attFeedback, err.message, true);
                }
            }
        });

        renderAttendance();
    }

    // ======================================================================
    // 2. Exam Preparation
    // ======================================================================
    const examsContainer = document.getElementById("examsListContainer");
    if (examsContainer) {
        let exams = readJsonNode("initialExamsData", []);
        const examForm = document.getElementById("addExamForm");
        const examsFeedback = document.getElementById("examsFeedback");

        function renderExams() {
            if (!exams.length) {
                examsContainer.innerHTML =
                    '<article class="card"><p class="empty-inline-note">No examinations added yet. Add an exam date above to track syllabus progress and countdowns.</p></article>';
                return;
            }

            examsContainer.innerHTML = exams
                .map((ex) => {
                    const topicsHtml = (ex.topics || []).length
                        ? ex.topics
                              .map((t) => {
                                  const chk = t.is_completed ? "checked" : "";
                                  const cls = t.is_completed ? "is-completed" : "";
                                  return `
                                      <li class="syllabus-row ${cls}">
                                          <button type="button" class="task-check-btn ${chk}" data-topic-toggle="${t.id}" aria-label="Toggle syllabus topic">
                                              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                                          </button>
                                          <span class="task-title">${escapeHtml(t.topic_name)}</span>
                                      </li>
                                  `;
                              })
                              .join("")
                        : '<li class="empty-inline-note">No syllabus topics yet. Add topics below.</li>';

                    return `
                        <article class="card academic-card">
                            <div class="card-header">
                                <div>
                                    <div class="history-title-row">
                                        <h3 class="card-heading">${escapeHtml(ex.title)}</h3>
                                        <span class="subject-chip">${escapeHtml(ex.subject)}</span>
                                    </div>
                                    <p class="card-subheading">Exam: ${escapeHtml(ex.exam_date)} at ${escapeHtml(ex.exam_time)} &middot; Syllabus: ${ex.completed_topics}/${ex.total_topics} (${ex.progress_pct}%)</p>
                                </div>
                                <div class="academic-actions-row">
                                    <span class="status-pill status-pill-warning">${escapeHtml(ex.countdown_label)}</span>
                                    <button type="button" class="btn-icon btn-icon-danger" data-exam-delete="${ex.id}">Delete</button>
                                </div>
                            </div>

                            <div class="progress-track" style="margin-bottom: 0.9rem;">
                                <div class="progress-fill" style="width: ${ex.progress_pct}%;"></div>
                            </div>

                            <ul class="syllabus-list">${topicsHtml}</ul>

                            <form class="add-topic-inline" data-topic-form="${ex.id}">
                                <input type="text" placeholder="Add syllabus topic (e.g. Trees & Graphs)..." required>
                                <button type="submit" class="btn btn-secondary btn-sm">+ Add Topic</button>
                                <button type="button" class="btn btn-surface btn-sm" data-gen-rev-tt="${ex.id}">Create Revision Timetable</button>
                            </form>
                        </article>
                    `;
                })
                .join("");
        }

        if (examForm) {
            examForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                try {
                    const data = await apiRequest("/api/exams", "POST", {
                        title: document.getElementById("examTitleInput").value.trim(),
                        subject: document.getElementById("examSubjectInput").value.trim(),
                        exam_date: document.getElementById("examDateInput").value,
                        exam_time: document.getElementById("examTimeInput").value,
                    });
                    exams = data.exams;
                    document.getElementById("examTitleInput").value = "";
                    document.getElementById("examSubjectInput").value = "";
                    renderExams();
                    showBanner(examsFeedback, "Examination added.");
                } catch (err) {
                    showBanner(examsFeedback, err.message, true);
                }
            });
        }

        examsContainer.addEventListener("submit", async (e) => {
            const form = e.target.closest("[data-topic-form]");
            if (!form) return;
            e.preventDefault();
            const input = form.querySelector("input");
            try {
                const data = await apiRequest(
                    `/api/exams/${form.dataset.topicForm}/topics`,
                    "POST",
                    { topic_name: input.value.trim() }
                );
                exams = data.exams;
                renderExams();
            } catch (err) {
                showBanner(examsFeedback, err.message, true);
            }
        });

        examsContainer.addEventListener("click", async (e) => {
            const toggleBtn = e.target.closest("[data-topic-toggle]");
            if (toggleBtn) {
                try {
                    const data = await apiRequest(
                        `/api/exams/topics/${toggleBtn.dataset.topicToggle}/toggle`,
                        "PATCH"
                    );
                    exams = data.exams;
                    renderExams();
                } catch (err) {
                    showBanner(examsFeedback, err.message, true);
                }
                return;
            }

            const genBtn = e.target.closest("[data-gen-rev-tt]");
            if (genBtn) {
                try {
                    const data = await apiRequest(
                        `/api/exams/${genBtn.dataset.genRevTt}/revision-timetable`,
                        "POST",
                        { start_hour: "17:00", duration_minutes: 60 }
                    );
                    showBanner(
                        examsFeedback,
                        `Scheduled ${data.scheduled_count} non-overlapping revision session(s) in Smart Timetable & My Tasks.`
                    );
                } catch (err) {
                    showBanner(examsFeedback, err.message, true);
                }
                return;
            }

            const delBtn = e.target.closest("[data-exam-delete]");
            if (delBtn) {
                try {
                    const data = await apiRequest(
                        `/api/exams/${delBtn.dataset.examDelete}`,
                        "DELETE"
                    );
                    exams = data.exams;
                    renderExams();
                } catch (err) {
                    showBanner(examsFeedback, err.message, true);
                }
            }
        });

        renderExams();
    }

    // ======================================================================
    // 3. Assignment Manager
    // ======================================================================
    const asgContainer = document.getElementById("assignmentsListContainer");
    if (asgContainer) {
        let assignments = readJsonNode("initialAssignmentsData", []);
        let currentFilter = "all";
        const asgForm = document.getElementById("addAssignmentForm");
        const asgFeedback = document.getElementById("assignmentsFeedback");
        const asgBadge = document.getElementById("assignmentsCountBadge");

        function renderAssignments() {
            const filtered = assignments.filter((a) => {
                if (currentFilter === "pending") return !a.is_completed;
                if (currentFilter === "completed") return a.is_completed;
                return true;
            });
            if (asgBadge) asgBadge.textContent = `${filtered.length} items`;

            if (!filtered.length) {
                asgContainer.innerHTML =
                    '<p class="empty-inline-note">No assignments in this view.</p>';
                return;
            }

            asgContainer.innerHTML = filtered
                .map((a) => {
                    const doneCls = a.is_completed ? "is-completed" : "";
                    const chkCls = a.is_completed ? "checked" : "";
                    return `
                        <article class="history-row ${doneCls}">
                            <div class="item-row-left">
                                <button type="button" class="task-check-btn ${chkCls}" data-asg-toggle="${a.id}" aria-label="Toggle assignment">
                                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                                </button>
                                <div class="history-main">
                                    <div class="history-title-row">
                                        <strong class="task-title">${escapeHtml(a.title)}</strong>
                                        <span class="subject-chip">${escapeHtml(a.subject)}</span>
                                        <span class="status-pill ${a.is_completed ? "status-pill-success" : "status-pill-warning"}">${a.is_completed ? "Completed" : "Pending"}</span>
                                    </div>
                                    ${a.description ? `<p class="task-desc">${escapeHtml(a.description)}</p>` : ""}
                                    <div class="history-meta-row">
                                        <span>Deadline: <strong>${escapeHtml(a.due_date)} ${escapeHtml(a.due_time)}</strong></span>
                                    </div>
                                </div>
                            </div>
                            <button type="button" class="btn-icon btn-icon-danger" data-asg-delete="${a.id}">Delete</button>
                        </article>
                    `;
                })
                .join("");
        }

        document.querySelectorAll("[data-asg-filter]").forEach((tab) => {
            tab.addEventListener("click", () => {
                document.querySelectorAll("[data-asg-filter]").forEach((t) => t.classList.remove("active"));
                tab.classList.add("active");
                currentFilter = tab.dataset.asgFilter;
                renderAssignments();
            });
        });

        if (asgForm) {
            asgForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                try {
                    const data = await apiRequest("/api/assignments", "POST", {
                        title: document.getElementById("asgTitleInput").value.trim(),
                        subject: document.getElementById("asgSubjectInput").value.trim(),
                        due_date: document.getElementById("asgDateInput").value,
                        due_time: document.getElementById("asgTimeInput").value,
                        description: document.getElementById("asgDescInput").value.trim(),
                    });
                    assignments = data.assignments;
                    document.getElementById("asgTitleInput").value = "";
                    document.getElementById("asgDescInput").value = "";
                    renderAssignments();
                    showBanner(asgFeedback, "Assignment saved and connected to deadline notifications.");
                } catch (err) {
                    showBanner(asgFeedback, err.message, true);
                }
            });
        }

        asgContainer.addEventListener("click", async (e) => {
            const tog = e.target.closest("[data-asg-toggle]");
            if (tog) {
                try {
                    const data = await apiRequest(`/api/assignments/${tog.dataset.asgToggle}/toggle`, "PATCH");
                    assignments = data.assignments;
                    renderAssignments();
                } catch (err) {
                    showBanner(asgFeedback, err.message, true);
                }
                return;
            }
            const del = e.target.closest("[data-asg-delete]");
            if (del) {
                try {
                    const data = await apiRequest(`/api/assignments/${del.dataset.asgDelete}`, "DELETE");
                    assignments = data.assignments;
                    renderAssignments();
                } catch (err) {
                    showBanner(asgFeedback, err.message, true);
                }
            }
        });

        renderAssignments();
    }

    // ======================================================================
    // 4. Notes Manager
    // ======================================================================
    const notesContainer = document.getElementById("notesListContainer");
    if (notesContainer) {
        let notesData = readJsonNode("initialNotesData", { notes: [], subjects: [] });
        const noteForm = document.getElementById("noteForm");
        const notesFeedback = document.getElementById("notesFeedback");
        const noteIdField = document.getElementById("noteIdField");
        const noteTitle = document.getElementById("noteTitleInput");
        const noteSubject = document.getElementById("noteSubjectInput");
        const noteContent = document.getElementById("noteContentInput");
        const noteHeading = document.getElementById("noteFormHeading");
        const noteSubmit = document.getElementById("noteSubmitBtn");
        const noteCancel = document.getElementById("noteCancelEditBtn");
        const searchInput = document.getElementById("notesSearchInput");
        const subjFilter = document.getElementById("notesSubjectFilter");
        const countBadge = document.getElementById("notesCountBadge");

        function syncSubjectFilterOptions() {
            if (!subjFilter) return;
            const prev = subjFilter.value || "all";
            subjFilter.innerHTML =
                '<option value="all">All Subjects</option>' +
                (notesData.subjects || [])
                    .map((s) => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`)
                    .join("");
            if ([...subjFilter.options].some((o) => o.value === prev)) {
                subjFilter.value = prev;
            }
        }

        function renderNotes() {
            const notes = notesData.notes || [];
            if (countBadge) countBadge.textContent = `${notes.length} notes`;
            if (!notes.length) {
                notesContainer.innerHTML = '<p class="empty-inline-note">No matching notes found.</p>';
                return;
            }
            notesContainer.innerHTML = notes
                .map(
                    (n) => `
                    <article class="history-row note-card-row">
                        <div class="history-main">
                            <div class="history-title-row">
                                <strong>${escapeHtml(n.title)}</strong>
                                <span class="subject-chip">${escapeHtml(n.subject)}</span>
                            </div>
                            ${n.content ? `<p class="task-desc note-preview">${escapeHtml(n.content)}</p>` : ""}
                        </div>
                        <div class="task-item-actions">
                            <button type="button" class="btn-icon" data-note-edit="${n.id}">Edit</button>
                            <button type="button" class="btn-icon btn-icon-danger" data-note-delete="${n.id}">Delete</button>
                        </div>
                    </article>
                `
                )
                .join("");
        }

        function resetNoteForm() {
            noteForm.reset();
            noteIdField.value = "";
            noteHeading.textContent = "Create Note";
            noteSubmit.textContent = "Save Note";
            noteCancel.hidden = true;
        }

        async function fetchNotes() {
            const params = new URLSearchParams({
                q: searchInput ? searchInput.value.trim() : "",
                subject: subjFilter ? subjFilter.value : "all",
            });
            try {
                notesData = await apiRequest(`/api/notes?${params.toString()}`);
                syncSubjectFilterOptions();
                renderNotes();
            } catch (err) {
                showBanner(notesFeedback, err.message, true);
            }
        }

        if (noteForm) {
            noteForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                const editId = noteIdField.value.trim();
                const payload = {
                    title: noteTitle.value.trim(),
                    subject: noteSubject.value.trim(),
                    content: noteContent.value.trim(),
                };
                try {
                    if (editId) {
                        await apiRequest(`/api/notes/${editId}`, "PUT", payload);
                        showBanner(notesFeedback, "Note updated.");
                    } else {
                        await apiRequest("/api/notes", "POST", payload);
                        showBanner(notesFeedback, "Note saved.");
                    }
                    resetNoteForm();
                    await fetchNotes();
                } catch (err) {
                    showBanner(notesFeedback, err.message, true);
                }
            });
        }

        if (noteCancel) noteCancel.addEventListener("click", resetNoteForm);
        if (searchInput) {
            let t = null;
            searchInput.addEventListener("input", () => {
                window.clearTimeout(t);
                t = window.setTimeout(fetchNotes, 200);
            });
        }
        if (subjFilter) subjFilter.addEventListener("change", fetchNotes);

        notesContainer.addEventListener("click", async (e) => {
            const editBtn = e.target.closest("[data-note-edit]");
            if (editBtn) {
                const target = (notesData.notes || []).find(
                    (n) => n.id === Number(editBtn.dataset.noteEdit)
                );
                if (target) {
                    noteIdField.value = String(target.id);
                    noteTitle.value = target.title;
                    noteSubject.value = target.subject;
                    noteContent.value = target.content;
                    noteHeading.textContent = "Edit Note";
                    noteSubmit.textContent = "Update Note";
                    noteCancel.hidden = false;
                    noteTitle.focus();
                }
                return;
            }
            const delBtn = e.target.closest("[data-note-delete]");
            if (delBtn) {
                try {
                    await apiRequest(`/api/notes/${delBtn.dataset.noteDelete}`, "DELETE");
                    await fetchNotes();
                    showBanner(notesFeedback, "Note deleted.");
                } catch (err) {
                    showBanner(notesFeedback, err.message, true);
                }
            }
        });

        renderNotes();
    }

    // ======================================================================
    // 5. Revision Manager (1-day, 3-day, 7-day Spaced Repetition)
    // ======================================================================
    const revContainer = document.getElementById("revisionsListContainer");
    if (revContainer) {
        let revisions = readJsonNode("initialRevisionsData", []);
        let revFilter = "all";
        const revForm = document.getElementById("addRevisionForm");
        const revFeedback = document.getElementById("revisionsFeedback");
        const revBadge = document.getElementById("revisionsCountBadge");

        function renderRevisions() {
            const filtered = revisions.filter((r) => {
                if (revFilter === "pending") return !r.is_completed;
                if (revFilter === "completed") return r.is_completed;
                return true;
            });
            if (revBadge) revBadge.textContent = `${filtered.length} items`;

            if (!filtered.length) {
                revContainer.innerHTML =
                    '<p class="empty-inline-note">No scheduled revisions in this view.</p>';
                return;
            }

            revContainer.innerHTML = filtered
                .map((r) => {
                    const doneCls = r.is_completed ? "is-completed" : "";
                    const chkCls = r.is_completed ? "checked" : "";
                    const duePill = r.is_due
                        ? '<span class="status-pill status-pill-warning">Due Now</span>'
                        : "";
                    return `
                        <article class="history-row ${doneCls}">
                            <div class="item-row-left">
                                <button type="button" class="task-check-btn ${chkCls}" data-rev-toggle="${r.id}" aria-label="Toggle revision">
                                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>
                                </button>
                                <div class="history-main">
                                    <div class="history-title-row">
                                        <strong class="task-title">${escapeHtml(r.topic)}</strong>
                                        <span class="subject-chip">${escapeHtml(r.subject)}</span>
                                        <span class="status-pill status-pill-info">+${r.interval_days} Day Review</span>
                                        ${duePill}
                                    </div>
                                    <div class="history-meta-row">
                                        <span>Scheduled: <strong>${escapeHtml(r.scheduled_date)}</strong></span>
                                        <span>Studied: <strong>${escapeHtml(r.studied_date)}</strong></span>
                                    </div>
                                </div>
                            </div>
                            <button type="button" class="btn-icon btn-icon-danger" data-rev-delete-topic="${r.topic_id}" title="Delete topic & all 1d/3d/7d intervals">Delete Topic</button>
                        </article>
                    `;
                })
                .join("");
        }

        document.querySelectorAll("[data-rev-filter]").forEach((tab) => {
            tab.addEventListener("click", () => {
                document.querySelectorAll("[data-rev-filter]").forEach((t) => t.classList.remove("active"));
                tab.classList.add("active");
                revFilter = tab.dataset.revFilter;
                renderRevisions();
            });
        });

        if (revForm) {
            revForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                try {
                    const data = await apiRequest("/api/revisions", "POST", {
                        topic: document.getElementById("revTopicInput").value.trim(),
                        subject: document.getElementById("revSubjectInput").value.trim(),
                        studied_date: document.getElementById("revStudiedDate").value,
                    });
                    revisions = data.revisions;
                    document.getElementById("revTopicInput").value = "";
                    renderRevisions();
                    showBanner(revFeedback, "Scheduled +1 day, +3 day, and +7 day spaced revisions.");
                } catch (err) {
                    showBanner(revFeedback, err.message, true);
                }
            });
        }

        revContainer.addEventListener("click", async (e) => {
            const tog = e.target.closest("[data-rev-toggle]");
            if (tog) {
                try {
                    const data = await apiRequest(`/api/revisions/${tog.dataset.revToggle}/toggle`, "PATCH");
                    revisions = data.revisions;
                    renderRevisions();
                } catch (err) {
                    showBanner(revFeedback, err.message, true);
                }
                return;
            }
            const del = e.target.closest("[data-rev-delete-topic]");
            if (del) {
                try {
                    const data = await apiRequest(
                        `/api/revisions/topics/${del.dataset.revDeleteTopic}`,
                        "DELETE"
                    );
                    revisions = data.revisions;
                    renderRevisions();
                } catch (err) {
                    showBanner(revFeedback, err.message, true);
                }
            }
        });

        renderRevisions();
    }
});
