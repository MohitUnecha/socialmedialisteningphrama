/* ─── DOM references ─────────────────────────────────────────── */
const authScreen           = document.querySelector("#auth-screen");
const appShell             = document.querySelector("#app-shell");
const loginForm            = document.querySelector("#login-form");
const loginUsername        = document.querySelector("#login-username");
const loginAccessCode      = document.querySelector("#login-access-code");
const loginError           = document.querySelector("#login-error");
const signedInUser         = document.querySelector("#signed-in-user");
const signOutButton        = document.querySelector("#sign-out-button");
const connectGoogleButton    = document.querySelector("#connect-google-button");
const disconnectGoogleButton = document.querySelector("#disconnect-google-button");
const manualSyncButton       = document.querySelector("#manual-sync-button");
const copySheetButton        = document.querySelector("#copy-sheet-button");
const sheetCopyBuffer        = document.querySelector("#sheet-copy-buffer");
const sheetExportStatus      = document.querySelector("#sheet-export-status");
const googleSetup            = document.querySelector("#google-setup");
const googleCardTitle        = document.querySelector("#google-card-title");
const googleSyncBadge        = document.querySelector("#google-sync-badge");
const googleNotConnected     = document.querySelector("#google-not-connected");
const googleConnectedView    = document.querySelector("#google-connected-view");
const openSheetLink          = document.querySelector("#open-sheet-link");
const sheetTitleText         = document.querySelector("#sheet-title-text");
const sheetSyncTime          = document.querySelector("#sheet-sync-time");
const appsScriptCode         = document.querySelector("#apps-script-code");
const copyScriptButton       = document.querySelector("#copy-script-button");
const appsScriptUrlInput     = document.querySelector("#apps-script-url-input");
const saveUrlButton          = document.querySelector("#save-url-button");
const urlSaveError           = document.querySelector("#url-save-error");
const jsonUpload           = document.querySelector("#json-upload");
const uploadStatus         = document.querySelector("#upload-status");
const helpToggle           = document.querySelector("#help-toggle");
const helpPanel            = document.querySelector("#help-panel");
const helpClose            = document.querySelector("#help-close");
const helpMessages         = document.querySelector("#help-messages");
const helpForm             = document.querySelector("#help-form");
const helpInput            = document.querySelector("#help-input");
const stateLine            = document.querySelector("#state-line");
const runButton            = document.querySelector("#run-button");
const resetButton          = document.querySelector("#reset-button");
const fullResetButton      = document.querySelector("#full-reset-button");
const useAi                = document.querySelector("#use-ai");
const resetOutput          = document.querySelector("#reset-output");
const limitInput           = document.querySelector("#limit");
const statusFilter         = document.querySelector("#status-filter");
const platformFilter       = document.querySelector("#platform-filter");
const categoryFilter       = document.querySelector("#category-filter");
const searchInput          = document.querySelector("#search-input");
const resultsBody          = document.querySelector("#results-body");
const detailContent        = document.querySelector("#detail-content");
const folderSummary        = document.querySelector("#folder-summary");
const categorySummary      = document.querySelector("#category-summary");
const agentQuality         = document.querySelector("#agent-quality");
const responseBankList     = document.querySelector("#response-bank-list");
const keyStatus            = document.querySelector("#key-status");
const analyticsSummary     = document.querySelector("#analytics-summary");
const escalationSummary    = document.querySelector("#escalation-summary");
const intelButton          = document.querySelector("#intel-button");
const intelContent         = document.querySelector("#intel-content");
const queueCount           = document.querySelector("#queue-count");
const agentRunStatus       = document.querySelector("#agent-run-status");
const toastContainer       = document.querySelector("#toast-container");

/* ─── State ──────────────────────────────────────────────────── */
let currentResults    = [];
let currentSummary    = null;
let apiEndpoints      = [];
let integrations      = {};
let responseBank      = {};
let selectedPostId    = null;
let uploadedPosts     = null;
let uploadedFileName  = "";
let helpConversation  = [];
let googleAccessToken = "";   // kept for backwards compat
let googlePollTimer   = null; // polls /api/google/status while connecting

/* ─── File carousel state ────────────────────────────────────── */
let fileHistory = [
  {
    id: "default",
    name: "Stress test mixed (30)",
    type: "default",
    posts: null,
    count: 30,
    platforms: { X: 10, Facebook: 6, Instagram: 7, Reddit: 7 },
  },
];
let activeFileId = "default";

const AUTH_USER        = "testing";
const AUTH_ACCESS_CODE = "testing101";

/* ─── Toast system ───────────────────────────────────────────── */
function showToast(message, { type = "default", duration = 4000 } = {}) {
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.innerHTML = message;
  toastContainer.appendChild(el);

  const remove = () => {
    el.classList.add("removing");
    el.addEventListener("animationend", () => el.remove(), { once: true });
  };

  const timer = setTimeout(remove, duration);
  el.addEventListener("click", () => { clearTimeout(timer); remove(); });
  return el;
}

/* ─── Helpers ────────────────────────────────────────────────── */
function number(value) {
  return new Intl.NumberFormat().format(value || 0);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function confidence(value) {
  if (typeof value !== "number") return "n/a";
  return `${Math.round(value * 100)}%`;
}

function providerLabel(provider) {
  const value = String(provider || "AI").toLowerCase();
  if (value === "groq") return "Groq";
  if (value === "tavily") return "Tavily";
  return value.toUpperCase();
}

function isSignedIn() {
  return localStorage.getItem("triage_user") === AUTH_USER;
}

function isGoogleConnected() {
  return localStorage.getItem("triage_google_connected") === "true";
}

function selectedSource() {
  return document.querySelector('input[name="post-source"]:checked')?.value || "default";
}

/* ─── Auth UI ────────────────────────────────────────────────── */
function updateAuthUi() {
  const signedIn = isSignedIn();
  authScreen.hidden = signedIn;
  appShell.classList.toggle("app-hidden", !signedIn);
  helpToggle.hidden = !signedIn;
  if (signedIn) signedInUser.textContent = localStorage.getItem("triage_user") || AUTH_USER;
}

/* ─── Google Sheets — Apps Script integration ────────────────── */

async function fetchGoogleStatus() {
  try {
    const res = await fetch("/api/google/status");
    return await res.json();
  } catch {
    return { connected: false, state: "idle" };
  }
}

function renderGoogleCard(status) {
  const connected = Boolean(status.connected);
  googleSetup.classList.toggle("connected", connected);

  if (connected) {
    googleCardTitle.textContent = "Live Google Sheet";
    googleNotConnected.hidden   = true;
    googleConnectedView.hidden  = false;
    googleSyncBadge.hidden      = false;
    googleSyncBadge.textContent = "● Live";
    googleSyncBadge.className   = "sync-badge sync-live";
    if (status.sheet_url && openSheetLink) {
      openSheetLink.href = status.sheet_url;
    }
    if (sheetTitleText) sheetTitleText.textContent = status.sheet_title || "Asteron Triage Sheet";
    if (sheetSyncTime) {
      sheetSyncTime.textContent = status.last_sync
        ? `Last synced ${status.last_sync} · updates after every run`
        : "Updates automatically after each triage run";
    }
  } else {
    googleCardTitle.textContent = "Auto-sync to Google Sheets";
    googleNotConnected.hidden   = false;
    googleConnectedView.hidden  = true;
    googleSyncBadge.hidden      = true;
  }
}

/** Load and display the Apps Script code in the wizard */
async function loadAppsScriptCode() {
  if (!appsScriptCode) return;
  try {
    const res  = await fetch("/api/google/script");
    const data = await res.json();
    appsScriptCode.textContent = data.code || "// Could not load script code.";
  } catch {
    appsScriptCode.textContent = "// Could not load script code.";
  }
}

/** Copy the Apps Script code to clipboard */
async function copyScriptCode() {
  const code = appsScriptCode?.textContent || "";
  if (!code) return;
  try {
    await navigator.clipboard.writeText(code);
    if (copyScriptButton) {
      copyScriptButton.textContent = "Copied!";
      setTimeout(() => { copyScriptButton.innerHTML = `<svg width="14" height="14" viewBox="0 0 20 20" fill="none"><rect x="7" y="7" width="10" height="10" rx="2" stroke="currentColor" stroke-width="1.5"/><path d="M13 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg> Copy`; }, 2000);
    }
    showToast("Script code copied to clipboard", { type: "success", duration: 2500 });
  } catch {
    showToast("Select the code above and copy manually (Cmd/Ctrl+A, Cmd/Ctrl+C)", { type: "default", duration: 4000 });
  }
}

/** Save the Web App URL and connect */
async function saveAppsScriptUrl() {
  const url = appsScriptUrlInput?.value?.trim() || "";
  if (!url) return;
  if (saveUrlButton)  saveUrlButton.disabled = true;
  if (urlSaveError)   urlSaveError.hidden    = true;
  try {
    const res  = await fetch("/api/google/save-url", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ url }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Could not save URL");
    renderGoogleCard(data);
    showToast("✓ Connected! Google Sheet will update automatically after each triage run.", { type: "sheets", duration: 6000 });
    // Immediately do a first sync so the user sees results right away
    await syncGoogleSheet({ silent: true });
  } catch (error) {
    if (urlSaveError) { urlSaveError.textContent = error.message; urlSaveError.hidden = false; }
    showToast(error.message, { type: "error" });
  } finally {
    if (saveUrlButton) saveUrlButton.disabled = false;
  }
}

/** Manually trigger a sync */
async function syncGoogleSheet({ silent = false } = {}) {
  if (manualSyncButton && !silent) {
    manualSyncButton.disabled = true;
    manualSyncButton.innerHTML = `<svg width="13" height="13" viewBox="0 0 20 20" fill="none" class="spin"><circle cx="10" cy="10" r="8" stroke="currentColor" stroke-width="2" stroke-dasharray="20 30"/></svg> Syncing…`;
  }
  if (sheetExportStatus && !silent) sheetExportStatus.textContent = "Syncing…";
  try {
    const res  = await fetch("/api/google/sync", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Sync failed");
    if (sheetSyncTime) sheetSyncTime.textContent = `Last synced ${data.last_sync} · updates after every run`;
    if (openSheetLink && data.sheet_url) openSheetLink.href = data.sheet_url;
    if (sheetExportStatus) sheetExportStatus.textContent = "";
    if (!silent) showToast(`✓ Sheet ${data.action === "created" ? "created" : "updated"} in Google Drive`, { type: "sheets", duration: 3500 });
    return data;
  } catch (error) {
    // Check if this is an Apps Script auth/redirect error and show a human-friendly message
    const isAuthError = error.message && (
      error.message.includes("sign-in") ||
      error.message.includes("Redeploy") ||
      error.message.includes("Who has access")
    );
    const friendlyMsg = isAuthError
      ? "⚠ Apps Script needs redeployment — see instructions below"
      : error.message;

    if (sheetExportStatus) {
      sheetExportStatus.innerHTML = isAuthError
        ? `<strong>Sync failed — Apps Script access error.</strong><br>
           Go to <a href="https://script.google.com" target="_blank" rel="noreferrer">script.google.com</a>
           → your project → <strong>Deploy → New deployment → Web App</strong>
           → set <em>Execute as: Me</em> and <em>Who has access: Anyone</em> → Deploy.
           Paste the new URL above and click Connect again.`
        : error.message;
      sheetExportStatus.className = "status-line status-error";
    }
    if (!silent) showToast(friendlyMsg, { type: "error", duration: isAuthError ? 8000 : 5000 });
  } finally {
    if (manualSyncButton && !silent) {
      manualSyncButton.disabled = false;
      manualSyncButton.innerHTML = `<svg width="13" height="13" viewBox="0 0 20 20" fill="none"><path d="M4 10a6 6 0 0 1 6-6 6 6 0 0 1 4.24 1.76M4 4v4h4M16 10a6 6 0 0 1-6 6 6 6 0 0 1-4.24-1.76M16 16v-4h-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg> Sync now`;
    }
  }
}

/** Disconnect */
async function disconnectGoogle() {
  try {
    await fetch("/api/google/disconnect", { method: "POST" });
    const status = await fetchGoogleStatus();
    renderGoogleCard(status);
    showToast("Disconnected from Google Sheets", { type: "default", duration: 3000 });
  } catch (error) {
    showToast(error.message, { type: "error" });
  }
}

/** Pick up auto-sync result after a triage run */
async function refreshGoogleCardAfterTriage(triageResult) {
  const sheet = triageResult?.google_sheet;
  if (sheet && !sheet.error) {
    if (sheetSyncTime) sheetSyncTime.textContent = `Last synced ${sheet.last_sync} · updates after every run`;
    if (openSheetLink && sheet.sheet_url) openSheetLink.href = sheet.sheet_url;
  } else {
    const status = await fetchGoogleStatus();
    renderGoogleCard(status);
  }
}


// Legacy stubs kept for safety
function updateGoogleSetupUi() {}
function isGoogleConnected()   { return false; }

/* ─── Upload reset ───────────────────────────────────────────── */
function resetUploadSelection() {
  uploadedPosts    = null;
  uploadedFileName = "";
  jsonUpload.value = "";
  activeFileId     = "default";
  document.querySelector('input[name="post-source"][value="default"]').checked = true;
  uploadStatus.textContent = "Default data is ready.";
  renderFileCarousel();
}

/* ─── File carousel ──────────────────────────────────────────── */
function platformsFromPosts(posts) {
  const counts = {};
  (posts || []).forEach((p) => {
    const raw  = (p.platform || p.channel || "Unknown");
    const key  = raw.charAt(0).toUpperCase() + raw.slice(1).toLowerCase();
    counts[key] = (counts[key] || 0) + 1;
  });
  return counts;
}

function renderFileCarousel() {
  const carousel = document.querySelector("#file-carousel");
  if (!carousel) return;

  const cards = fileHistory.map((f) => {
    const isActive = f.id === activeFileId;
    const ext      = f.type === "docx" ? "docx" : f.type === "default" ? "default" : "json";
    const iconSvg  = f.type === "docx"
      ? `<svg width="13" height="13" viewBox="0 0 20 20" fill="none"><path d="M11 2H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V8l-5-6z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M11 2v6h5M8 11h4M8 14h2" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>`
      : f.type === "default"
      ? `<svg width="13" height="13" viewBox="0 0 20 20" fill="none"><path d="M3 5h14M3 10h14M3 15h8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>`
      : `<svg width="13" height="13" viewBox="0 0 20 20" fill="none"><path d="M3 5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5z" stroke="currentColor" stroke-width="1.5"/><path d="M7 8h2M7 11h6M7 14h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>`;
    const topPlatforms = Object.entries(f.platforms || {}).slice(0, 3)
      .map(([p, c]) => `<span class="file-platform-tag">${escapeHtml(p.slice(0, 3))} ${c}</span>`)
      .join("");
    return `<div class="file-card${isActive ? " active" : ""}" data-file-id="${escapeHtml(f.id)}">
      ${isActive ? '<div class="file-active-dot"></div>' : ""}
      <div class="file-card-icon ${ext}">${iconSvg}</div>
      <div class="file-card-name" title="${escapeHtml(f.name)}">${escapeHtml(f.name)}</div>
      <div class="file-card-meta">${number(f.count)} post${f.count !== 1 ? "s" : ""}</div>
      <div class="file-card-platforms">${topPlatforms}</div>
    </div>`;
  }).join("");

  carousel.innerHTML = cards + `<button class="file-card-add" id="carousel-upload-btn" title="Upload JSON or DOCX">
    <svg width="16" height="16" viewBox="0 0 20 20" fill="none"><path d="M10 5v10M5 10h10" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
    Upload
  </button>`;

  carousel.querySelectorAll(".file-card[data-file-id]").forEach((card) => {
    card.addEventListener("click", () => selectFileCard(card.dataset.fileId));
  });
  carousel.querySelector("#carousel-upload-btn")?.addEventListener("click", () => jsonUpload.click());
}

function selectFileCard(fileId) {
  const file = fileHistory.find((f) => f.id === fileId);
  if (!file) return;
  activeFileId = fileId;

  if (fileId === "default") {
    uploadedPosts    = null;
    uploadedFileName = "";
    document.querySelector('input[name="post-source"][value="default"]').checked = true;
    uploadStatus.textContent = "Default data is ready.";
    stateLine.textContent    = `Default dataset selected — 30 posts ready. Press Run triage to begin.`;
  } else {
    uploadedPosts    = file.posts;
    uploadedFileName = file.name;
    document.querySelector('input[name="post-source"][value="upload"]').checked = true;
    uploadStatus.textContent = `${file.name}: ${number(file.count)} posts ready.`;
    stateLine.textContent    = `${file.name} selected — ${number(file.count)} posts ready. Press Run triage to begin.`;
  }
  // Clear the live view when switching sources
  currentResults = [];
  selectedPostId = null;
  renderDashboard(null, 0);
  renderFilters();
  renderRows();
  renderDetail(null);
  renderFileCarousel();
}

function addFileToCarousel(name, type, posts) {
  // Replace any existing entry with the same name (re-upload)
  fileHistory = fileHistory.filter((f) => f.name !== name || f.id === "default");
  const id        = `file_${Date.now()}`;
  const platforms = platformsFromPosts(posts);
  fileHistory.push({ id, name, type, posts, count: posts.length, platforms });
  activeFileId    = id;
  // Sync radio button
  document.querySelector('input[name="post-source"][value="upload"]').checked = true;
  renderFileCarousel();
}

/* ─── Metrics ────────────────────────────────────────────────── */
function setMetrics(summary, filesCount) {
  document.querySelector("#metric-total").textContent       = number(summary?.total);
  document.querySelector("#metric-sprinklr").textContent    = number(summary?.routed_to_sprinklr);
  document.querySelector("#metric-escalations").textContent = number(summary?.escalated);
  document.querySelector("#metric-files").textContent       = number(filesCount);
}

/* ─── Badge helpers ──────────────────────────────────────────── */
function statusPill(status) {
  const cls = status === "Routed to Sprinklr"
    ? "ok"
    : status === "Escalated for human review"
    ? "warn"
    : "review";
  return `<span class="pill ${cls}">${escapeHtml(status || "Waiting")}</span>`;
}

function aiStatus(item) {
  const reviews = Array.isArray(item.ai_reviews) ? item.ai_reviews : [];
  const policy  = item.ai_review_policy || {};
  if (reviews.some((r) => r.ok)) {
    const r = reviews.find((e) => e.ok) || reviews[0];
    return { label: `${providerLabel(r.provider)} reviewed`, cls: "ok" };
  }
  if (reviews.length) return { label: "AI fallback", cls: "warn" };
  if (policy.eligible) return { label: "AI off", cls: "review" };
  return { label: "Rules", cls: "quiet" };
}

function aiBadge(item) {
  const s = aiStatus(item);
  return `<span class="ai-badge ${s.cls}">${escapeHtml(s.label)}</span>`;
}

/* ─── Payload utilities ──────────────────────────────────────── */
function toPayloads(outputs) {
  return (outputs || []).map((item) => ({
    ...(item.payload || {}),
    output_path:   item.payload?.output_path || item.path,
    output_folder: item.folder,
    output_file:   item.file,
  }));
}

function uniqueSorted(values) {
  return [...new Set(values.filter(Boolean))].sort((a, b) => String(a).localeCompare(String(b)));
}

function updateSelectOptions(select, values, allLabel) {
  const previous = select.value;
  select.innerHTML = [`<option value="all">${escapeHtml(allLabel)}</option>`]
    .concat(values.map((v) => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`))
    .join("");
  select.value = values.includes(previous) ? previous : "all";
}

/* ─── Filter & render rows ───────────────────────────────────── */
function renderFilters() {
  updateSelectOptions(platformFilter, uniqueSorted(currentResults.map((i) => i.platform)), "All platforms");
  updateSelectOptions(categoryFilter, uniqueSorted(currentResults.map((i) => i.category)), "All categories");
}

function filteredResults() {
  const status   = statusFilter.value;
  const platform = platformFilter.value;
  const category = categoryFilter.value;
  const query    = searchInput.value.trim().toLowerCase();

  return currentResults.filter((item) => {
    const matchesStatus   = status   === "all" || item.status   === status;
    const matchesPlatform = platform === "all" || item.platform === platform;
    const matchesCategory = category === "all" || item.category === category;
    const haystack = [item.post_id, item.platform, item.category, item.status,
                      item.original_post, item.routing_reason, item.matched_response]
      .join(" ").toLowerCase();
    return matchesStatus && matchesPlatform && matchesCategory && (!query || haystack.includes(query));
  });
}

function renderRows() {
  const rows = filteredResults();
  queueCount.textContent = `${number(rows.length)} visible of ${number(currentResults.length)} decisions.`;

  if (!rows.length) {
    resultsBody.innerHTML = `<tr><td colspan="6" class="empty-cell">No decisions match the current filters.</td></tr>`;
    return;
  }

  resultsBody.innerHTML = rows.map((item) => {
    const selected = item.post_id === selectedPostId ? "selected" : "";
    return `<tr class="${selected}" data-post-id="${escapeHtml(item.post_id)}">
      <td>${escapeHtml(item.post_id)}</td>
      <td>${escapeHtml(item.platform)}</td>
      <td>${escapeHtml(item.category)}</td>
      <td>${statusPill(item.status)}</td>
      <td>${aiBadge(item)}</td>
      <td>${confidence(item.confidence)}</td>
    </tr>`;
  }).join("");
}

/* ─── Detail panel ───────────────────────────────────────────── */
function detailBlock(label, value) {
  return `<div class="detail-block">
    <p class="detail-label">${escapeHtml(label)}</p>
    <p class="detail-value">${escapeHtml(value || "n/a")}</p>
  </div>`;
}

function listBlock(label, values) {
  const items = Array.isArray(values) && values.length ? values : ["n/a"];
  return `<div class="detail-block">
    <p class="detail-label">${escapeHtml(label)}</p>
    <ul class="detail-list">${items.map((v) => `<li>${escapeHtml(v)}</li>`).join("")}</ul>
  </div>`;
}

function toolAuditBlocks(audit) {
  if (!audit) return "";
  const rules  = audit.rules_engine  || {};
  const bank   = audit.response_bank || {};
  const tavily = audit.tavily_context || {};
  const groq   = audit.groq_review   || {};
  const gate   = audit.final_gate    || {};
  return [
    detailBlock("Rules Engine", `${rules.category || "n/a"} · ${confidence(rules.confidence)} · ${(rules.safety_flags || []).join(", ") || "no safety flags"}`),
    detailBlock("Response Bank", bank.pre_approved ? `Approved template · ${bank.owner || "owner n/a"} · ${bank.version || "version n/a"}` : "No approved template used."),
    detailBlock("Tavily Tool",   tavily.used ? `${tavily.source || "source n/a"} · ${tavily.query || "query n/a"}` : "Not needed for this decision."),
    detailBlock("Groq Tool",     groq.used
      ? `${groq.ok ? "Review completed" : "Rules fallback used"} · ${groq.model || "model n/a"} · ${groq.verdict || "verdict n/a"}`
      : "Not needed for this decision."),
    detailBlock("Final Gate", `${gate.status || "n/a"} · ${gate.reason || "reason n/a"}`),
    detailBlock("Next Action", gate.next_action || "n/a"),
  ].join("");
}

function linksBlock(label, links) {
  const entries = Object.entries(links || {});
  if (!entries.length) return detailBlock(label, "n/a");
  return `<div class="detail-block">
    <p class="detail-label">${escapeHtml(label)}</p>
    <div class="resource-grid">
      ${entries.map(([name, url]) => `<a href="${escapeHtml(url)}" target="_blank" rel="noreferrer">${escapeHtml(name.replaceAll("_", " "))}</a>`).join("")}
    </div>
  </div>`;
}

function assuranceBlocks(assurance) {
  if (!assurance) return "";
  const reviewLabel = String(assurance.model_review || "not_required").replaceAll("_", " ");
  return [
    detailBlock("Agent Assurance",   `${assurance.risk_level || "n/a"} risk · model review ${reviewLabel}`),
    detailBlock("Automation Allowed", assurance.automation_allowed ? "Yes" : "No"),
    listBlock("Safeguards", assurance.safeguards),
  ].join("");
}

function tavilyReasoningBlock(reviews) {
  if (!Array.isArray(reviews) || !reviews.length) return "";
  const context = reviews.find((r) => r.tavily_context)?.tavily_context;
  if (!context || !context.enabled) return "";
  const sources = (context.results || []).map((s) => `${s.title}: ${s.url}`);
  return [
    detailBlock("Tavily In AI Reasoning",    `${context.source || "local"} · ${context.query || "n/a"}`),
    detailBlock("Tavily Context Used By Groq", context.answer || "No Tavily answer recorded."),
    listBlock("Tavily Reasoning Sources",    sources),
  ].join("");
}

function detailSection(title, body, open = false) {
  if (!body) return "";
  return `<details class="detail-section" ${open ? "open" : ""}>
    <summary>${escapeHtml(title)}</summary>
    <div class="detail-section-body">${body}</div>
  </details>`;
}

function escalationAdviceBlocks(advice) {
  if (!advice) return "";
  const company = advice.company_context || {};
  const intel   = advice.background_intel || {};
  const sourceLinks = (intel.results || []).slice(0, 2).map((s) => `${s.title}: ${s.url}`);
  return [
    detailBlock("Escalation Priority", `${advice.priority} · ${advice.escalation_type}`),
    listBlock("Assigned Teams",    advice.assigned_teams),
    listBlock("Suggested Actions", advice.suggested_actions),
    detailBlock("Suggested Human-Review Response", advice.suggested_reviewer_response),
    detailBlock("Fictional Company Context",
      `${company.company_name || "Asteron BioTherapeutics"} · ${company.product || "OncoRelief"} · ${company.disease_area || "Lung Cancer"}`),
    listBlock("Fictional Clinical Results", company.clinical_results_summary),
    linksBlock("Reviewer Resources",        company.resources),
    detailBlock("Tavily Background Context", intel.answer || "No background context loaded."),
    listBlock("Tavily Sources",             sourceLinks),
    detailBlock("Compliance Note",          advice.disclaimer),
  ].join("");
}

function renderDetail(item) {
  if (!item) {
    document.querySelector("#detail-status").outerHTML =
      `<span id="detail-status" class="pill review">Waiting</span>`;
    detailContent.innerHTML = `<p class="detail-empty">Select a row to inspect routing rationale and the matched response.</p>`;
    return;
  }

  const rationale = Array.isArray(item.classification_rationale)
    ? item.classification_rationale.join(" ")
    : item.classification_rationale;

  const aiNotes = Array.isArray(item.ai_reviews) && item.ai_reviews.length
    ? item.ai_reviews.map((r) =>
        `${providerLabel(r.provider)} ${r.role}: ${r.category} (${confidence(r.confidence)}) · ${r.ok ? "review completed" : "rules fallback used"}`
      ).join("; ")
    : "No AI review used.";

  const aiPolicy = item.ai_review_policy
    ? `${item.ai_review_policy.mode} · ${item.ai_review_policy.reason}`
    : "No AI review policy recorded.";

  const flags = Array.isArray(item.safety_flags) && item.safety_flags.length
    ? item.safety_flags.join(", ")
    : "None";

  document.querySelector("#detail-status").outerHTML =
    statusPill(item.status).replace("<span", '<span id="detail-status"');

  const decisionSummary = [
    detailBlock("Original Post",              item.original_post),
    detailBlock("Matched Response",           item.matched_response || "Escalated before response matching."),
    detailBlock("Response Personalization",   item.response_personalization?.note || "No response was generated for this decision."),
    detailBlock("Routing Reason",             item.routing_reason),
    detailBlock("Next Action",                item.reviewer_next_action),
  ].join("");

  const classificationDetails = [
    detailBlock("Safety Flags",               flags),
    detailBlock("Classification Rationale",   rationale),
    assuranceBlocks(item.agent_assurance),
  ].join("");

  const modelDetails = [
    detailBlock("AI Use Policy", aiPolicy),
    detailBlock("AI Review",     aiNotes),
    tavilyReasoningBlock(item.ai_reviews),
  ].join("");

  detailContent.innerHTML = [
    detailSection("Decision Summary",   decisionSummary,   true),
    detailSection("Why This Decision",  classificationDetails, true),
    detailSection("Groq & Tavily Review", modelDetails,    Boolean(item.ai_reviews?.length)),
    detailSection("Internal Tool Audit",  toolAuditBlocks(item.agent_tool_audit), false),
    detailSection("Escalation Playbook",  escalationAdviceBlocks(item.escalation_advice), false),
    detailSection("Technical Audit",
      detailBlock("Local Audit Record", "Saved locally for the developer demo. Hidden from the reviewer Sheet export."),
      false),
  ].join("");
}

/* ─── Dashboard renders ──────────────────────────────────────── */
function renderFolderSummary(summary) {
  const destinations = {
    X: 0, Facebook: 0, Instagram: 0, Reddit: 0, Escalations: 0,
    ...(summary?.by_destination || {}),
  };
  folderSummary.innerHTML = Object.entries(destinations).map(([folder, count]) => `
    <div class="folder-chip">
      <span>${escapeHtml(folder)}</span>
      <strong>${number(count)}</strong>
    </div>`).join("");
}

function renderCategoryBars(summary) {
  const categories = Object.entries(summary?.by_category || {}).sort((a, b) => b[1] - a[1]);
  if (!categories.length) {
    categorySummary.innerHTML = `<p class="detail-value">No category decisions yet.</p>`;
    return;
  }
  const max = Math.max(...categories.map(([, c]) => c), 1);
  categorySummary.innerHTML = categories.map(([category, count]) => {
    const width = Math.max(6, Math.round((count / max) * 100));
    return `<div class="bar-row">
      <div class="bar-meta"><span>${escapeHtml(category)}</span><strong>${number(count)}</strong></div>
      <div class="bar-track"><div class="bar-fill" style="width:${width}%"></div></div>
    </div>`;
  }).join("");
}

function renderEscalationMix(summary) {
  const types = Object.entries(summary?.escalation_types || {}).sort((a, b) => b[1] - a[1]);
  if (!types.length) {
    escalationSummary.innerHTML = `<p class="detail-value">No escalations in this run.</p>`;
    return;
  }
  const max = Math.max(...types.map(([, c]) => c), 1);
  escalationSummary.innerHTML = types.map(([label, count]) => {
    const width = Math.max(6, Math.round((count / max) * 100));
    return `<div class="bar-row">
      <div class="bar-meta"><span>${escapeHtml(label)}</span><strong>${number(count)}</strong></div>
      <div class="bar-track"><div class="bar-fill danger-fill" style="width:${width}%"></div></div>
    </div>`;
  }).join("");
}

function renderResponseBank(bank) {
  const entries = Object.entries(bank || {}).sort(([a], [b]) => a.localeCompare(b));
  if (!entries.length) {
    responseBankList.innerHTML = `<p class="detail-value">Approved responses have not loaded yet.</p>`;
    return;
  }
  responseBankList.innerHTML = entries.map(([category, template]) => {
    const approved = template.pre_approved ? "Pre-approved" : "Review required";
    return `<article class="response-template">
      <div class="template-meta">
        <strong>${escapeHtml(category.replaceAll("_", " "))}</strong>
        <span>${escapeHtml(approved)} · ${escapeHtml(template.owner || "n/a")} · ${escapeHtml(template.version || "n/a")}</span>
      </div>
      <p>${escapeHtml(template.response || "No response text available.")}</p>
    </article>`;
  }).join("");
}

function renderKeyStatus(data) {
  const entries = Object.entries(data || {});
  if (!entries.length) {
    keyStatus.innerHTML = `<p class="detail-value">No integration data loaded.</p>`;
    return;
  }
  keyStatus.innerHTML = entries.map(([name, config]) => {
    const enabled      = Boolean(config.configured);
    const displayName  = name === "google_drive" ? "Drive Queue" : name.toUpperCase();
    return `<div class="key-item">
      <div>
        <p class="key-name">${escapeHtml(displayName)}</p>
        <p class="key-role">${escapeHtml(config.role)} · ${escapeHtml(config.model)}</p>
        ${config.url
          ? `<a class="key-link" href="${escapeHtml(config.url)}" target="_blank" rel="noreferrer">${escapeHtml(config.title || "Open review queue")}</a>`
          : ""}
      </div>
      <span class="status-dot ${enabled ? "on" : "off"}">${enabled ? "Ready" : "Not set"}</span>
    </div>`;
  }).join("");
}

function topEntry(source) {
  const entries = Object.entries(source || {}).sort((a, b) => b[1] - a[1]);
  return entries.length ? `${entries[0][0]} (${number(entries[0][1])})` : "n/a";
}

function renderAnalytics(summary) {
  const safetyCount    = Object.values(summary?.safety_flags || {}).reduce((t, v) => t + v, 0);
  const aiReview       = summary?.ai_review || {};
  const aiSuccessRate  = aiReview.attempted
    ? Math.round((aiReview.successful / aiReview.attempted) * 100)
    : 0;
  const rows = [
    ["Automation rate",    `${summary?.automation_rate  ?? 0}%`],
    ["Escalation rate",    `${summary?.escalation_rate  ?? 0}%`],
    ["Average confidence", `${summary?.average_confidence ?? 0}%`],
    ["Top category",        summary?.top_category || "n/a"],
    ["Top platform",        topEntry(summary?.by_platform)],
    ["Safety flags",        number(safetyCount)],
    ["Groq reviewed",       `${number(aiReview.successful)} / ${number(aiReview.attempted)}`],
    ["Groq success",        `${aiSuccessRate}%`],
  ];
  analyticsSummary.innerHTML = rows.map(([label, value]) => `
    <div class="analytics-item">
      <span>${escapeHtml(label)}</span>
      <strong>${escapeHtml(value)}</strong>
    </div>`).join("");
}

function renderIntel(data) {
  const sources = (data.results || []).slice(0, 4);
  const sourceMarkup = sources.length
    ? sources.map((s) => `<div class="intel-source">
        <a href="${escapeHtml(s.url)}" target="_blank" rel="noreferrer">${escapeHtml(s.title)}</a>
        <p>${escapeHtml(s.content)}</p>
      </div>`).join("")
    : `<p>No external sources returned.</p>`;
  intelContent.innerHTML = `
    <p class="intel-answer">${escapeHtml(data.answer)}</p>
    ${sourceMarkup}`;
}

function renderAgentQuality(summary) {
  const aiReview = summary?.ai_review || {};
  const groq     = integrations.groq          || {};
  const tavily   = integrations.tavily        || {};
  const drive    = integrations.google_drive  || {};
  const safetyCount = Object.values(summary?.safety_flags || {}).reduce((t, v) => t + v, 0);
  const tavilyReviewCount = currentResults.reduce((total, item) => {
    const reviews = Array.isArray(item.ai_reviews) ? item.ai_reviews : [];
    return total + reviews.filter((r) => (r.tavily_context || {}).enabled).length;
  }, 0);

  const rows = [
    {
      title: "Safety-first rules",
      value: `${number(safetyCount)} flags caught`,
      note:  "Adverse events and high-risk claims escalate before response matching.",
      ready: true,
    },
    {
      title: "Groq review",
      value: groq.configured ? `${number(groq.keys_configured || 1)} keys ready` : "Not configured",
      note:  groq.configured
        ? `${number(aiReview.successful || 0)} risky-post reviews passed. Key fallback available.`
        : "Add a Groq key to enable model review.",
      ready: Boolean(groq.configured && aiReview.failed === 0),
    },
    {
      title: "Tavily context",
      value: tavily.configured ? `${number(tavilyReviewCount)} reviews` : "Not configured",
      note:  "Groq prompts include Tavily policy context from generic risk queries.",
      ready: Boolean(tavily.configured),
    },
    {
      title: "Drive handoff",
      value: "Apps Script sync",
      note:  "Use the Google Sheets wizard once, then every triage run updates the reviewer Sheet automatically.",
      ready: true,
      url:   drive.url,
    },
  ];

  agentQuality.innerHTML = rows.map((row) => `
    <div class="quality-item">
      <span class="quality-dot ${row.ready ? "ready" : "needs"}"></span>
      <div>
        <p class="quality-title">${escapeHtml(row.title)}</p>
        <p class="quality-value">${escapeHtml(row.value)}</p>
        <p class="quality-note">${escapeHtml(row.note)}</p>
        ${row.url ? `<a href="${escapeHtml(row.url)}" target="_blank" rel="noreferrer">Open Drive queue</a>` : ""}
      </div>
    </div>`).join("");
}

function renderRunStatus(summary) {
  const aiReview = summary?.ai_review || {};
  const items = [
    ["Safe queue",         number(summary?.routed_to_sprinklr)],
    ["Escalated",          number(summary?.escalated)],
    ["Groq reviews passed", `${number(aiReview.successful || 0)}/${number(aiReview.attempted || 0)}`],
  ];
  agentRunStatus.innerHTML = items.map(([label, value]) => `
    <div class="health-item">
      <span>${escapeHtml(label)}</span>
      <strong>${escapeHtml(value)}</strong>
    </div>`).join("");
}

function renderDashboard(summary, filesCount) {
  currentSummary = summary;
  setMetrics(summary, filesCount);
  renderFolderSummary(summary);
  renderCategoryBars(summary);
  renderResponseBank(responseBank);
  renderAnalytics(summary);
  renderEscalationMix(summary);
  renderKeyStatus(integrations);
  renderAgentQuality(summary);
  renderRunStatus(summary);
}

/* ─── API calls ──────────────────────────────────────────────── */
async function loadState() {
  const [stateRes, googleStatus] = await Promise.all([
    fetch("/api/state"),
    fetchGoogleStatus(),
  ]);
  const data = await stateRes.json();
  if (!stateRes.ok) throw new Error(data.error || "Could not load state");

  currentResults = toPayloads(data.outputs);
  apiEndpoints   = data.api_endpoints || [];
  integrations   = data.integrations  || {};
  responseBank   = data.response_bank || {};
  selectedPostId = currentResults[0]?.post_id || null;

  stateLine.textContent = `${number(data.post_count)} synthetic posts ready. ${number(data.responses.length)} approved response categories loaded.`;
  renderGoogleCard(googleStatus);
  renderDashboard(data.summary, data.outputs.length);
  renderFilters();
  renderRows();
  renderDetail(currentResults[0]);
}

async function runTriage() {
  runButton.disabled       = true;
  resetButton.disabled     = true;
  fullResetButton.disabled = true;
  runButton.textContent    = "Running…";
  stateLine.textContent    = "Processing queue…";

  // Always wipe live view before populating with fresh results
  currentResults = [];
  selectedPostId = null;
  renderDashboard(null, 0);
  renderFilters();
  renderRows();
  renderDetail(null);

  try {
    const limit  = limitInput.value ? Number(limitInput.value) : null;
    const source = selectedSource();
    if (source === "upload" && !uploadedPosts) {
      throw new Error("Upload a JSON file or switch back to the default JSON source.");
    }
    const endpoint = source === "upload" ? "/api/process-upload" : "/api/process";
    // Always reset output folders before each run so live view only shows current results
    const payload  = { limit, use_ai: useAi.checked, reset_output: true };
    if (source === "upload") payload.posts = uploadedPosts;

    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Processing failed");

    currentResults = data.results || [];
    selectedPostId = currentResults[0]?.post_id || null;
    const sourceLabel = source === "upload" ? uploadedFileName || "uploaded JSON" : "default JSON";
    stateLine.textContent = `Run complete from ${sourceLabel}. ${number(data.summary.routed_to_sprinklr)} routed, ${number(data.summary.escalated)} escalated.`;

    renderDashboard(data.summary, currentResults.length);
    renderFilters();
    renderRows();
    renderDetail(currentResults[0]);
    await refreshGoogleCardAfterTriage(data);

    const sheetNote = data.google_sheet && !data.google_sheet.error
      ? " · Sheet synced ✓"
      : "";
    showToast(`✓ Triage complete — ${number(data.summary.routed_to_sprinklr)} routed, ${number(data.summary.escalated)} escalated${sheetNote}`, { type: "success", duration: 4000 });
  } catch (error) {
    stateLine.textContent = error.message;
    showToast(error.message, { type: "error" });
  } finally {
    runButton.disabled       = false;
    resetButton.disabled     = false;
    fullResetButton.disabled = false;
    runButton.innerHTML      = `<svg width="15" height="15" viewBox="0 0 20 20" fill="none"><path d="M6 4l10 6-10 6V4z" fill="currentColor"/></svg> Run triage`;
  }
}

async function refreshIntel() {
  intelButton.disabled     = true;
  intelButton.textContent  = "Loading…";
  intelContent.innerHTML   = `<p>Fetching policy context from Tavily…</p>`;
  try {
    const response = await fetch("/api/intel", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ max_results: 4 }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Intel request failed");
    renderIntel(data);
  } catch (error) {
    intelContent.innerHTML = `<p>${escapeHtml(error.message)}</p>`;
  } finally {
    intelButton.disabled    = false;
    intelButton.innerHTML   = `<svg width="13" height="13" viewBox="0 0 20 20" fill="none"><path d="M17 10A7 7 0 1 1 3 10a7 7 0 0 1 14 0zM10 7v3l2 2" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg> Refresh`;
  }
}

async function clearOutputs() {
  runButton.disabled        = true;
  resetButton.disabled      = true;
  fullResetButton.disabled  = true;
  resetButton.textContent   = "Clearing…";
  try {
    const response = await fetch("/api/reset", { method: "POST" });
    const data     = await response.json();
    if (!response.ok) throw new Error(data.error || "Reset failed");

    currentResults  = [];
    currentSummary  = null;
    apiEndpoints    = data.api_endpoints || apiEndpoints;
    integrations    = data.integrations  || integrations;
    selectedPostId  = null;
    stateLine.textContent = "Output folders cleared. Ready for a fresh run.";
    // Pass null summary so all metric cards show 0
    renderDashboard(null, 0);
    renderFilters();
    renderRows();
    renderDetail(null);
    showToast("Output folders cleared", { type: "default", duration: 2500 });
  } catch (error) {
    stateLine.textContent = error.message;
  } finally {
    runButton.disabled       = false;
    resetButton.disabled     = false;
    fullResetButton.disabled = false;
    resetButton.textContent  = "Clear outputs";
  }
}

/* ─── Legacy clipboard export (kept for Copy Sheet button) ──── */
async function copyQueueOnly() {
  if (!copySheetButton) return;
  copySheetButton.disabled = true;
  try {
    const response = await fetch("/api/export/reviewer.tsv");
    const text     = await response.text();
    if (!response.ok) throw new Error("Could not prepare reviewer queue.");
    if (sheetCopyBuffer) { sheetCopyBuffer.value = text; }
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      if (sheetCopyBuffer) { sheetCopyBuffer.hidden = false; sheetCopyBuffer.focus(); sheetCopyBuffer.select(); document.execCommand("copy"); }
    }
    const rows = text.split("\n").filter(Boolean).length;
    showToast(`${number(rows - 1)} decisions copied to clipboard`, { type: "success", duration: 3000 });
  } catch (error) {
    showToast(error.message, { type: "error" });
  } finally {
    copySheetButton.disabled = false;
  }
}

async function disconnectResetAndReturn() {
  runButton.disabled          = true;
  resetButton.disabled        = true;
  fullResetButton.disabled    = true;
  fullResetButton.textContent = "Resetting…";
  try {
    const response = await fetch("/api/reset", { method: "POST" });
    const data     = await response.json();
    if (!response.ok) throw new Error(data.error || "Reset failed");

    currentResults  = [];
    currentSummary  = null;   // null → all metric cards show 0
    selectedPostId  = null;
    await fetch("/api/google/disconnect", { method: "POST" }).catch(() => {});
    localStorage.removeItem("triage_google_connected");
    localStorage.removeItem("triage_user");
    googleAccessToken = "";
    helpConversation  = [];
    resetUploadSelection();   // also resets carousel to default
    helpPanel.hidden       = true;
    helpMessages.innerHTML = "";
    // Pass null summary so every metric card renders 0
    renderDashboard(null, 0);
    renderFilters();
    renderRows();
    renderDetail(null);
    updateAuthUi();
  } catch (error) {
    stateLine.textContent = error.message;
  } finally {
    runButton.disabled          = false;
    resetButton.disabled        = false;
    fullResetButton.disabled    = false;
    fullResetButton.textContent = "Disconnect, reset & return";
  }
}

/* ─── Help chatbot ───────────────────────────────────────────── */
function findPostFromQuestion(question) {
  const lower    = question.toLowerCase();
  const explicit = currentResults.find((i) => lower.includes(String(i.post_id || "").toLowerCase()));
  if (explicit) return explicit;
  return currentResults.find((i) => i.post_id === selectedPostId) || currentResults[0] || null;
}

function responseForPost(item) {
  if (!item) return "Select a decision first, or ask about a specific post ID.";
  if (item.status === "Routed to Sprinklr") {
    return `Use the approved response for ${item.post_id}: "${item.matched_response}"`;
  }
  return `Do not auto-publish. Suggested reviewer response for ${item.post_id}: "${
    item.escalation_advice?.suggested_reviewer_response || "Route this to human review before responding."
  }"`;
}

function explainPost(item) {
  if (!item) return "I do not see a selected post yet. Click a row in the Decision Queue or ask about a post ID.";
  const flags    = item.safety_flags?.length ? item.safety_flags.join(", ") : "none";
  const groq     = (item.ai_reviews || []).find((r) => r.provider === "groq");
  const groqText = groq
    ? ` Groq reviewed it as ${groq.category} with ${confidence(groq.confidence)} confidence.`
    : " Groq was not needed for this low-risk decision.";
  const tavilyText = groq?.tavily_context?.enabled
    ? " Tavily policy context was included in the Groq review."
    : "";
  return `${item.post_id} was classified as ${item.category} and marked "${item.status}". Reason: ${item.routing_reason}. Safety flags: ${flags}.${groqText}${tavilyText}`;
}

function moreAboutPost(item) {
  if (!item) return "Pick a post first and I can explain its risk, response, tools, and next action.";
  const audit = item.agent_tool_audit || {};
  const gate  = audit.final_gate      || {};
  return [
    explainPost(item),
    `Next action: ${item.reviewer_next_action || gate.next_action || "n/a"}`,
    `Response bank: ${audit.response_bank?.pre_approved ? "approved template matched" : "no approved response used"}.`,
    `Tavily: ${audit.tavily_context?.used ? audit.tavily_context.query : "not required"}.`,
  ].join(" ");
}

function answerHelp(question) {
  const text  = question.trim();
  const lower = text.toLowerCase();
  const item  = findPostFromQuestion(text);

  if (!text) return "Ask me about a post ID, why a post was routed, what to say, Groq, Tavily, or the Drive queue.";

  if (lower.includes("/users/") || lower.includes(".json") || lower.includes("file path") || lower.includes("output file")) {
    return "That path is a local JSON audit file on this computer. It stores one processed decision, including the original post, category, matched response, routing reason, Groq/Tavily review notes when used, and the final destination folder.";
  }
  if (lower.includes("approved") || lower.includes("template") || lower.includes("pre-approved")) {
    return "Approved Answers lists the response bank. Routed posts can use those templates. Escalated posts get suggested reviewer copy, but a human still has to approve it before public use.";
  }
  if (lower.includes("groq")) {
    const ai = currentSummary?.ai_review || {};
    return `Groq reviews passed ${number(ai.successful || 0)} of ${number(ai.attempted || 0)} means Groq successfully reviewed risky posts. It does not mean the posts are approved. Escalated posts still require human review.`;
  }
  if (lower.includes("tavily")) {
    return "Tavily supplies policy and compliance context for risky-post reasoning. The app uses generic category/safety queries, not raw post text, and Groq receives that context for eligible reviews.";
  }
  if (lower.includes("google") || lower.includes("drive") || lower.includes("sprinklr")) {
    return "Use the Google Sheets card once: copy the Apps Script, deploy it at script.google.com as a Web App, then paste the Web App URL back here. After that, Run triage automatically writes the reviewer tabs to a Sheet in that Google account. No Google Cloud or OAuth client ID is needed.";
  }
  if (lower.includes("what can i say") || lower.includes("respond") || lower.includes("response")) {
    return responseForPost(item);
  }
  if (lower.includes("tell me more") || lower.includes("more info") || lower.includes("detail")) {
    return moreAboutPost(item);
  }
  if (lower.includes("why") || lower.includes("route") || lower.includes("routed") || lower.includes("post")) {
    return explainPost(item);
  }
  return `I can help with that. For the selected post: ${explainPost(item)} You can also ask "what can I say?" or "tell me more about ${item?.post_id || "this post"}".`;
}

function addHelpMessage(role, text) {
  const node       = document.createElement("div");
  node.className   = `help-message ${role}`;
  node.textContent = text;
  helpMessages.appendChild(node);
  helpMessages.scrollTop = helpMessages.scrollHeight;
  return node;
}

async function askHelp(question) {
  addHelpMessage("user", question);
  helpConversation.push({ role: "user", content: question });
  const pending = addHelpMessage("bot", "Thinking with the current queue context…");
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: helpConversation, selected_post_id: selectedPostId }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Help GPT failed.");
    pending.textContent = data.answer;
    helpConversation.push({ role: "assistant", content: data.answer });
    helpConversation = helpConversation.slice(-12);
  } catch (error) {
    const fallback = answerHelp(question);
    pending.textContent = fallback;
    helpConversation.push({ role: "assistant", content: fallback });
  }
  helpMessages.scrollTop = helpMessages.scrollHeight;
}

/* ─── Event listeners ────────────────────────────────────────── */
resultsBody.addEventListener("click", (event) => {
  const row = event.target.closest("tr[data-post-id]");
  if (!row) return;
  selectedPostId = row.dataset.postId;
  const item = currentResults.find((r) => r.post_id === selectedPostId);
  renderRows();
  renderDetail(item);
});

[statusFilter, platformFilter, categoryFilter].forEach((el) => {
  el.addEventListener("change", renderRows);
});

searchInput.addEventListener("input", renderRows);
runButton.addEventListener("click", runTriage);
resetButton.addEventListener("click", clearOutputs);
intelButton.addEventListener("click", refreshIntel);

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const username   = loginUsername.value.trim();
  const accessCode = loginAccessCode.value;
  if (username === AUTH_USER && accessCode === AUTH_ACCESS_CODE) {
    localStorage.setItem("triage_user", AUTH_USER);
    loginError.textContent = "";
    updateAuthUi();
    // Always reset outputs server-side so the dashboard starts completely empty
    try { await fetch("/api/reset", { method: "POST" }); } catch {}
    currentResults = [];
    currentSummary = null;
    selectedPostId = null;
    renderDashboard(null, 0);
    renderFilters();
    renderRows();
    renderDetail(null);
    renderFileCarousel();
    loadState().catch((error) => { stateLine.textContent = error.message; });
    return;
  }
  loginError.textContent = "Incorrect username or access code. Try: testing / testing101";
});

signOutButton.addEventListener("click", () => {
  localStorage.removeItem("triage_user");
  googleAccessToken = "";
  helpConversation  = [];
  helpPanel.hidden  = true;
  updateAuthUi();
});

if (copyScriptButton)       copyScriptButton.addEventListener("click", copyScriptCode);
if (saveUrlButton)          saveUrlButton.addEventListener("click", saveAppsScriptUrl);
if (appsScriptUrlInput)     appsScriptUrlInput.addEventListener("keydown", (e) => { if (e.key === "Enter") saveAppsScriptUrl(); });
if (manualSyncButton)         manualSyncButton.addEventListener("click", () => syncGoogleSheet());
if (disconnectGoogleButton)   disconnectGoogleButton.addEventListener("click", disconnectGoogle);
if (copySheetButton)        copySheetButton.addEventListener("click", copyQueueOnly);

fullResetButton.addEventListener("click", disconnectResetAndReturn);

// Radio buttons are now driven by the carousel; this listener is a no-op safety guard
document.querySelectorAll('input[name="post-source"]').forEach((input) => {
  input.addEventListener("change", () => {}); // carousel handles source switching
});

jsonUpload.addEventListener("change", async () => {
  const file = jsonUpload.files?.[0];
  if (!file) return;
  uploadStatus.textContent = `Reading ${file.name}…`;
  try {
    let posts;
    const isDocx = file.name.toLowerCase().endsWith(".docx");
    if (isDocx) {
      posts = await parseDocxFile(file);
    } else {
      const raw    = await file.text();
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) throw new Error("JSON must be an array of posts.");
      posts = parsed;
    }

    uploadedPosts    = posts;
    uploadedFileName = file.name;
    uploadStatus.textContent = `${file.name}: ${number(posts.length)} post${posts.length !== 1 ? "s" : ""} ready.`;
    stateLine.textContent    = `${file.name} loaded — ${number(posts.length)} posts ready. Press Run triage to begin.`;

    // Add to carousel (auto-selects and clears live view)
    addFileToCarousel(file.name, isDocx ? "docx" : "json", posts);

    // Clear live view for fresh start
    currentResults = [];
    selectedPostId = null;
    renderDashboard(null, 0);
    renderFilters();
    renderRows();
    renderDetail(null);

    showToast(`${number(posts.length)} posts loaded from ${file.name}`, { type: "success", duration: 3000 });
  } catch (error) {
    uploadedPosts    = null;
    uploadedFileName = "";
    uploadStatus.textContent = `Error: ${error.message}`;
    showToast(`Upload error: ${error.message}`, { type: "error" });
  }
});

/** Parse a DOCX file into an array of post objects using mammoth.js */
async function parseDocxFile(file) {
  await window._loadMammoth();
  const arrayBuffer = await file.arrayBuffer();
  const result = await mammoth.convertToHtml({ arrayBuffer });
  const html = result.value;

  // Try to extract a table first (best format: header row + data rows)
  const parser = new DOMParser();
  const doc    = parser.parseFromString(html, "text/html");
  const tables = doc.querySelectorAll("table");

  if (tables.length > 0) {
    const table   = tables[0];
    const rows    = Array.from(table.querySelectorAll("tr"));
    if (rows.length < 2) throw new Error("DOCX table must have a header row and at least one data row.");
    const headers = Array.from(rows[0].querySelectorAll("th,td")).map(td => td.textContent.trim().toLowerCase().replace(/\s+/g, "_"));
    const posts   = rows.slice(1).map((tr, i) => {
      const cells = Array.from(tr.querySelectorAll("td")).map(td => td.textContent.trim());
      const post  = { post_id: `docx_${i + 1}` };
      headers.forEach((h, ci) => { if (h) post[h] = cells[ci] || ""; });
      // Normalise common column names
      if (!post.text && post.content)        post.text = post.content;
      if (!post.text && post.post)           post.text = post.post;
      if (!post.text && post.message)        post.text = post.message;
      if (!post.platform && post.channel)    post.platform = post.channel;
      if (!post.text) post.text = Object.values(post).find(v => typeof v === "string" && v.length > 20) || "";
      return post;
    }).filter(p => p.text || Object.keys(p).length > 1);
    if (posts.length === 0) throw new Error("No data rows found in DOCX table.");
    return posts;
  }

  // Fall back: treat each non-empty paragraph as a separate post
  const paragraphs = Array.from(doc.querySelectorAll("p"))
    .map(p => p.textContent.trim())
    .filter(t => t.length > 10);
  if (paragraphs.length === 0) throw new Error("No readable content found in the DOCX file.");
  return paragraphs.map((text, i) => ({
    post_id:  `docx_${i + 1}`,
    text,
    platform: "Unknown",
  }));
}

helpToggle.addEventListener("click", () => {
  helpPanel.hidden = false;
  if (!helpMessages.children.length) {
    const welcome =
      "Hi. Ask me why a post was routed, what response to use, what Groq reviewed, or how to export to Google Sheets. I remember follow-up questions in this chat.";
    addHelpMessage("bot", welcome);
    helpConversation.push({ role: "assistant", content: welcome });
  }
  helpInput.focus();
});

helpClose.addEventListener("click", () => { helpPanel.hidden = true; });

helpForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = helpInput.value.trim();
  if (!question) return;
  helpInput.value = "";
  void askHelp(question);
});

document.querySelectorAll(".help-prompts button").forEach((button) => {
  button.addEventListener("click", () => {
    void askHelp(button.dataset.prompt || button.textContent);
  });
});

/* ─── Init ───────────────────────────────────────────────────── */
updateAuthUi();
renderFileCarousel();                   // always render carousel on page load
loadAppsScriptCode();                   // load script code in background so wizard is ready
if (isSignedIn()) {
  loadState().catch((error) => { stateLine.textContent = error.message; });
}
