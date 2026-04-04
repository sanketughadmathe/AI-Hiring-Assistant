/* =============================================================================
   AI Hiring Assistant — Frontend Application Logic
   ============================================================================= */

const API_BASE = "http://localhost:8000";

const JD_STARTER_PROMPT =
    "Create a Job Description for a Senior Python Engineer focusing on FastAPI and PostgreSQL";

const PROMPT_SCHEDULE_INTERVIEW =
    "I need to schedule an interview. I'll provide the candidate name, interviewer, and preferred date/time options.";
const PROMPT_EMAIL_CANDIDATE =
    "I want to send an email to a candidate. I'll give you their name or email and what kind of message (acknowledgement, interview invite, rejection, or offer).";
const PROMPT_UPDATE_STATUS =
    "I want to update a candidate's pipeline status. I'll give you their name or candidate ID and the new status (Applied, Screening, Interview, Offer, Hired, or Rejected).";
const PROMPT_OPEN_JOBS_ONLY =
    "Show me all open jobs only (not closed or draft).";
const PROMPT_SCREENING_SUMMARY =
    "Summarize the top candidates currently in Screening status: who they are, which roles they applied for, and any notable signals from the pipeline.";

// ----- State -----
let sessionId = crypto.randomUUID().replace(/-/g, "");
let isWaiting = false;

// ----- DOM Refs -----
const chatMessages   = document.getElementById("chat-messages");
const chatInput      = document.getElementById("chat-input");
const sendBtn        = document.getElementById("send-btn");
const sessionDisplay = document.getElementById("session-display");
const apiStatus      = document.getElementById("api-status");

// ----- Init -----
document.addEventListener("DOMContentLoaded", () => {
    sessionDisplay.textContent = sessionId.slice(0, 12) + "…";
    checkApiStatus();
    setInterval(checkApiStatus, 15000);
    setupNavigation();
    setupQuickPanel();
    setupChat();
    setupSuggestions();
    setupCandidateForm();
    setupRefreshButtons();
    setupThemeToggle();
    
    // Global click-to-copy disabled in favor of inline onclick attributes
});

// =============================================================================
// Theme Toggle
// =============================================================================

function setupThemeToggle() {
    const toggle = document.getElementById("theme-toggle");
    const label  = toggle.querySelector(".theme-label");

    // Restore saved preference
    const saved = localStorage.getItem("hireai-theme");
    if (saved === "light") {
        document.documentElement.setAttribute("data-theme", "light");
        label.textContent = "Dark Mode";
    }

    toggle.addEventListener("click", () => {
        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        if (isLight) {
            document.documentElement.removeAttribute("data-theme");
            label.textContent = "Light Mode";
            localStorage.setItem("hireai-theme", "dark");
        } else {
            document.documentElement.setAttribute("data-theme", "light");
            label.textContent = "Dark Mode";
            localStorage.setItem("hireai-theme", "light");
        }
    });
}

// =============================================================================
// Navigation
// =============================================================================

function setActiveView(view) {
    document.querySelectorAll(".nav-item").forEach(n => {
        n.classList.toggle("active", n.dataset.view === view);
    });
    document.querySelectorAll(".view").forEach(v => {
        v.classList.toggle("active", v.id === `view-${view}`);
    });
    if (view === "jobs") loadJobs();
    if (view === "pipeline") loadPipeline();
    if (view === "add-candidate") loadAddCandidateForm();
}

function setupNavigation() {
    document.querySelectorAll(".nav-item").forEach(btn => {
        btn.addEventListener("click", () => setActiveView(btn.dataset.view));
    });
}

function openChatWithPrompt(text) {
    setActiveView("chat");
    chatInput.value = text;
    chatInput.dispatchEvent(new Event("input"));
    chatInput.focus();
}

function refreshCurrentView() {
    const active = document.querySelector(".view.active");
    if (!active) return;
    if (active.id === "view-jobs") loadJobs();
    else if (active.id === "view-pipeline") loadPipeline();
    else if (active.id === "view-add-candidate") loadAddCandidateForm();
}

function appendQuickSection(root, title, actions) {
    const section = document.createElement("div");
    section.className = "quick-actions-section";
    const h = document.createElement("h4");
    h.className = "quick-actions-section-title";
    h.textContent = title;
    section.appendChild(h);
    const list = document.createElement("div");
    list.className = "quick-actions-list";
    actions.forEach(({ label, fn }) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "quick-action-btn";
        b.textContent = label;
        b.addEventListener("click", fn);
        list.appendChild(b);
    });
    section.appendChild(list);
    root.appendChild(section);
}

function setupQuickPanel() {
    const root = document.getElementById("quick-actions-root");
    if (!root) return;

    appendQuickSection(root, "Ask AI about…", [
        { label: "Create job description", fn: () => openChatWithPrompt(JD_STARTER_PROMPT) },
        { label: "Schedule an interview", fn: () => openChatWithPrompt(PROMPT_SCHEDULE_INTERVIEW) },
        { label: "Email a candidate", fn: () => openChatWithPrompt(PROMPT_EMAIL_CANDIDATE) },
        { label: "Update pipeline status", fn: () => openChatWithPrompt(PROMPT_UPDATE_STATUS) },
        { label: "Summarize Screening candidates", fn: () => openChatWithPrompt(PROMPT_SCREENING_SUMMARY) },
        { label: "List open jobs (in chat)", fn: () => openChatWithPrompt(PROMPT_OPEN_JOBS_ONLY) },
    ]);

    appendQuickSection(root, "Tools", [
        { label: "Refresh this view", fn: () => refreshCurrentView() },
        {
            label: "Open API docs",
            fn: () => window.open(`${API_BASE}/docs`, "_blank", "noopener,noreferrer"),
        },
    ]);
}

// =============================================================================
// API Status
// =============================================================================

async function checkApiStatus() {
    const dot  = apiStatus.querySelector(".status-dot");
    const text = apiStatus.querySelector(".status-text");
    try {
        const res = await fetch(`${API_BASE}/health`, { signal: AbortSignal.timeout(3000) });
        if (res.ok) {
            dot.className = "status-dot online";
            text.textContent = "API Online";
        } else {
            dot.className = "status-dot offline";
            text.textContent = "API Error";
        }
    } catch {
        dot.className = "status-dot offline";
        text.textContent = "API Offline";
    }
}

// =============================================================================
// Chat
// =============================================================================

function setupChat() {
    // Auto-resize textarea
    chatInput.addEventListener("input", () => {
        chatInput.style.height = "auto";
        chatInput.style.height = Math.min(chatInput.scrollHeight, 120) + "px";
        sendBtn.disabled = !chatInput.value.trim();
    });

    // Send on Enter (Shift+Enter for newline)
    chatInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            if (chatInput.value.trim() && !isWaiting) sendMessage();
        }
    });

    sendBtn.addEventListener("click", () => {
        if (chatInput.value.trim() && !isWaiting) sendMessage();
    });

    // New chat
    document.getElementById("btn-new-chat").addEventListener("click", () => {
        sessionId = crypto.randomUUID().replace(/-/g, "");
        sessionDisplay.textContent = sessionId.slice(0, 12) + "…";
        chatMessages.innerHTML = "";
        // Re-add welcome
        chatMessages.innerHTML = getWelcomeHTML();
        setupSuggestions();
    });
}

function setupSuggestions() {
    document.querySelectorAll(".suggestion").forEach(btn => {
        btn.addEventListener("click", () => {
            if (btn.dataset.openView) {
                setActiveView(btn.dataset.openView);
                return;
            }
            chatInput.value = btn.dataset.prompt;
            chatInput.dispatchEvent(new Event("input"));
            sendMessage();
        });
    });
}

async function sendMessage() {
    const text = chatInput.value.trim();
    if (!text || isWaiting) return;

    // Clear welcome if present
    const welcome = chatMessages.querySelector(".welcome-message");
    if (welcome) welcome.remove();

    // Add user message
    appendMessage("user", text);
    chatInput.value = "";
    chatInput.style.height = "auto";
    sendBtn.disabled = true;

    // Show typing
    isWaiting = true;
    const typingEl = showTyping();

    try {
        const res = await fetch(`${API_BASE}/run`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                message: text,
                session_id: sessionId,
                user_id: "frontend_user"
            })
        });

        typingEl.remove();

        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: "Unknown error" }));
            appendMessage("assistant", `⚠️ Error: ${err.detail || res.statusText}`);
        } else {
            const data = await res.json();
            appendMessage("assistant", data.response);
        }
    } catch (err) {
        typingEl.remove();
        appendMessage("assistant", `⚠️ Could not reach the API. Is the server running?\n\n${err.message}`);
    }

    isWaiting = false;
}

function appendMessage(role, content) {
    const div = document.createElement("div");
    div.className = `message ${role}`;
    const avatarText = role === "assistant" ? "AI" : "You";
    
    let processedContent = content;
    
    // Intercept and format known structured data from the assistant
    if (role === "assistant" && processedContent) {
        if (processedContent.includes("] (Role:") && processedContent.includes("| ID:")) {
            const lines = processedContent.split("\n");
            let newLines = [];
            let pipelineLines = [];
            
            for (let i = 0; i < lines.length; i++) {
                // Match anything looking like "Name [Status] (Role: Title) | ID: uuid"
                // It can start with '-', '*', or nothing.
                const match = lines[i].match(/^(?:[-*0-9.]*\s*)?(.+?)\s+\[(.+?)\]\s+\(Role:\s*(.+?)\)\s*\|\s*ID:\s*(.+)/);
                
                if (match) {
                    pipelineLines.push(lines[i]);
                } else {
                    // Ignore empty lines if we are inside a pipeline block
                    if (pipelineLines.length > 0 && lines[i].trim() === "") {
                        continue;
                    }
                    if (pipelineLines.length > 0) {
                        newLines.push(renderPipelineTable(pipelineLines));
                        pipelineLines = [];
                    }
                    // Avoid pushing headers like "Pipeline (8 candidates)" if we just render table anyway
                    // but we might want to keep the context text, so we only remove it if it strictly looks like "Pipeline (N candidates)"
                    if (lines[i].includes("Pipeline (") && lines[i].includes("candidates)")) {
                        continue;
                    }
                    newLines.push(lines[i]);
                }
            }
            if (pipelineLines.length > 0) {
                newLines.push(renderPipelineTable(pipelineLines));
            }
            processedContent = newLines.join("\n");
        }
    }
    
    // Parse markdown for assistant, escape html for user
    const formattedContent = role === "assistant" 
        ? marked.parse(processedContent) 
        : escapeHtml(processedContent);

    div.innerHTML = `
        <div class="message-avatar">${avatarText}</div>
        <div class="message-content markdown-body">${formattedContent}</div>
    `;
    chatMessages.appendChild(div);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function renderPipelineTable(lines) {
    let html = `\n<table class="pipeline-table" style="margin-top: 1rem; margin-bottom: 1rem;">
        <thead>
            <tr>
                <th>Candidate</th>
                <th>Status</th>
                <th>Role</th>
                <th>ID</th>
            </tr>
        </thead>
        <tbody>`;
    
    lines.forEach(line => {
        const match = line.match(/^(?:[-*0-9.]*\s*)?(.+?)\s+\[(.+?)\]\s+\(Role:\s*(.+?)\)\s*\|\s*ID:\s*(.+)/);
        if (!match) return;
        let [, name, status, role, id] = match;
        
        name = name.replace(/^\*+|\*+$/g, '').trim();
        status = status.replace(/^\*+|\*+$/g, '').trim();
        role = role.replace(/^\*+|\*+$/g, '').trim();
        const statusClass = status.toLowerCase().replace(/\s+/g, "");
        html += `
            <tr>
                <td><strong>${escapeHtml(name)}</strong></td>
                <td><span class="status-pill ${statusClass}">${status}</span></td>
                <td>${escapeHtml(role)}</td>
                <td class="candidate-id-cell" title="${id.trim()}" onclick="
                    navigator.clipboard.writeText('${id.trim()}');
                    this.textContent='Copied!';
                    setTimeout(()=>this.textContent='${id.trim().substring(0,8)}…',1500);
                ">${id.trim().substring(0, 8)}…</td>
            </tr>`;
    });
    
    html += `</tbody></table>\n`;
    return html;
}

function showTyping() {
    const div = document.createElement("div");
    div.className = "message assistant";
    div.innerHTML = `
        <div class="message-avatar">AI</div>
        <div class="message-content">
            <div class="typing-indicator">
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
            </div>
        </div>
    `;
    chatMessages.appendChild(div);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return div;
}

function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}

function getWelcomeHTML() {
    return `
    <div class="welcome-message">
        <div class="welcome-icon">
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
                <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/>
                <circle cx="12" cy="7" r="4"/>
            </svg>
        </div>
        <h2>Welcome to HireAI</h2>
        <p>I can help you manage your entire recruitment pipeline. Try one of these:</p>
        <div class="suggestions">
            <button class="suggestion" data-prompt="Create a Job Description for a Senior Python Engineer focusing on FastAPI and PostgreSQL">📝 Create a Job Description</button>
            <button class="suggestion" data-prompt="Show me all open jobs">📋 List Open Jobs</button>
            <button class="suggestion" data-prompt="Show me the current hiring pipeline">👥 View Hiring Pipeline</button>
            <button type="button" class="suggestion" data-open-view="add-candidate">➕ Add a Candidate</button>
        </div>
    </div>`;
}

function formatApiDetail(detail) {
    if (detail == null) return "Request failed";
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail))
        return detail.map((x) => (typeof x === "object" && x.msg ? x.msg : JSON.stringify(x))).join("; ");
    return String(detail);
}

async function loadAddCandidateForm() {
    const sel = document.getElementById("cand-job");
    const fb = document.getElementById("candidate-form-feedback");
    if (!sel) return;
    if (fb) {
        fb.textContent = "";
        fb.className = "form-feedback";
    }
    sel.innerHTML = '<option value="">Loading…</option>';
    try {
        const res = await fetch(`${API_BASE}/jobs/data?status=open`);
        const data = await res.json();
        const jobs = data.jobs || [];
        sel.innerHTML = "";
        if (jobs.length === 0) {
            sel.innerHTML =
                '<option value="">No open jobs — create one in Chat or reopen a closed job</option>';
            return;
        }
        sel.appendChild(new Option("Select an open job…", ""));
        jobs.forEach((j) => {
            sel.appendChild(new Option(j.title, j.job_id));
        });
    } catch {
        sel.innerHTML = '<option value="">Failed to load jobs</option>';
    }
}

function setupCandidateForm() {
    const form = document.getElementById("form-add-candidate");
    const feedback = document.getElementById("candidate-form-feedback");
    if (!form) return;
    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        feedback.textContent = "";
        feedback.className = "form-feedback";
        const name = document.getElementById("cand-name").value.trim();
        const email = document.getElementById("cand-email").value.trim();
        const phone = document.getElementById("cand-phone").value.trim();
        const job_id = document.getElementById("cand-job").value;
        if (!job_id) {
            feedback.textContent = "Please select a job.";
            feedback.classList.add("error");
            return;
        }
        const body = { name, email, job_id, phone: phone || null };
        try {
            const res = await fetch(`${API_BASE}/candidates`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
                feedback.textContent = formatApiDetail(data.detail);
                feedback.classList.add("error");
                return;
            }
            feedback.textContent = `${data.message} Open Pipeline to see them. ID: ${data.candidate_id}`;
            feedback.classList.add("success");
            form.reset();
            loadAddCandidateForm();
        } catch (err) {
            feedback.textContent = err.message;
            feedback.classList.add("error");
        }
    });
}

// =============================================================================
// Jobs
// =============================================================================

function setupRefreshButtons() {
    document.getElementById("btn-refresh-jobs").addEventListener("click", loadJobs);
    document.getElementById("btn-refresh-pipeline").addEventListener("click", loadPipeline);
}

function jobStatusLabel(status) {
    if (!status) return "";
    return status.charAt(0).toUpperCase() + status.slice(1).toLowerCase();
}

async function patchJobStatus(jobId, status) {
    try {
        const res = await fetch(`${API_BASE}/jobs/${jobId}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            alert(formatApiDetail(data.detail) || "Update failed");
            return;
        }
        loadJobs();
    } catch (err) {
        alert(err.message || "Update failed");
    }
}

async function loadJobs() {
    const grid = document.getElementById("jobs-grid");
    grid.innerHTML = '<div class="loading-state">Loading jobs...</div>';

    try {
        const res = await fetch(`${API_BASE}/jobs/data`);
        const data = await res.json();
        const jobs = data.jobs || [];

        if (jobs.length === 0) {
            grid.innerHTML = '<div class="empty-state">No jobs found. Create one via chat!</div>';
            return;
        }

        grid.innerHTML = "";
        jobs.forEach((j) => {
            const status = (j.status || "open").toLowerCase();
            const label = jobStatusLabel(status);
            const card = document.createElement("div");
            card.className = "job-card";

            let actionsHtml = "";
            if (status === "closed") {
                actionsHtml = `<button type="button" class="btn btn-secondary" data-action="open">Mark open</button>`;
            } else {
                actionsHtml = `<button type="button" class="btn btn-secondary" data-action="closed">Mark closed</button>`;
            }

            card.innerHTML = `
                <div class="job-card-header">
                    <div class="job-title">${escapeHtml(j.title || "")}</div>
                    <span class="job-status ${status}" title="Job status">${escapeHtml(label)}</span>
                </div>
                <div class="job-id">ID: ${escapeHtml(j.job_id)}</div>
                <div class="job-card-actions">${actionsHtml}</div>
            `;
            const btn = card.querySelector("[data-action]");
            if (btn) {
                btn.addEventListener("click", () =>
                    patchJobStatus(j.job_id, btn.getAttribute("data-action"))
                );
            }
            grid.appendChild(card);
        });
    } catch (err) {
        grid.innerHTML = `<div class="empty-state">⚠️ Failed to load jobs: ${err.message}</div>`;
    }
}

// =============================================================================
// Pipeline
// =============================================================================

async function loadPipeline() {
    const container = document.getElementById("pipeline-content");
    container.innerHTML = '<div class="loading-state">Loading pipeline...</div>';

    try {
        const res = await fetch(`${API_BASE}/pipeline`);
        const data = await res.json();
        const raw = data.pipeline || "";

        if (!raw || raw === "No candidates found in the pipeline.") {
            container.innerHTML = '<div class="empty-state">No candidates in the pipeline yet.</div>';
            return;
        }

        // Parse: "Pipeline (N candidates):\n- Name [Status] (Role: Title) | ID: uuid"
        const lines = raw.split("\n").filter(l => l.startsWith("- "));

        let html = `
        <table class="pipeline-table">
            <thead>
                <tr>
                    <th>Candidate</th>
                    <th>Status</th>
                    <th>Role</th>
                    <th>ID</th>
                </tr>
            </thead>
            <tbody>
        `;

        lines.forEach(line => {
            const match = line.match(/- (.+?) \[(.+?)\] \(Role: (.+?)\) \| ID: (.+)/);
            if (!match) return;
            const [, name, status, role, id] = match;
            const statusClass = status.toLowerCase().replace(/\s+/g, "");
            html += `
                <tr>
                    <td><strong>${escapeHtml(name)}</strong></td>
                    <td><span class="status-pill ${statusClass}">${status}</span></td>
                    <td>${escapeHtml(role)}</td>
                    <td class="candidate-id-cell" title="${id.trim()}" onclick="
                        navigator.clipboard.writeText('${id.trim()}');
                        this.textContent='Copied!';
                        setTimeout(()=>this.textContent='${id.trim().slice(0,8)}…',1500);
                    ">${id.trim().slice(0, 8)}…</td>
                </tr>
            `;
        });

        html += `</tbody></table>`;
        container.innerHTML = html;

    } catch (err) {
        container.innerHTML = `<div class="empty-state">⚠️ Failed to load pipeline: ${err.message}</div>`;
    }
}
