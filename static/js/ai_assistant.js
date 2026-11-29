/* Smart Student Buddy — AI Study Assistant Client Controller */

document.addEventListener("DOMContentLoaded", () => {
    const histNode = document.getElementById("initialAiHistory");
    let initialHistory = [];
    if (histNode) {
        try {
            initialHistory = JSON.parse(histNode.textContent || "[]");
        } catch (_err) {
            initialHistory = [];
        }
    }

    const els = {
        form: document.getElementById("aiChatForm"),
        promptInput: document.getElementById("aiPromptInput"),
        availHours: document.getElementById("aiAvailableHours"),
        targetTask: document.getElementById("aiTargetTaskSelect"),
        sendBtn: document.getElementById("aiSendBtn"),
        feedback: document.getElementById("aiFormFeedback"),
        loading: document.getElementById("aiLoadingIndicator"),
        container: document.getElementById("aiConversationContainer"),
        clearBtn: document.getElementById("clearAiHistoryBtn"),
        featureBtns: document.querySelectorAll("[data-ai-feature]"),
    };

    let historyList = initialHistory;

    function escapeHtml(text) {
        const div = document.createElement("div");
        div.textContent = text == null ? "" : String(text);
        return div.innerHTML;
    }

    function formatSimpleMarkdown(raw) {
        const safe = escapeHtml(raw || "");
        const lines = safe.split("\n");
        const htmlLines = [];
        let inList = false;

        const inlineBold = (str) => str.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");

        for (const line of lines) {
            const trimmed = line.trim();
            if (trimmed.startsWith("### ")) {
                if (inList) {
                    htmlLines.push("</ul>");
                    inList = false;
                }
                htmlLines.push(`<h4 class="ai-resp-h4">${inlineBold(trimmed.slice(4))}</h4>`);
            } else if (trimmed.startsWith("## ")) {
                if (inList) {
                    htmlLines.push("</ul>");
                    inList = false;
                }
                htmlLines.push(`<h4 class="ai-resp-h4">${inlineBold(trimmed.slice(3))}</h4>`);
            } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
                if (!inList) {
                    htmlLines.push('<ul class="ai-resp-ul">');
                    inList = true;
                }
                htmlLines.push(`<li>${inlineBold(trimmed.slice(2))}</li>`);
            } else if (trimmed === "") {
                if (inList) {
                    htmlLines.push("</ul>");
                    inList = false;
                }
            } else {
                if (inList) {
                    htmlLines.push("</ul>");
                    inList = false;
                }
                htmlLines.push(`<p class="ai-resp-p">${inlineBold(trimmed)}</p>`);
            }
        }
        if (inList) {
            htmlLines.push("</ul>");
        }
        return htmlLines.join("");
    }

    function showFeedback(message, isError = true) {
        if (!els.feedback) return;
        els.feedback.textContent = message;
        els.feedback.className = isError ? "form-alert" : "form-alert form-alert-success";
        els.feedback.hidden = false;
        window.setTimeout(() => {
            els.feedback.hidden = true;
        }, 5000);
    }

    function renderHistory() {
        if (!els.container) return;
        if (!historyList.length) {
            els.container.innerHTML =
                '<p class="empty-inline-note">Ask "What should I study now?" or click any Quick Study Tool to generate a plan from your SQLite records.</p>';
            return;
        }

        els.container.innerHTML = historyList
            .map((item) => {
                const isGemini = item.source === "gemini";
                const badgeCls = isGemini ? "status-pill-success" : "status-pill-warning";
                const badgeLabel = isGemini ? "Gemini AI" : "Offline SQLite Fallback";
                const warningHtml = item.warning
                    ? `<div class="ai-warning-note">${escapeHtml(item.warning)}</div>`
                    : "";

                return `
                    <article class="ai-message-card">
                        <div class="ai-message-head">
                            <span class="subject-chip">${escapeHtml(item.user_prompt)}</span>
                            <span class="status-pill ${badgeCls}">${badgeLabel}</span>
                        </div>
                        ${warningHtml}
                        <div class="ai-message-body">${formatSimpleMarkdown(item.ai_response)}</div>
                    </article>
                `;
            })
            .join("");
    }

    async function submitAiRequest(featureType, promptText) {
        if (els.feedback) els.feedback.hidden = true;
        if (els.loading) els.loading.hidden = false;
        if (els.sendBtn) els.sendBtn.disabled = true;
        els.featureBtns.forEach((b) => (b.disabled = true));

        try {
            const resp = await fetch("/api/ai/ask", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    feature_type: featureType,
                    prompt: promptText,
                    available_hours: Number(els.availHours ? els.availHours.value : 3),
                    target_task_id: els.targetTask ? els.targetTask.value : null,
                }),
            });
            const data = await resp.json();
            if (!resp.ok) {
                throw new Error(data.error || "AI request failed.");
            }
            historyList = data.history || [data.message, ...historyList];
            renderHistory();
            if (featureType === "chat" && els.promptInput) {
                els.promptInput.value = "";
            }
        } catch (err) {
            showFeedback(err.message || "Could not reach AI endpoint.", true);
        } finally {
            if (els.loading) els.loading.hidden = true;
            if (els.sendBtn) els.sendBtn.disabled = false;
            els.featureBtns.forEach((b) => (b.disabled = false));
        }
    }

    if (els.form) {
        els.form.addEventListener("submit", (event) => {
            event.preventDefault();
            const q = els.promptInput ? els.promptInput.value.trim() : "";
            if (!q) {
                showFeedback("Please enter a question, e.g. 'What should I study now?'");
                return;
            }
            submitAiRequest("chat", q);
        });
    }

    els.featureBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            const feat = btn.dataset.aiFeature;
            const customPrompt = btn.dataset.aiPrompt || btn.textContent.trim();
            submitAiRequest(feat, customPrompt);
        });
    });

    if (els.clearBtn) {
        els.clearBtn.addEventListener("click", async () => {
            try {
                const resp = await fetch("/api/ai/history", { method: "DELETE" });
                if (resp.ok) {
                    historyList = [];
                    renderHistory();
                }
            } catch (_err) {
                showFeedback("Could not clear AI history.", true);
            }
        });
    }

    renderHistory();
});
