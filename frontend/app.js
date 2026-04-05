/* =============================================================================
   AI Hiring Assistant — Frontend Application Logic
   ============================================================================= */

const API_BASE = ""; // Relative paths for same-origin deployment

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
    setupChat();
    setupSuggestions();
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

function setupNavigation() {
    document.querySelectorAll(".nav-item").forEach(btn => {
        btn.addEventListener("click", () => {
            const view = btn.dataset.view;
            // Update nav
            document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
            btn.classList.add("active");
            // Update views
            document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
            document.getElementById(`view-${view}`).classList.add("active");
            // Load data if needed
            if (view === "jobs") loadJobs();
            if (view === "pipeline") loadPipeline();
        });
    });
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
            <button class="suggestion" data-prompt="Add a candidate named Alex Johnson, email alex@example.com, phone 555-1234, applying for Senior Python Engineer">➕ Add a Candidate</button>
        </div>
    </div>`;
}

// =============================================================================
// Jobs
// =============================================================================

function setupRefreshButtons() {
    document.getElementById("btn-refresh-jobs").addEventListener("click", loadJobs);
    document.getElementById("btn-refresh-pipeline").addEventListener("click", loadPipeline);
}

async function loadJobs() {
    const grid = document.getElementById("jobs-grid");
    grid.innerHTML = '<div class="loading-state">Loading jobs...</div>';

    try {
        const res = await fetch(`${API_BASE}/jobs`);
        const data = await res.json();
        const raw = data.jobs || "";

        if (!raw || raw === "No jobs found.") {
            grid.innerHTML = '<div class="empty-state">No jobs found. Create one via chat!</div>';
            return;
        }

        // Parse the raw string: "Found N jobs:\n- ID: xxx | Title (status)"
        const lines = raw.split("\n").filter(l => l.startsWith("- ID:"));
        grid.innerHTML = "";

        lines.forEach(line => {
            // - ID: uuid | Title (status)
            const match = line.match(/- ID:\s*([^\s|]+)\s*\|\s*(.+)\s*\((\w+)\)/);
            if (!match) return;

            const [, id, title, status] = match;
            const card = document.createElement("div");
            card.className = "job-card";
            card.innerHTML = `
                <div class="job-card-header">
                    <div class="job-title">${escapeHtml(title.trim())}</div>
                    <span class="job-status ${status.toLowerCase()}">${status}</span>
                </div>
                <div class="job-id">ID: ${id}</div>
            `;
            grid.appendChild(card);
        });

        if (grid.children.length === 0) {
            grid.innerHTML = '<div class="empty-state">No jobs found.</div>';
        }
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
