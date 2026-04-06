/* =============================================================================
   AI Hiring Assistant — Frontend Application Logic
   ============================================================================= */

/**
 * FastAPI base URL. When the UI is opened from Live Server (e.g. :5500), `origin` would be wrong;
 * we default to port 8000 on localhost instead.
 * Override: <meta name="hireai-api-base" content="http://127.0.0.1:8000">
 */
function resolveApiBase() {
    const meta = document.querySelector('meta[name="hireai-api-base"]');
    const fromMeta = meta?.getAttribute("content")?.trim();
    if (fromMeta) {
        return fromMeta.replace(/\/$/, "");
    }
    if (window.location.protocol === "file:") {
        return "http://127.0.0.1:8000";
    }
    const port = window.location.port;
    if (port === "8000" || port === "8080") {
        return window.location.origin;
    }
    const host = window.location.hostname;
    if (
        window.location.protocol === "http:" &&
        (host === "localhost" || host === "127.0.0.1")
    ) {
        return `http://${host}:8000`;
    }
    return window.location.origin;
}

const API_BASE = resolveApiBase();

/** Pipeline / API status values (must match server check constraint). */
const CANDIDATE_STATUSES = [
    "Applied",
    "Screening",
    "Interview",
    "Offer",
    "Hired",
    "Rejected",
];

/** When the job applicants panel is open, holds the active job for refresh/delete reload. */
let jobApplicantsContext = { jobId: null, jobTitle: "" };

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

/** Curated skills for JD Builder (Naukri-style tags). */
const JD_SKILL_BANK = [
    "Python",
    "FastAPI",
    "Django",
    "Flask",
    "Pydantic",
    "OpenAPI",
    "REST APIs",
    "GraphQL",
    "PostgreSQL",
    "MySQL",
    "SQL",
    "SQLAlchemy",
    "Alembic",
    "async Python",
    "pytest",
    "Docker",
    "Kubernetes",
    "CI/CD",
    "Terraform",
    "AWS",
    "GCP",
    "Azure",
    "Redis",
    "Kafka",
    "RabbitMQ",
    "TypeScript",
    "JavaScript",
    "React",
    "Vue",
    "Node.js",
    "Java",
    "Spring Boot",
    "Go",
    "Rust",
    "C#",
    ".NET",
    "MongoDB",
    "Elasticsearch",
    "Git",
    "Linux",
    "System design",
    "ML / AI",
    "PyTorch",
    "TensorFlow",
];

const JD_SENIORITY_LABELS = {
    junior: "Junior",
    mid: "Mid-level",
    senior: "Senior",
    staff: "Staff",
    lead: "Lead",
};

const JD_REMOTE_COPY = {
    remote_friendly:
        "We are remote-friendly and welcome candidates in overlapping time zones; we support flexible, inclusive ways of working.",
    hybrid: "This is a hybrid role combining focused remote work with intentional in-person collaboration.",
    onsite: "This role is primarily on-site; we will discuss commuting and relocation support as needed.",
};

// ----- State -----
let sessionId = crypto.randomUUID().replace(/-/g, "");
let isWaiting = false;
let jdSkillBankRendered = false;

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
    setupJdBuilder();
    setupJobJdDialog();
    setupCandidateDetailDialog();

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
    if (view === "jobs") {
        resetJobsViewToList();
        loadJobs();
    }
    if (view === "pipeline") loadPipeline();
    if (view === "add-candidate") loadAddCandidateForm();
    if (view === "jd-builder") onEnterJdBuilder();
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

function openJdBuilder() {
    setActiveView("jd-builder");
    const t = document.getElementById("jd-title");
    if (t) t.focus();
}

function refreshCurrentView() {
    const active = document.querySelector(".view.active");
    if (!active) return;
    if (active.id === "view-jobs") {
        const panel = document.getElementById("jobs-applicants-state");
        if (
            panel &&
            !panel.classList.contains("is-hidden") &&
            jobApplicantsContext.jobId
        ) {
            loadJobApplicants(jobApplicantsContext.jobId);
        } else {
            loadJobs();
        }
    }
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
        { label: "Create job description", fn: () => openJdBuilder() },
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
    if (apiStatus) {
        apiStatus.title = `Trying ${API_BASE}/health — open UI from http://127.0.0.1:8000/ or run Uvicorn on port 8000`;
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
            if (btn.dataset.openView === "jd-builder") {
                openJdBuilder();
                return;
            }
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
        appendMessage(
            "assistant",
            `⚠️ Could not reach the API at **${API_BASE}**.\n\n` +
                `Start the server from the project root:\n` +
                `\`uvicorn hiring_assistant.main:app --reload --host 127.0.0.1 --port 8000\`\n\n` +
                `Or open the app at **http://127.0.0.1:8000/** (same origin as the API).\n\n` +
                `(${err.message})`
        );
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
            <button type="button" class="suggestion" data-open-view="jd-builder">📝 Create a Job Description</button>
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
                '<option value="">No open jobs — use JD Builder, Chat, or reopen a closed job</option>';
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
        const resumeInput = document.getElementById("cand-resume-pdf");
        const resumeFile = resumeInput && resumeInput.files && resumeInput.files[0];
        if (
            resumeFile &&
            !/\.pdf$/i.test(resumeFile.name) &&
            resumeFile.type &&
            !String(resumeFile.type).includes("pdf")
        ) {
            feedback.textContent = "Resume must be a PDF file.";
            feedback.classList.add("error");
            return;
        }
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
            let msg = `${data.message} Open Pipeline to see them. ID: ${data.candidate_id}. Automatic screening runs in the background.`;
            if (resumeFile && data.candidate_id) {
                feedback.textContent = `${msg} Uploading resume…`;
                feedback.classList.add("success");
                const up = await postResumePdfForCandidate(data.candidate_id, resumeFile);
                if (!up.ok) {
                    feedback.textContent = `${msg} Resume upload failed: ${formatApiDetail(up.data.detail) || "error"}`;
                    feedback.classList.add("error");
                    form.reset();
                    loadAddCandidateForm();
                    return;
                }
                const n =
                    typeof up.data.extracted_chars === "number" ? up.data.extracted_chars : 0;
                msg += ` Resume saved (${n.toLocaleString()} characters extracted); vector reindex queued.`;
            }
            feedback.textContent = msg;
            feedback.classList.remove("error");
            feedback.classList.add("success");
            form.reset();
            loadAddCandidateForm();
            loadPipeline();
        } catch (err) {
            feedback.textContent = err.message;
            feedback.classList.add("error");
        }
    });
}

// =============================================================================
// JD Builder
// =============================================================================

function jdFeedback(msg, kind) {
    const el = document.getElementById("jd-builder-feedback");
    if (!el) return;
    el.textContent = msg || "";
    el.className = "form-feedback" + (kind === "error" ? " error" : kind === "success" ? " success" : "");
}

function cycleJdChipState(btn) {
    const order = ["off", "must", "nice"];
    const cur = btn.getAttribute("data-state") || "off";
    const i = order.indexOf(cur);
    const next = order[(i + 1) % order.length];
    btn.setAttribute("data-state", next);
    btn.setAttribute("aria-pressed", next === "off" ? "false" : "true");
}

function collectJdSkillsFromDom() {
    const must = [];
    const nice = [];
    document.querySelectorAll("#jd-skill-bank .jd-chip").forEach((btn) => {
        const s = btn.getAttribute("data-skill");
        const st = btn.getAttribute("data-state");
        if (!s) return;
        if (st === "must") must.push(s);
        else if (st === "nice") nice.push(s);
    });
    return { must, nice };
}

function buildJdTemplateText() {
    const title = document.getElementById("jd-title")?.value.trim() || "";
    if (!title) return null;

    const seniority = document.getElementById("jd-seniority")?.value || "senior";
    const remote = document.getElementById("jd-remote")?.value || "remote_friendly";
    const companyNotes = document.getElementById("jd-company-notes")?.value.trim() || "";
    const { must, nice } = collectJdSkillsFromDom();

    const senLabel = JD_SENIORITY_LABELS[seniority] || seniority;
    const remotePara = JD_REMOTE_COPY[remote] || "";

    const stackLine =
        must.length > 0
            ? `You'll work hands-on with **${must.join(", ")}**` +
              (nice.length ? `; exposure to **${nice.join(", ")}** is a plus.` : ".")
            : "We'll align on technical expectations during the process; bring your strongest relevant experience.";

    let desc = "";
    if (companyNotes) {
        desc += companyNotes.trim() + "\n\n";
    }
    desc += `We're hiring a **${senLabel} ${title}**. ${remotePara}\n\n`;
    desc += "## About the role\n\n";
    desc +=
        "You'll design, build, and operate reliable software with a pragmatic eye on quality and delivery. ";
    desc += stackLine + "\n\n";
    desc += "## What you will do\n\n";
    desc += "- Own features and fixes end-to-end: design, implementation, tests, and rollout.\n";
    desc += "- Collaborate in code review and help keep our APIs and data layer maintainable.\n";
    desc += "- Debug production issues calmly and improve observability where it matters.\n";
    desc += "- Partner with product and peers; communicate tradeoffs clearly and respectfully.\n\n";
    if (must.length > 0) {
        desc += "## Tech stack & themes\n\n";
        desc += `We care about real depth in: **${must.join(", ")}**`;
        if (nice.length) desc += `. Also valued: **${nice.join(", ")}**.`;
        desc += "\n\n";
    }
    desc += "## What good looks like (first 6 months)\n\n";
    desc += "- You've shipped meaningful changes to production and earned trust in your area.\n";
    desc += "- You've improved tests, observability, or developer experience where it was needed.\n";
    desc +=
        "- You've built relationships across the team and contributed to inclusive, candid feedback.\n";

    const requirements = [];
    if (["senior", "staff", "lead"].includes(seniority)) {
        requirements.push(
            `${seniority === "senior" ? "Roughly 5+ years" : "Several years"} of professional experience shipping production services or equivalent depth.`
        );
        requirements.push(
            "Comfort owning API and data-layer design, code review, mentoring or leveling up peers, and production debugging."
        );
    } else if (seniority === "mid") {
        requirements.push("Solid experience shipping software in team settings, with growth toward ownership.");
    } else {
        requirements.push("Foundational skills and enthusiasm to grow with structured support from the team.");
    }
    must.forEach((s) => {
        requirements.push(`Hands-on experience with ${s}.`);
    });
    requirements.push("Clear written and spoken communication; inclusive collaboration across differences.");
    nice.forEach((s) => {
        requirements.push(`Nice to have: ${s}.`);
    });

    return { description: desc, requirements };
}

function renderJdSkillBankOnce() {
    const bank = document.getElementById("jd-skill-bank");
    if (!bank || jdSkillBankRendered) return;
    jdSkillBankRendered = true;
    JD_SKILL_BANK.forEach((skill) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "jd-chip";
        btn.setAttribute("data-skill", skill);
        btn.setAttribute("data-state", "off");
        btn.setAttribute("aria-pressed", "false");
        btn.textContent = skill;
        btn.title = "Click: off → must-have → nice-to-have → off";
        btn.addEventListener("click", () => cycleJdChipState(btn));
        bank.appendChild(btn);
    });
}

function filterJdSkillChips() {
    const q = (document.getElementById("jd-skill-filter")?.value || "").trim().toLowerCase();
    document.querySelectorAll("#jd-skill-bank .jd-chip").forEach((btn) => {
        const skill = (btn.getAttribute("data-skill") || "").toLowerCase();
        btn.classList.toggle("jd-chip-hidden", q.length > 0 && !skill.includes(q));
    });
}

function addJdCustomSkill() {
    const input = document.getElementById("jd-custom-skill");
    const bank = document.getElementById("jd-skill-bank");
    if (!input || !bank) return;
    const raw = input.value.trim();
    if (!raw) return;
    const exists = [...bank.querySelectorAll(".jd-chip")].some(
        (b) => (b.getAttribute("data-skill") || "").toLowerCase() === raw.toLowerCase()
    );
    if (exists) {
        jdFeedback("That skill is already in the list.", "error");
        return;
    }
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "jd-chip";
    btn.setAttribute("data-skill", raw);
    btn.setAttribute("data-state", "must");
    btn.setAttribute("aria-pressed", "true");
    btn.textContent = raw;
    btn.title = "Click: off → must-have → nice-to-have → off";
    btn.addEventListener("click", () => cycleJdChipState(btn));
    bank.appendChild(btn);
    const filterEl = document.getElementById("jd-skill-filter");
    if (filterEl) filterEl.value = "";
    filterJdSkillChips();
    input.value = "";
    jdFeedback("");
    btn.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function applyJdTemplateToPreview() {
    jdFeedback("");
    const built = buildJdTemplateText();
    if (!built) {
        jdFeedback("Enter a job title first.", "error");
        return;
    }
    document.getElementById("jd-preview-description").value = built.description;
    document.getElementById("jd-preview-requirements").value = built.requirements.join("\n");
}

function onEnterJdBuilder() {
    renderJdSkillBankOnce();
}

async function jdPolishWithAi() {
    jdFeedback("");
    const title = document.getElementById("jd-title")?.value.trim() || "";
    if (!title) {
        jdFeedback("Enter a job title first.", "error");
        return;
    }
    const seniority = document.getElementById("jd-seniority")?.value || "senior";
    const remote_policy = document.getElementById("jd-remote")?.value || "remote_friendly";
    const company_notes = document.getElementById("jd-company-notes")?.value.trim() || null;
    const { must, nice } = collectJdSkillsFromDom();
    const draft_description = document.getElementById("jd-preview-description")?.value || "";
    const reqText = document.getElementById("jd-preview-requirements")?.value || "";
    const draft_requirements = reqText
        .split("\n")
        .map((l) => l.trim())
        .filter(Boolean);

    const btn = document.getElementById("jd-btn-polish");
    if (btn) {
        btn.disabled = true;
        btn.textContent = "Polishing…";
    }
    try {
        const res = await fetch(`${API_BASE}/jd/polish`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                title,
                seniority,
                remote_policy,
                must_have: must,
                nice_to_have: nice,
                company_notes,
                draft_description: draft_description || null,
                draft_requirements: draft_requirements.length ? draft_requirements : null,
            }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            jdFeedback(formatApiDetail(data.detail) || "Polish failed", "error");
            return;
        }
        if (data.title) document.getElementById("jd-title").value = data.title;
        document.getElementById("jd-preview-description").value = data.description || "";
        document.getElementById("jd-preview-requirements").value = (data.requirements || []).join("\n");
        jdFeedback("Preview updated with AI polish. Review and click Save when ready.", "success");
    } catch (err) {
        jdFeedback(err.message || "Network error", "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = "Polish with AI";
        }
    }
}

function resetJdBuilderForm() {
    const titleEl = document.getElementById("jd-title");
    if (titleEl) titleEl.value = "";
    const notesEl = document.getElementById("jd-company-notes");
    if (notesEl) notesEl.value = "";
    const descEl = document.getElementById("jd-preview-description");
    if (descEl) descEl.value = "";
    const reqEl = document.getElementById("jd-preview-requirements");
    if (reqEl) reqEl.value = "";
    const filterEl = document.getElementById("jd-skill-filter");
    if (filterEl) filterEl.value = "";
    const sen = document.getElementById("jd-seniority");
    if (sen) sen.value = "senior";
    const rem = document.getElementById("jd-remote");
    if (rem) rem.value = "remote_friendly";
    document.querySelectorAll("#jd-skill-bank .jd-chip").forEach((btn) => {
        btn.setAttribute("data-state", "off");
        btn.setAttribute("aria-pressed", "false");
    });
    filterJdSkillChips();
}

async function jdSaveJob() {
    jdFeedback("");
    const title = document.getElementById("jd-title")?.value.trim() || "";
    if (!title) {
        jdFeedback("Enter a job title first.", "error");
        return;
    }
    const description = document.getElementById("jd-preview-description")?.value || "";
    const reqText = document.getElementById("jd-preview-requirements")?.value || "";
    const requirements = reqText
        .split("\n")
        .map((l) => l.trim())
        .filter(Boolean);

    const btn = document.getElementById("jd-btn-save");
    if (btn) {
        btn.disabled = true;
        btn.textContent = "Saving…";
    }
    try {
        const res = await fetch(`${API_BASE}/jobs`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title, description, requirements }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            jdFeedback(formatApiDetail(data.detail) || "Save failed", "error");
            return;
        }
        jdFeedback(
            `${data.message} Job ID: ${data.job_id}. Open the Jobs tab to manage status.`,
            "success"
        );
        resetJdBuilderForm();
    } catch (err) {
        jdFeedback(err.message || "Network error", "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = "Save job to database";
        }
    }
}

function setupJdBuilder() {
    renderJdSkillBankOnce();
    document.getElementById("jd-btn-template")?.addEventListener("click", applyJdTemplateToPreview);
    document.getElementById("jd-btn-polish")?.addEventListener("click", jdPolishWithAi);
    document.getElementById("jd-btn-save")?.addEventListener("click", jdSaveJob);
    document.getElementById("jd-skill-filter")?.addEventListener("input", filterJdSkillChips);
    document.getElementById("jd-add-custom")?.addEventListener("click", addJdCustomSkill);
    document.getElementById("jd-custom-skill")?.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
            e.preventDefault();
            addJdCustomSkill();
        }
    });
}

// =============================================================================
// Jobs
// =============================================================================

function setupRefreshButtons() {
    document.getElementById("btn-refresh-jobs").addEventListener("click", () => {
        const panel = document.getElementById("jobs-applicants-state");
        if (
            panel &&
            !panel.classList.contains("is-hidden") &&
            jobApplicantsContext.jobId
        ) {
            loadJobApplicants(jobApplicantsContext.jobId);
        } else {
            loadJobs();
        }
    });
    document.getElementById("btn-refresh-pipeline").addEventListener("click", loadPipeline);
    document.getElementById("btn-job-applicants-back")?.addEventListener("click", backToJobsList);
}

function jobStatusLabel(status) {
    if (!status) return "";
    return status.charAt(0).toUpperCase() + status.slice(1).toLowerCase();
}

function resetJobsViewToList() {
    jobApplicantsContext = { jobId: null, jobTitle: "" };
    const list = document.getElementById("jobs-list-state");
    const panel = document.getElementById("jobs-applicants-state");
    if (list) list.classList.remove("is-hidden");
    if (panel) {
        panel.classList.add("is-hidden");
        panel.setAttribute("aria-hidden", "true");
    }
}

function showJobApplicantsPanel(jobId, jobTitle) {
    const title = jobTitle != null ? String(jobTitle).trim() : "";
    jobApplicantsContext = { jobId, jobTitle: title };
    document.getElementById("jobs-list-state")?.classList.add("is-hidden");
    const panel = document.getElementById("jobs-applicants-state");
    if (panel) {
        panel.classList.remove("is-hidden");
        panel.setAttribute("aria-hidden", "false");
    }
    const h = document.getElementById("job-applicants-title");
    if (h) h.textContent = title ? `Applicants — ${title}` : "Applicants";
    const sub = document.getElementById("job-applicants-subtitle");
    if (sub) sub.textContent = `Job ID: ${jobId}`;
    loadJobApplicants(jobId);
}

function backToJobsList() {
    resetJobsViewToList();
    loadJobs();
}

/**
 * Sort by screening score descending; unscreened last (API order preserved).
 * Assigns display rank 1..n only for rows with a numeric score.
 */
function buildJobApplicantRows(candidates) {
    const list = Array.isArray(candidates)
        ? candidates.filter((c) => c && String(c.candidate_id || "").trim())
        : [];
    const withScore = [];
    const withoutScore = [];
    for (const c of list) {
        const s = c.screening_score;
        const n = s == null || Number.isNaN(Number(s)) ? null : Number(s);
        if (n == null) withoutScore.push(c);
        else withScore.push({ candidate: c, score: n });
    }
    withScore.sort((a, b) => {
        if (b.score !== a.score) return b.score - a.score;
        return String(a.candidate.candidate_id).localeCompare(String(b.candidate.candidate_id));
    });
    const ordered = [...withScore.map((x) => x.candidate), ...withoutScore];
    let nextRank = 1;
    return ordered.map((c) => {
        const s = c.screening_score;
        const n = s == null || Number.isNaN(Number(s)) ? null : Number(s);
        const rankDisplay = n == null ? "—" : String(nextRank++);
        return { candidate: c, rankDisplay };
    });
}

async function loadJobApplicants(jobId) {
    const container = document.getElementById("job-applicants-content");
    if (!container) return;
    container.innerHTML = '<div class="loading-state">Loading applicants…</div>';

    try {
        const res = await fetch(
            `${API_BASE}/pipeline/data?job_id=${encodeURIComponent(jobId)}`
        );
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            container.innerHTML = `<div class="empty-state">⚠️ ${escapeHtml(formatApiDetail(data.detail) || "Could not load applicants")}</div>`;
            return;
        }
        const candidates = Array.isArray(data.candidates) ? data.candidates : [];

        if (!candidates.length) {
            container.innerHTML =
                '<div class="empty-state">No applicants for this job yet. Add candidates from <strong>Add candidate</strong> or chat.</div>';
            return;
        }

        const rows = buildJobApplicantRows(candidates);
        let html = `
        <div class="job-applicants-table-scroll">
        <table class="pipeline-table job-applicants-table">
            <thead>
                <tr>
                    <th class="job-applicants-rank-col">Rank</th>
                    <th>Candidate</th>
                    <th>Status</th>
                    <th class="pipeline-score-col">Screening</th>
                    <th>ID</th>
                    <th>Actions</th>
                </tr>
            </thead>
            <tbody>
        `;

        rows.forEach(({ candidate: c, rankDisplay }) => {
            const name = c.name != null ? String(c.name) : "";
            const status = c.status != null ? String(c.status) : "";
            const cid = String(c.candidate_id).trim();
            const statusClass = status.toLowerCase().replace(/\s+/g, "");
            const scoreCell = formatPipelineScreeningCell(
                c.screening_score,
                c.screening_decision
            );
            html += `
                <tr class="pipeline-candidate-row job-applicants-row" data-candidate-id="${escapeHtml(cid)}">
                    <td class="job-applicants-rank-cell">${escapeHtml(rankDisplay)}</td>
                    <td><strong>${escapeHtml(name)}</strong></td>
                    <td><span class="status-pill ${statusClass}">${escapeHtml(status)}</span></td>
                    <td class="pipeline-score-cell">${scoreCell}</td>
                    <td class="candidate-id-cell" title="${escapeHtml(cid)}" data-copy-id="${escapeHtml(cid)}">${escapeHtml(cid.slice(0, 8))}…</td>
                    <td class="pipeline-actions-cell">
                        <button type="button" class="btn btn-danger pipeline-delete-btn" data-delete-candidate="${escapeHtml(cid)}">Delete</button>
                    </td>
                </tr>
            `;
        });

        html += `</tbody></table></div>`;
        container.innerHTML = html;

        const table = container.querySelector(".job-applicants-table");
        if (table) {
            table.addEventListener("click", (e) => {
                const delBtn = e.target.closest("[data-delete-candidate]");
                if (delBtn) {
                    const candidateId = delBtn.getAttribute("data-delete-candidate");
                    if (candidateId) {
                        deletePipelineCandidate(candidateId, () =>
                            loadJobApplicants(jobId)
                        );
                    }
                    return;
                }
                const copyCell = e.target.closest(".candidate-id-cell[data-copy-id]");
                if (copyCell) {
                    const uuid = copyCell.getAttribute("data-copy-id");
                    if (uuid) {
                        navigator.clipboard.writeText(uuid);
                        const prev = copyCell.textContent;
                        copyCell.textContent = "Copied!";
                        setTimeout(() => {
                            copyCell.textContent = prev;
                        }, 1500);
                    }
                    return;
                }
                const row = e.target.closest("tr[data-candidate-id]");
                if (row) {
                    const openId = row.getAttribute("data-candidate-id");
                    if (openId) openCandidateDetail(openId);
                }
            });
        }
    } catch (err) {
        container.innerHTML = `<div class="empty-state">⚠️ Failed to load applicants: ${escapeHtml(err.message)}</div>`;
    }
}

function setupJobJdDialog() {
    const dlg = document.getElementById("job-jd-dialog");
    if (!dlg) return;
    dlg.addEventListener("click", (e) => {
        if (e.target === dlg) dlg.close();
    });
}

async function viewJobJd(jobId) {
    const dlg = document.getElementById("job-jd-dialog");
    if (!dlg) return;
    try {
        const res = await fetch(`${API_BASE}/jobs/${jobId}`);
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            alert(formatApiDetail(data.detail) || "Could not load job");
            return;
        }
        document.getElementById("job-jd-dialog-title").textContent = data.title || "";
        const st = (data.status || "open").toLowerCase();
        const statusEl = document.getElementById("job-jd-dialog-status");
        statusEl.textContent = jobStatusLabel(st);
        statusEl.className = "job-jd-dialog-status job-status " + st;
        document.getElementById("job-jd-dialog-id").textContent = `ID: ${data.job_id}`;
        const descEl = document.getElementById("job-jd-dialog-description");
        const raw = (data.description || "").trim();
        if (typeof marked !== "undefined" && typeof marked.parse === "function") {
            descEl.innerHTML = raw ? marked.parse(raw) : "<p><em>No description.</em></p>";
        } else {
            descEl.textContent = raw || "No description.";
        }
        const ul = document.getElementById("job-jd-dialog-requirements");
        ul.innerHTML = "";
        const reqs = data.requirements || [];
        if (reqs.length === 0) {
            const li = document.createElement("li");
            li.innerHTML = "<em>None listed.</em>";
            ul.appendChild(li);
        } else {
            reqs.forEach((r) => {
                const li = document.createElement("li");
                li.textContent = r;
                ul.appendChild(li);
            });
        }
        dlg.showModal();
    } catch (err) {
        alert(err.message || "Could not load job");
    }
}

// ----- Candidate detail (pipeline) -----
let candidateDetailCurrentId = null;

function fillCandidateStatusSelectOnce() {
    const sel = document.getElementById("candidate-detail-status");
    if (!sel || sel.dataset.populated === "1") return;
    sel.innerHTML = CANDIDATE_STATUSES.map(
        (s) => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`
    ).join("");
    sel.dataset.populated = "1";
}

async function populateCandidateJobSelect(selectedJobId) {
    const sel = document.getElementById("candidate-detail-job");
    if (!sel) return;
    sel.innerHTML = '<option value="">No job linked</option>';
    try {
        const res = await fetch(`${API_BASE}/jobs/data`);
        const data = await res.json().catch(() => ({}));
        const jobs = data.jobs || [];
        jobs.forEach((j) => {
            const opt = document.createElement("option");
            opt.value = j.job_id;
            opt.textContent = j.title || j.job_id;
            sel.appendChild(opt);
        });
    } catch {
        /* keep empty list besides "No job linked" */
    }
    sel.value = selectedJobId || "";
}

function setupCandidateDetailDialog() {
    const dlg = document.getElementById("candidate-detail-dialog");
    if (!dlg) return;
    fillCandidateStatusSelectOnce();
    dlg.addEventListener("click", (e) => {
        if (e.target === dlg) dlg.close();
    });
    document.getElementById("candidate-detail-btn-close")?.addEventListener("click", () => dlg.close());
    document.getElementById("candidate-detail-btn-save")?.addEventListener("click", saveCandidateDetailFromDialog);
    document.getElementById("candidate-detail-btn-upload-pdf")?.addEventListener("click", uploadCandidateResumePdf);
}

function setCandidateDetailFeedback(text, kind) {
    const el = document.getElementById("candidate-detail-feedback");
    if (!el) return;
    el.textContent = text || "";
    el.classList.remove("error", "success");
    if (kind === "error") el.classList.add("error");
    if (kind === "success") el.classList.add("success");
}

function applyCandidateDetailToForm(c) {
    document.getElementById("candidate-detail-title").textContent = c.name || "Candidate";
    const pill = document.getElementById("candidate-detail-status-pill");
    if (pill) {
        const st = (c.status || "Applied").toLowerCase().replace(/\s+/g, "");
        pill.textContent = c.status || "";
        pill.className = "status-pill " + st;
    }
    document.getElementById("candidate-detail-id").textContent = `ID: ${c.candidate_id}`;
    document.getElementById("candidate-detail-name").value = c.name || "";
    document.getElementById("candidate-detail-email").value = c.email || "";
    document.getElementById("candidate-detail-phone").value = c.phone || "";
    document.getElementById("candidate-detail-status").value = c.status || "Applied";
    document.getElementById("candidate-detail-notes").value = c.notes || "";
    const rs = document.getElementById("candidate-detail-resume-status");
    if (rs) {
        rs.textContent = "";
        rs.classList.remove("error");
        const rt = (c.resume_text || "").trim();
        if (rt.length > 0) {
            rs.textContent = `Resume on file (~${rt.length.toLocaleString()} characters). Upload a new PDF to replace.`;
        } else {
            rs.textContent = "No resume text yet — upload a PDF or add notes.";
        }
    }
    const pdfInput = document.getElementById("candidate-detail-resume-pdf");
    if (pdfInput) pdfInput.value = "";
    document.getElementById("candidate-detail-interview-flag").textContent = c.interview_scheduled
        ? "Yes"
        : "No";
    const whenEl = document.getElementById("candidate-detail-interview-when");
    if (whenEl) {
        whenEl.textContent = c.interview_datetime
            ? c.interview_datetime
            : "Not set";
    }
}

async function openCandidateDetail(candidateId) {
    const dlg = document.getElementById("candidate-detail-dialog");
    if (!dlg) return;
    candidateDetailCurrentId = candidateId;
    setCandidateDetailFeedback("Loading…", null);
    dlg.showModal();
    try {
        const res = await fetch(`${API_BASE}/candidates/${candidateId}`);
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            setCandidateDetailFeedback(formatApiDetail(data.detail) || "Could not load candidate", "error");
            return;
        }
        setCandidateDetailFeedback("", null);
        applyCandidateDetailToForm(data);
        await populateCandidateJobSelect(data.job_id || "");
    } catch (err) {
        setCandidateDetailFeedback(err.message || "Could not load candidate", "error");
    }
}

function setResumeUploadStatus(text, isError) {
    const el = document.getElementById("candidate-detail-resume-status");
    if (!el) return;
    el.textContent = text || "";
    el.classList.toggle("error", !!isError);
}

/**
 * POST a PDF to /candidates/{id}/resume/pdf. Returns { ok, data, res }.
 */
async function postResumePdfForCandidate(candidateId, file) {
    const fd = new FormData();
    fd.append("file", file, file.name);
    const res = await fetch(`${API_BASE}/candidates/${candidateId}/resume/pdf`, {
        method: "POST",
        body: fd,
    });
    const data = await res.json().catch(() => ({}));
    return { ok: res.ok, data, res };
}

async function uploadCandidateResumePdf() {
    const id = candidateDetailCurrentId;
    if (!id) return;
    const input = document.getElementById("candidate-detail-resume-pdf");
    const btn = document.getElementById("candidate-detail-btn-upload-pdf");
    const file = input && input.files && input.files[0];
    if (!file) {
        setResumeUploadStatus("Choose a PDF file first.", true);
        return;
    }
    if (!/\.pdf$/i.test(file.name) && file.type && !String(file.type).includes("pdf")) {
        setResumeUploadStatus("Please select a .pdf file.", true);
        return;
    }
    if (btn) {
        btn.disabled = true;
        btn.textContent = "Uploading…";
    }
    setResumeUploadStatus("Uploading and extracting text…", false);
    try {
        const { ok, data } = await postResumePdfForCandidate(id, file);
        if (!ok) {
            setResumeUploadStatus(formatApiDetail(data.detail) || "Upload failed", true);
            return;
        }
        const n = typeof data.extracted_chars === "number" ? data.extracted_chars : 0;
        if (data.candidate) {
            applyCandidateDetailToForm(data.candidate);
            await populateCandidateJobSelect(data.candidate.job_id || "");
        }
        setResumeUploadStatus(
            `Saved resume text (${n.toLocaleString()} characters). Vector reindex running in background.`,
            false
        );
        loadPipeline();
        if (input) input.value = "";
    } catch (err) {
        setResumeUploadStatus(err.message || "Upload failed", true);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = "Upload PDF";
        }
    }
}

async function saveCandidateDetailFromDialog() {
    const id = candidateDetailCurrentId;
    if (!id) return;
    const btn = document.getElementById("candidate-detail-btn-save");
    if (btn) {
        btn.disabled = true;
        btn.textContent = "Saving…";
    }
    setCandidateDetailFeedback("", null);
    const jobSel = document.getElementById("candidate-detail-job");
    const jobVal = (jobSel && jobSel.value.trim()) || null;
    const body = {
        name: document.getElementById("candidate-detail-name").value.trim(),
        email: document.getElementById("candidate-detail-email").value.trim(),
        phone: document.getElementById("candidate-detail-phone").value.trim(),
        status: document.getElementById("candidate-detail-status").value,
        notes: document.getElementById("candidate-detail-notes").value,
        job_id: jobVal,
    };
    try {
        const res = await fetch(`${API_BASE}/candidates/${id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            setCandidateDetailFeedback(formatApiDetail(data.detail) || "Save failed", "error");
            return;
        }
        setCandidateDetailFeedback("Saved.", "success");
        applyCandidateDetailToForm(data);
        loadPipeline();
    } catch (err) {
        setCandidateDetailFeedback(err.message || "Save failed", "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.textContent = "Save changes";
        }
    }
}

async function deleteJob(jobId, title) {
    const label = title || jobId;
    if (
        !confirm(
            `Delete job "${label}"?\n\nCandidates linked to this role keep their profile; the job link on their record is cleared.`
        )
    ) {
        return;
    }
    try {
        const res = await fetch(`${API_BASE}/jobs/${jobId}`, { method: "DELETE" });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            alert(formatApiDetail(data.detail) || "Delete failed");
            return;
        }
        loadJobs();
    } catch (err) {
        alert(err.message || "Delete failed");
    }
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
    resetJobsViewToList();
    const grid = document.getElementById("jobs-grid");
    grid.innerHTML = '<div class="loading-state">Loading jobs...</div>';

    try {
        const res = await fetch(`${API_BASE}/jobs/data`);
        const data = await res.json();
        const jobs = data.jobs || [];

        if (jobs.length === 0) {
            grid.innerHTML =
                '<div class="empty-state">No jobs found. Use <strong>JD Builder</strong> in the sidebar or ask in Chat.</div>';
            return;
        }

        grid.innerHTML = "";
        jobs.forEach((j) => {
            const status = (j.status || "open").toLowerCase();
            const label = jobStatusLabel(status);
            const card = document.createElement("div");
            card.className = "job-card";

            let statusBtnHtml = "";
            if (status === "closed") {
                statusBtnHtml = `<button type="button" class="btn btn-secondary" data-action="open">Mark open</button>`;
            } else {
                statusBtnHtml = `<button type="button" class="btn btn-secondary" data-action="closed">Mark closed</button>`;
            }

            card.innerHTML = `
                <div class="job-card-header">
                    <div class="job-title">${escapeHtml(j.title || "")}</div>
                    <span class="job-status ${status}" title="Job status">${escapeHtml(label)}</span>
                </div>
                <div class="job-id">ID: ${escapeHtml(j.job_id)}</div>
                <div class="job-card-actions">
                    <button type="button" class="btn btn-primary" data-act="applicants">Applicants</button>
                    <button type="button" class="btn btn-ghost" data-act="view">View JD</button>
                    <button type="button" class="btn btn-danger" data-act="delete">Delete</button>
                    ${statusBtnHtml}
                </div>
            `;
            card.querySelector("[data-act='applicants']")?.addEventListener("click", () =>
                showJobApplicantsPanel(j.job_id, j.title || "")
            );
            card.querySelector("[data-act='view']")?.addEventListener("click", () => viewJobJd(j.job_id));
            card.querySelector("[data-act='delete']")?.addEventListener("click", () =>
                deleteJob(j.job_id, j.title || "")
            );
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

async function deletePipelineCandidate(candidateId, afterDelete) {
    if (
        !confirm(
            "Permanently delete this candidate? Their email and interview history rows for this profile are removed as well."
        )
    ) {
        return;
    }
    try {
        const res = await fetch(`${API_BASE}/candidates/${candidateId}`, { method: "DELETE" });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            alert(formatApiDetail(data.detail) || "Delete failed");
            return;
        }
        if (typeof afterDelete === "function") {
            afterDelete();
        } else {
            loadPipeline();
        }
    } catch (err) {
        alert(err.message || "Delete failed");
    }
}

function formatPipelineScreeningCell(score, decision) {
    if (score == null || Number.isNaN(Number(score))) {
        return '<span class="pipeline-score-empty">—</span>';
    }
    const n = Number(score);
    const dec = decision ? String(decision).trim() : "";
    const decHtml = dec
        ? `<span class="pipeline-decision-hint" title="Screening decision">${escapeHtml(dec)}</span>`
        : "";
    return `<span class="pipeline-score-value">${n.toFixed(1)}</span>${decHtml ? " " + decHtml : ""}`;
}

async function loadPipeline() {
    const container = document.getElementById("pipeline-content");
    container.innerHTML = '<div class="loading-state">Loading pipeline...</div>';

    try {
        const res = await fetch(`${API_BASE}/pipeline/data`);
        const data = await res.json();
        const candidates = Array.isArray(data.candidates) ? data.candidates : [];

        if (!candidates.length) {
            container.innerHTML = '<div class="empty-state">No candidates in the pipeline yet.</div>';
            return;
        }

        let html = `
        <table class="pipeline-table">
            <thead>
                <tr>
                    <th>Candidate</th>
                    <th>Status</th>
                    <th>Role</th>
                    <th class="pipeline-score-col">Screening</th>
                    <th>ID</th>
                    <th>Actions</th>
                </tr>
            </thead>
            <tbody>
        `;

        candidates.forEach((c) => {
            const name = c.name != null ? String(c.name) : "";
            const status = c.status != null ? String(c.status) : "";
            const role = c.role != null ? String(c.role) : "";
            const cid = c.candidate_id != null ? String(c.candidate_id).trim() : "";
            if (!cid) return;
            const statusClass = status.toLowerCase().replace(/\s+/g, "");
            const scoreCell = formatPipelineScreeningCell(c.screening_score, c.screening_decision);
            html += `
                <tr class="pipeline-candidate-row" data-candidate-id="${escapeHtml(cid)}">
                    <td><strong>${escapeHtml(name)}</strong></td>
                    <td><span class="status-pill ${statusClass}">${escapeHtml(status)}</span></td>
                    <td>${escapeHtml(role)}</td>
                    <td class="pipeline-score-cell">${scoreCell}</td>
                    <td class="candidate-id-cell" title="${escapeHtml(cid)}" data-copy-id="${escapeHtml(cid)}">${escapeHtml(cid.slice(0, 8))}…</td>
                    <td class="pipeline-actions-cell">
                        <button type="button" class="btn btn-danger pipeline-delete-btn" data-delete-candidate="${escapeHtml(cid)}">Delete</button>
                    </td>
                </tr>
            `;
        });

        html += `</tbody></table>`;
        container.innerHTML = html;

        const table = container.querySelector(".pipeline-table");
        if (table) {
            table.addEventListener("click", (e) => {
                const delBtn = e.target.closest("[data-delete-candidate]");
                if (delBtn) {
                    const candidateId = delBtn.getAttribute("data-delete-candidate");
                    if (candidateId) deletePipelineCandidate(candidateId);
                    return;
                }
                const copyCell = e.target.closest(".candidate-id-cell[data-copy-id]");
                if (copyCell) {
                    const uuid = copyCell.getAttribute("data-copy-id");
                    if (uuid) {
                        navigator.clipboard.writeText(uuid);
                        const prev = copyCell.textContent;
                        copyCell.textContent = "Copied!";
                        setTimeout(() => {
                            copyCell.textContent = prev;
                        }, 1500);
                    }
                    return;
                }
                const row = e.target.closest("tr[data-candidate-id]");
                if (row) {
                    const openId = row.getAttribute("data-candidate-id");
                    if (openId) openCandidateDetail(openId);
                }
            });
        }

    } catch (err) {
        container.innerHTML = `<div class="empty-state">⚠️ Failed to load pipeline: ${err.message}</div>`;
    }
}
