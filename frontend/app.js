"use strict";

const $ = (id) => document.getElementById(id);
const apiBase = (window.BRIEFREADY_API_BASE || "").replace(/\/$/, "");
const workspaceStore = (() => {
  try {
    // Remove the earlier automatic-save preview key: saving is opt-in in this version.
    window.localStorage.removeItem("briefready.workspace.v1");
    return globalThis.BriefReadyStore?.create(window.localStorage, "briefready.workspace.optin.v1") || null;
  } catch (_) { return null; }
})();
const state = { response: null, reviewed: {}, evidence: {}, reviewedAt: {}, tab: "all", busy: false, localSaveEnabled: false,
  editing: null, sample: false, savedDraft: null, lastRequest: null };
const groups = ["confirmed", "unclear", "missing"];
const groupNames = { confirmed: "Confirmed", unclear: "Unclear", missing: "Missing" };
let toastTimer;
let persistTimer;
function persistWorkspace() {
  if (!state.localSaveEnabled) {
    $("workspace-save-status").textContent = "Not saved";
    $("workspace-save-status").title = "BriefReady does not store client text unless you choose Save on this device.";
    return false;
  }
  const snapshot = {
    localSaveEnabled: true,
    clientText: $("client-text").value, projectType: $("project-type").value,
    replyText: $("reply-text").value, response: state.response,
    reviewed: state.reviewed, evidence: state.evidence, reviewedAt: state.reviewedAt,
    tab: state.tab, sample: state.sample, savedDraft: state.savedDraft, lastRequest: state.lastRequest,
  };
  const saved = !!workspaceStore?.save(snapshot);
  $("workspace-save-status").textContent = saved ? "Saved locally" : "Storage unavailable";
  $("workspace-save-status").title = saved
    ? "Your current brief is stored in this browser on this device."
    : "Browser storage is unavailable. Keep this tab open to avoid losing your work.";
  return saved;
}
function schedulePersist() {
  clearTimeout(persistTimer);
  persistTimer = setTimeout(persistWorkspace, 250);
}
function restoreWorkspace() {
  const saved = workspaceStore?.load();
  if (!saved || typeof saved !== "object" || saved.localSaveEnabled !== true) return false;
  state.localSaveEnabled = true;
  $("local-save-toggle").textContent = "Stop saving";
  $("local-save-toggle").setAttribute("aria-pressed", "true");
  $("client-text").value = typeof saved.clientText === "string" ? saved.clientText : "";
  $("project-type").value = ["web", "mobile", "branding"].includes(saved.projectType) ? saved.projectType : "web";
  $("reply-text").value = typeof saved.replyText === "string" ? saved.replyText : "";
  try { state.response = saved.response ? validateAnalysisResponse(saved.response) : null; }
  catch (_) { state.response = null; }
  state.reviewed = saved.reviewed && typeof saved.reviewed === "object" ? saved.reviewed : {};
  state.evidence = saved.evidence && typeof saved.evidence === "object" ? saved.evidence : {};
  state.reviewedAt = saved.reviewedAt && typeof saved.reviewedAt === "object" ? saved.reviewedAt : {};
  state.tab = ["all", ...groups].includes(saved.tab) ? saved.tab : "all";
  state.sample = saved.sample === true;
  const draft = saved.savedDraft && typeof saved.savedDraft === "object" ? saved.savedDraft : null;
  state.savedDraft = null;
  if (draft && typeof draft.client === "string" &&
      ["web", "mobile", "branding"].includes(draft.project) && typeof draft.reply === "string") {
    try {
      state.savedDraft = { ...draft, response: draft.response ? validateAnalysisResponse(draft.response) : null };
    } catch (_) { state.savedDraft = null; }
  }
  state.lastRequest = saved.lastRequest && typeof saved.lastRequest === "object" ? saved.lastRequest : null;
  $("sample-notice").hidden = !(state.sample || state.savedDraft);
  $("sample-label").textContent = state.sample
    ? "Cached sample · Example data for demonstration."
    : "A previous draft is saved in this browser.";
  $("restore-draft").hidden = !state.savedDraft;
  $("api-notice").hidden = !state.lastRequest;
  if (state.lastRequest) {
    $("api-error").textContent = "A previous analysis did not finish before this page was closed. Retry to complete it.";
  }
  if (state.response) render();
  updateControls();
  $("workspace-save-status").textContent = "Restored";
  return true;
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const iconPaths = {
  confirmed: "M5 12l4 4L19 6",
  unclear: "M12 8v5m0 4h.01M12 3l9 16H3z",
  missing: "M6 12h12",
  edit: "M4 20l4.5-1 11-11-3.5-3.5-11 11L4 20zm10.5-14l3.5 3.5",
  quote: "M5 7h6v6H7l-2 4V7zm9 0h6v6h-4l-2 4V7z",
};

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("ui-icon");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", iconPaths[name]);
  svg.append(path);
  return svg;
}

function toast(message) {
  $("toast").textContent = message;
  $("toast").classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $("toast").classList.remove("visible"), 3200);
}

async function request(path, body) {
  if (location.protocol === "file:" && !apiBase) {
    throw new Error("Open the application from its API server to analyse requests.");
  }
  const attempts = body === undefined ? 2 : 1;
  for (let attempt = 0; attempt < attempts; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), body === undefined ? 4000 : 45000);
    try {
      const options = body === undefined ? { signal: controller.signal } : {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body), signal: controller.signal,
      };
      const response = await fetch(apiBase + path, options);
      if (!response.ok) {
        if (attempt + 1 < attempts && [502, 503, 504].includes(response.status)) continue;
        let detail = response.status === 422 ? "Check the request fields and try again." :
          "The analysis service could not complete the request. Please try again.";
        try {
          const data = await response.json();
          if (typeof data.detail === "string") detail = data.detail;
        } catch (_) { /* The service did not return JSON. */ }
        const error = new Error(detail);
        error.httpStatus = response.status;
        throw error;
      }
      try { return await response.json(); }
      catch (_) { throw new Error("The service returned an unreadable response."); }
    } catch (error) {
      if (error.httpStatus) throw error;
      if (attempt + 1 < attempts) continue;
      if (error.name === "AbortError") throw new Error("The service took too long to respond. Please retry.");
      if (error instanceof TypeError) throw new Error("Could not reach the analysis service. Check the connection and retry.");
      throw error;
    } finally { clearTimeout(timer); }
  }
}

function showApiMode(mode) {
  document.body.dataset.connection = "connected";
  $("mode-note").replaceChildren(element("span", "status-dot"), document.createTextNode(
    mode === "claude" ? "API · Claude mode" : "API · Local mode"));
  $("mode-note").title = "The API is reachable. Analysis uses the configured extraction mode.";
  $("connection-retry").hidden = true;
  $("local-server-link").hidden = true;
}

function showDisconnected() {
  document.body.dataset.connection = "offline";
  $("mode-note").replaceChildren(element("span", "status-dot"), document.createTextNode("API offline"));
  $("mode-note").title = "Analysis requires the API. A cached example is available.";
  $("connection-retry").hidden = false;
  const localPage = location.protocol === "file:" || ["localhost", "127.0.0.1", "::1"].includes(location.hostname);
  $("local-server-link").hidden = !localPage || location.origin === "http://127.0.0.1:8000";
}

async function probeApi() {
  try {
    const health = await request("/health");
    if (health.status !== "ok" || !["local", "claude"].includes(health.extraction_mode)) throw new Error("Unexpected API status.");
    showApiMode(health.extraction_mode);
    return true;
  } catch (_) { showDisconnected(); return false; }
}

function isStale() {
  return !!state.response && ($("client-text").value !== state.response.client_text ||
    $("project-type").value !== state.response.project_type);
}

function evidenceDisplayKey(evidence) {
  const sourceKey = evidence?.source === "reply"
    ? `reply:${evidence.reply_index ?? 0}`
    : "client";
  const textKey = String(evidence?.statement || evidence?.quote || "")
    .normalize("NFKC")
    .replace(/[\u200B-\u200D\uFEFF]/g, "")
    .replace(/[\u00A0\u2007\u202F]/g, " ")
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/\s+/g, " ")
    .replace(/^[\s"'\x60]+|[\s"'\x60]+$/g, "")
    .replace(/[.,;:!?]+$/g, "")
    .trim()
    .toLocaleLowerCase();
  // Keep identical wording from genuinely different client messages as separate
  // provenance, but collapse repeated candidates from the same source message.
  return textKey ? `${sourceKey}\u0000${textKey}` : "";
}

function uniqueEvidenceForDisplay(evidence) {
  const seen = new Set();
  return (Array.isArray(evidence) ? evidence : []).filter((entry) => {
    const key = evidenceDisplayKey(entry);
    if (!key || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

function validateAnalysisResponse(result) {
  const analysis = result?.analysis;
  if (!result || typeof result.client_text !== "string" || !["web", "mobile", "branding"].includes(result.project_type) ||
      !["local", "claude"].includes(result.engine) || !Array.isArray(result.prior_replies) ||
      typeof result.reply_text !== "string" || !analysis || !analysis.readiness ||
      !["confirmed", "unclear", "missing", "total", "percentage"].every((key) => Number.isFinite(analysis.readiness[key])) ||
      !groups.every((group) => Array.isArray(analysis[group]) && analysis[group].every((field) =>
        typeof field.field === "string" && typeof field.value === "string" && Array.isArray(field.evidence))) ||
      !Array.isArray(analysis.questions) || !Array.isArray(analysis.changed_fields) || !Array.isArray(analysis.history)) {
    throw new Error("The service returned an incomplete brief. Please retry.");
  }
  // Normalize once at the API boundary so duplicate evidence cannot reappear
  // in cards, copied briefs, restored workspaces, or later UI updates.
  for (const group of groups) {
    for (const field of analysis[group]) {
      field.evidence = uniqueEvidenceForDisplay(field.evidence);
    }
  }
  return result;
}

function updateControls() {
  const stale = isStale();
  const analysis = state.response?.analysis;
  $("char-count").textContent = `${$("client-text").value.length.toLocaleString()} / 12,000`;
  $("stale-notice").hidden = !stale;
  $("analyse-button").disabled = state.busy || !$("client-text").value.trim();
  $("load-example").disabled = state.busy;
  $("copy-brief").disabled = state.busy || !analysis || stale;
  $("refresh-brief").disabled = state.busy || !state.response || stale;
  $("copy-questions").disabled = state.busy || !analysis?.questions.length || stale;
  $("reply-button").disabled = state.busy || !analysis || stale || !$("reply-text").value.trim();
  document.querySelectorAll(".edit-button").forEach((button) => { button.disabled = state.busy || stale; });
}

function setBusy(busy) {
  state.busy = busy;
  $("analyse-label").textContent = busy ? "Analysing…" : "Analyse request";
  $("request-form").setAttribute("aria-busy", String(busy));
  $("reply-button").firstChild.textContent = busy ? "Working…" : "Re-analyse with reply ";
  $("retry-analysis").disabled = busy;
  $("refresh-brief").disabled = busy || !state.response || isStale();
  updateControls();
}

function focusEvidence(evidence) {
  if (evidence.source === "client") {
    const source = $("client-text");
    const index = source.value.indexOf(evidence.quote);
    source.focus();
    if (index >= 0) source.setSelectionRange(index, index + evidence.quote.length);
    source.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } else {
    $("reply-history").open = true;
    const entry = $("history-content").children[evidence.reply_index ?? 0];
    (entry || $("reply-history")).scrollIntoView({ behavior: "smooth", block: "center" });
    toast("The cited wording is in the reply history.");
  }
}

function fieldCard(item, group) {
  const card = element("article", `field-card ${group}-card`);
  if (state.response.analysis.changed_fields.includes(item.field)) card.classList.add("changed");
  const top = element("div", "field-top");
  const content = element("div");
  const name = element("div", "field-name", item.label);
  if (item.required === false) name.append(element("span", "optional-label", " · Optional"));
  if (item.reviewed) name.append(element("span", "new-label", "· Reviewed"));
  else if (state.response.analysis.changed_fields.includes(item.field)) name.append(element("span", "new-label", "· Updated"));
  content.append(name);
  if (item.value) content.append(element("div", "field-value", item.value));
  if (item.reason) content.append(element("div", "field-reason", item.reason));
  content.append(element("div", "verification-label", `Evidence check · ${item.verification}`));
  top.append(content);
  const edit = element("button", "edit-button");
  edit.append(icon("edit"), document.createTextNode("Edit"));
  edit.type = "button";
  edit.setAttribute("aria-label", `Edit ${item.label}`);
  edit.addEventListener("click", () => openEditor(item));
  top.append(edit);
  card.append(top);
  uniqueEvidenceForDisplay(item.evidence).forEach((evidence) => {
    const quote = element("button", "quote");
    const origin = evidence.source === "client" ? "Original" : `Reply ${(evidence.reply_index ?? 0) + 1}`;
    quote.append(icon("quote"), element("span", "", `${origin}${evidence.active === false ? " · Earlier" : ""} · ${evidence.statement || evidence.quote}`));
    quote.type = "button";
    quote.title = `Show ${evidence.source} source`;
    quote.addEventListener("click", () => focusEvidence(evidence));
    card.append(quote);
  });
  return card;
}

function renderReview() {
  const container = $("review-content");
  container.replaceChildren();
  $("review-source").hidden = !state.response;
  if (!state.response) {
    container.append(element("div", "empty-state", "Analyse a request to see its brief."));
    return;
  }
  $("source-preview").textContent = state.response.client_text;
  $("source-full").textContent = state.response.client_text;
  const analysis = state.response.analysis;
  const { confirmed, total, unclear, missing, percentage } = analysis.readiness;
  const meter = element("div", "readiness");
  const top = element("div", "readiness-top");
  const text = element("div");
  text.append(element("div", "readiness-caption", "Brief readiness"),
    element("div", "readiness-count", `${confirmed} of ${total} required fields confirmed · ${percentage}%`));
  top.append(text, element("span", "readiness-status", confirmed === total ? "Ready for review" : "Needs clarification"));
  const segments = element("div", "progress-segments");
  segments.setAttribute("role", "progressbar");
  segments.setAttribute("aria-label", "Brief readiness");
  segments.setAttribute("aria-valuemin", "0");
  segments.setAttribute("aria-valuemax", String(total));
  segments.setAttribute("aria-valuenow", String(confirmed));
  for (let i = 0; i < total; i++) segments.append(element("i", i < confirmed ? "filled" : ""));
  meter.append(top, segments, element("div", "readiness-breakdown",
    `${confirmed} confirmed · ${unclear} unclear · ${missing} missing`));
  container.append(meter);

  const tabs = element("div", "tabs");
  tabs.setAttribute("aria-label", "Filter requirement states");
  ["all", ...groups].forEach((group) => {
    const tab = element("button", `tab${state.tab === group ? " active" : ""}`, group === "all" ? "All fields" : groupNames[group]);
    tab.type = "button";
    tab.setAttribute("aria-pressed", String(state.tab === group));
    tab.append(element("span", "tab-count", String(group === "all" ? groups.reduce((n, key) => n + analysis[key].length, 0) : analysis[group].length)));
    tab.addEventListener("click", () => { state.tab = group; renderReview(); persistWorkspace(); });
    tabs.append(tab);
  });
  container.append(tabs);
  (state.tab === "all" ? groups : [state.tab]).forEach((group) => {
    if (!analysis[group].length) return;
    const section = element("section", "state-group");
    const heading = element("div", `group-heading ${group}`);
    const stateIcon = element("span", "state-icon");
    stateIcon.append(icon(group));
    heading.append(stateIcon, document.createTextNode(`${groupNames[group]} requirements`),
      element("span", "group-count", String(analysis[group].length)));
    section.append(heading);
    analysis[group].forEach((item) => section.append(fieldCard(item, group)));
    container.append(section);
  });
  if (state.tab !== "all" && !analysis[state.tab].length) container.append(element("div", "empty-state", "No fields in this state."));
  updateControls();
}

function renderQuestions() {
  const list = $("questions");
  list.replaceChildren();
  const questions = state.response?.analysis.questions || [];
  if (!state.response) list.append(element("p", "muted", "Questions appear after analysis."));
  else if (!questions.length) list.append(element("p", "muted", "No outstanding questions. Review the brief before sharing."));
  questions.forEach((question, index) => {
    const row = element("div", "question");
    row.append(element("span", "question-number", String(index + 1).padStart(2, "0")), element("span", "", question.text));
    list.append(row);
  });
  const replies = state.response ? [...state.response.prior_replies, state.response.reply_text].filter(Boolean) : [];
  $("reply-history").hidden = !replies.length;
  $("history-content").replaceChildren(...replies.map((reply) => element("div", "history-entry", reply)));
  const changes = state.response?.analysis.history || [];
  $("change-history").hidden = !changes.length;
  $("change-content").replaceChildren(...changes.map((change) => {
    const source = change.source === "reply" ? `Reply ${(change.reply_index ?? 0) + 1}` : "Review";
    const row = element("div", "change-entry");
    row.append(element("strong", "", `${source} · ${change.field.replaceAll("_", " ")}`),
      element("div", "", `${groupNames[change.previous_status]} → ${groupNames[change.status]}`),
      element("div", "muted", `${change.previous_value || "Not specified"} → ${change.value || "Not specified"}`));
    return row;
  }));
  updateControls();
}

function render() { renderReview(); renderQuestions(); }

function openEditor(item) {
  if (isStale() || state.busy) return;
  state.editing = item;
  $("edit-title").textContent = `Edit ${item.label.toLowerCase()}`;
  $("edit-value").value = item.value;
  const replies = [...state.response.prior_replies, state.response.reply_text].filter(Boolean);
  const sources = [{ label: "Original client message", key: "client" },
    ...replies.map((_, index) => ({ label: `Reply ${index + 1}`, key: String(index) }))];
  $("edit-source").replaceChildren(...sources.map((source) => {
    const option = element("option", "", source.label);
    option.value = source.key;
    return option;
  }));
  const evidence = item.evidence.find((entry) => entry.active !== false && entry.supported) ||
    item.evidence.find((entry) => entry.active !== false) || item.evidence[0];
  $("edit-source").value = evidence?.source === "reply" ? String(evidence.reply_index ?? 0) : "client";
  $("edit-quote").value = evidence?.quote || "";
  $("edit-error").hidden = true;
  $("edit-dialog").showModal();
  $("edit-value").focus();
}

function updateReadiness(analysis) {
  const counts = Object.fromEntries(groups.map((group) => [group, analysis[group].filter((item) => item.required !== false).length]));
  const total = counts.confirmed + counts.unclear + counts.missing;
  analysis.readiness = { ...counts, total, percentage: total ? Math.round(1000 * counts.confirmed / total) / 10 : 0 };
}

async function saveEdit(event) {
  event.preventDefault();
  const value = $("edit-value").value.trim();
  if (!value || !state.editing || !state.response) return;
  const item = state.editing;
  const source = $("edit-source").value;
  const quote = $("edit-quote").value.trim();
  const evidence = { source: source === "client" ? "client" : "reply", quote,
    reply_index: source === "client" ? null : Number(source) };
  const requestBody = {
    client_text: state.response.client_text, project_type: state.response.project_type,
    prior_replies: state.response.prior_replies, reply_text: state.response.reply_text,
    reviewed_fields: { [item.field]: value }, reviewed_evidence: quote ? { [item.field]: evidence } : {},
  };
  $("edit-form").setAttribute("aria-busy", "true");
  $("edit-form").querySelector('[type="submit"]').disabled = true;
  $("edit-error").hidden = true;
  let result;
  try {
    result = await request("/review", { request: requestBody, field: item.field });
    if (!groups.includes(result?.status) || result.field?.field !== item.field || !Array.isArray(result.field.evidence)) {
      throw new Error("The service returned an incomplete review. Please retry.");
    }
  }
  catch (error) {
    $("edit-error").textContent = error.message;
    $("edit-error").hidden = false;
    return;
  } finally {
    $("edit-form").setAttribute("aria-busy", "false");
    $("edit-form").querySelector('[type="submit"]').disabled = false;
  }
  const analysis = state.response.analysis;
  let previousStatus = "missing";
  groups.forEach((group) => {
    const index = analysis[group].findIndex((field) => field.field === item.field);
    if (index >= 0) { analysis[group].splice(index, 1); previousStatus = group; }
  });
  state.reviewed[item.field] = value;
  state.evidence[item.field] = evidence;
  state.reviewedAt[item.field] = state.response.prior_replies.length + (state.response.reply_text ? 1 : 0);
  analysis[result.status].push(result.field);
  analysis.questions = analysis.questions.filter((question) => question.field !== item.field);
  if (result.field.question) analysis.questions.push({ field: item.field, text: result.field.question, priority: result.field.priority });
  analysis.questions.sort((a, b) => a.priority - b.priority);
  updateReadiness(analysis);
  analysis.changed_fields = [...new Set([...analysis.changed_fields, item.field])];
  analysis.history.push({ field: item.field, source: "review", previous_status: previousStatus,
    status: result.status, previous_value: item.value, value });
  $("edit-dialog").close();
  render();
  persistWorkspace();
  toast(result.status === "confirmed" ? "Reviewed value confirmed." : "Draft saved as unclear.");
}

async function analyse(body, isReply = false) {
  state.lastRequest = { body, isReply };
  persistWorkspace();
  $("api-notice").hidden = true;
  setBusy(true);
  try {
    const result = validateAnalysisResponse(await request("/analyse", body));
    if (!isReply) {
      state.reviewed = {};
      state.evidence = {};
      state.reviewedAt = {};
      state.tab = "all";
    }
    state.response = result;
    // Reflect backend's inferred template so the selector, brief, and next reply stay in sync.
    $("project-type").value = result.project_type;
    state.sample = false;
    state.lastRequest = null;
    $("sample-notice").hidden = !state.savedDraft;
    if (state.savedDraft) {
      $("sample-label").textContent = "A previous draft is saved in this tab.";
      $("restore-draft").hidden = false;
    }
    if (isReply) $("reply-text").value = "";
    showApiMode(result.engine);
    render();
    persistWorkspace();
    toast(isReply ? "Brief updated from the client reply." : "Request analysed.");
  } catch (error) {
    $("api-error").textContent = error.message || "Could not reach the API. Please retry.";
    $("api-notice").hidden = false;
    if (error instanceof TypeError || /reach the analysis service|too long/.test(error.message)) showDisconnected();
    $("api-notice").scrollIntoView({ behavior: "smooth", block: "nearest" });
    persistWorkspace();
  } finally { setBusy(false); }
}

function loadExample() {
  if (!state.savedDraft && ($("client-text").value || state.response) &&
      (!state.sample || isStale() || $("reply-text").value)) {
    state.savedDraft = { response: state.response, reviewed: state.reviewed, evidence: state.evidence,
      reviewedAt: state.reviewedAt, sample: state.sample, client: $("client-text").value, project: $("project-type").value,
      reply: $("reply-text").value };
  }
  const example = structuredClone(globalThis.BriefReadySample);
  $("client-text").value = example.client_text;
  $("project-type").value = example.project_type;
  $("reply-text").value = "";
  state.response = example;
  state.reviewed = {};
  state.evidence = {};
  state.reviewedAt = {};
  state.sample = true;
  state.tab = "all";
  $("sample-label").textContent = "Cached sample · Example data for demonstration.";
  $("sample-notice").hidden = false;
  $("restore-draft").hidden = !state.savedDraft;
  $("api-notice").hidden = true;
  render();
  persistWorkspace();
}

function restoreDraft() {
  if (!state.savedDraft) return;
  const draft = state.savedDraft;
  state.response = draft.response;
  state.reviewed = draft.reviewed;
  state.evidence = draft.evidence;
  state.reviewedAt = draft.reviewedAt;
  state.savedDraft = null;
  state.sample = draft.sample;
  $("client-text").value = draft.client;
  $("project-type").value = draft.project;
  $("reply-text").value = draft.reply;
  $("sample-notice").hidden = !state.sample;
  if (state.sample) {
    $("sample-label").textContent = "Cached sample · Example data for demonstration.";
    $("restore-draft").hidden = true;
  }
  $("api-notice").hidden = !state.lastRequest;
  render();
  persistWorkspace();
}

async function copyText(text, success) {
  try {
    if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(text);
    else {
      const area = element("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.append(area);
      area.select();
      const copied = document.execCommand("copy");
      area.remove();
      if (!copied) throw new Error("Copy unavailable");
    }
    toast(success);
  } catch (_) { toast("Copy was unavailable in this browser."); }
}

$("request-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!state.busy && $("client-text").value.trim()) analyse({ client_text: $("client-text").value, project_type: $("project-type").value });
});
function looksLikeGeneratedQuestions(text) {
  return /^\s*Hi!\s+To finalise the project brief, could you clarify the following\?/i.test(text);
}

$("reply-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!state.response || state.busy || isStale() || !$("reply-text").value.trim()) return;
  if (looksLikeGeneratedQuestions($("reply-text").value)) {
    toast("That looks like BriefReady’s generated question email. Paste the client’s actual reply here instead.");
    $("reply-text").focus();
    return;
  }
  const previous = [...state.response.prior_replies, state.response.reply_text].filter(Boolean);
  if (previous.length > 20) { toast("This brief has reached the reply history limit."); return; }
  analyse({ client_text: state.response.client_text, project_type: state.response.project_type,
    prior_replies: previous, reply_text: $("reply-text").value, reviewed_fields: state.reviewed,
    reviewed_evidence: state.evidence, reviewed_at: state.reviewedAt }, true);
});
$("refresh-brief").addEventListener("click", () => {
  if (!state.response || state.busy || isStale()) return;
  const saved = state.response;
  const typedReply = $("reply-text").value.trim();
  const priorReplies = [...saved.prior_replies, saved.reply_text].filter(Boolean);
  const body = {
    client_text: saved.client_text,
    project_type: saved.project_type,
    prior_replies: typedReply ? priorReplies : saved.prior_replies,
    reply_text: typedReply || saved.reply_text,
    reviewed_fields: state.reviewed,
    reviewed_evidence: state.evidence,
    reviewed_at: state.reviewedAt,
  };
  analyse(body, true);
});
$("copy-brief").addEventListener("click", () => {
  if (!state.response || isStale()) return;
  const a = state.response.analysis;
  const lines = [`BriefReady · ${state.response.project_type} project`, `${a.readiness.confirmed}/${a.readiness.total} required fields confirmed`,
    "", "Original client message", state.response.client_text];
  if (state.sample) lines.unshift("Cached sample");
  groups.forEach((group) => {
    if (!a[group].length) return;
    lines.push("", groupNames[group]);
    a[group].forEach((item) => {
      lines.push(`- ${item.label}: ${item.value || "Not specified"}${item.reason ? ` (${item.reason})` : ""}${item.reviewed ? " [reviewed]" : ""}`);
      item.evidence.forEach((entry) => lines.push(`  ${entry.source === "client" ? "Original" : `Reply ${(entry.reply_index ?? 0) + 1}`}${entry.active === false ? " (earlier)" : ""}: “${entry.statement || entry.quote}”`));
    });
  });
  copyText(lines.join("\n"), "Brief copied.");
});
$("copy-questions").addEventListener("click", () => {
  if (!state.response || isStale()) return;
  const lines = state.response.analysis.questions.map((question, index) => `${index + 1}. ${question.text}`);
  const message = `Hi! To finalise the project brief, could you clarify the following?\n\n${lines.join("\n")}\n\nThank you!`;
  copyText(state.sample ? `Cached sample\n\n${message}` : message, "Questions copied for messaging.");
});
$("edit-form").addEventListener("submit", saveEdit);
$("load-example").addEventListener("click", loadExample);
$("connection-retry").addEventListener("click", async () => {
  $("connection-retry").disabled = true;
  if (await probeApi()) toast("API connected. The next analysis will use the backend.");
  else {
    toast("API is still unavailable. Please try again.");
  }
  $("connection-retry").disabled = false;
});
$("retry-analysis").addEventListener("click", () => {
  if (state.lastRequest && !state.busy) {
    $(state.lastRequest.isReply ? "reply-form" : "request-form").requestSubmit();
  }
});
$("view-sample").addEventListener("click", loadExample);
$("restore-draft").addEventListener("click", restoreDraft);
$("help-open").addEventListener("click", () => $("help-dialog").showModal());
document.querySelectorAll("[data-close]").forEach((button) => button.addEventListener("click", () => $(button.dataset.close).close()));
$("client-text").addEventListener("input", () => { updateControls(); schedulePersist(); });
$("project-type").addEventListener("change", () => { updateControls(); schedulePersist(); });
$("reply-text").addEventListener("input", () => { updateControls(); schedulePersist(); });
$("local-save-toggle").addEventListener("click", () => {
  if (!state.localSaveEnabled) {
    state.localSaveEnabled = true;
    $("local-save-toggle").textContent = "Stop saving";
    $("local-save-toggle").setAttribute("aria-pressed", "true");
    persistWorkspace();
    toast("Local saving enabled for this browser only.");
    return;
  }
  if (!window.confirm("Stop saving and clear the locally saved brief? Your current tab will stay open, but this data will not be restored after you leave.")) return;
  workspaceStore?.clear();
  state.localSaveEnabled = false;
  $("local-save-toggle").textContent = "Save on this device";
  $("local-save-toggle").setAttribute("aria-pressed", "false");
  $("workspace-save-status").textContent = "Not saved";
  $("workspace-save-status").title = "No client text is stored by BriefReady.";
  toast("Local saving stopped and saved data cleared. Your current tab is unchanged.");
});
window.addEventListener("beforeunload", () => {
  clearTimeout(persistTimer);
  persistWorkspace();
});

const workflowLinks = [...document.querySelectorAll(".workflow-links a")];
let lastWorkspaceSection = "#capture";
function markWorkflowSection(hash) {
  workflowLinks.forEach((link) => {
    if (link.getAttribute("href") === hash) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  });
}
workflowLinks.forEach((link) => link.addEventListener("click", () => {
  const hash = link.getAttribute("href");
  if (hash !== "#clarify") lastWorkspaceSection = hash;
  markWorkflowSection(hash);
}));
if ("IntersectionObserver" in window) {
  const observer = new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting) markWorkflowSection("#clarify");
    else markWorkflowSection(lastWorkspaceSection);
  }, { threshold: 0.3 });
  observer.observe($("clarify"));
}

async function start() {
  updateControls();
  const restored = restoreWorkspace();
  if (!restored) loadExample();
  const connected = await probeApi();

  // A saved analysis is only a snapshot. Re-run it against the current API
  // after restore so old readiness counts cannot masquerade as current results.
  // Cached demo data is intentionally left untouched.
  if (restored && connected && state.response && !state.sample) {
    const saved = state.response;
    const body = {
      client_text: saved.client_text,
      project_type: saved.project_type,
      prior_replies: saved.prior_replies,
      reply_text: saved.reply_text,
      reviewed_fields: state.reviewed,
      reviewed_evidence: state.evidence,
      reviewed_at: state.reviewedAt,
    };
    await analyse(body, true);
  }
}
start();
