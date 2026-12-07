"use strict";
// Batch triage (contract v1.4, section 8). Uses el(), pretty(), pct() and QUEUE_NAMES from app.js.

const MAX_BATCH = 100;
const batchForm = document.getElementById("batch-form");
const batchText = document.getElementById("batch-text");
const batchFile = document.getElementById("batch-file");
const batchCount = document.getElementById("batch-count");
const batchSubmit = document.getElementById("batch-submit");
const batchResult = document.getElementById("batch-result");
// Raw values from a loaded file; sent unchanged until the user edits the textarea preview.
let fileMessages = null;
let latestBatch = 0;

// Minimal RFC 4180 parser: quoted fields, "" escapes, commas and newlines inside quotes.
function parseCsv(source) {
  const rows = [];
  let row = [], field = "", quoted = false;
  for (let i = 0; i < source.length; i++) {
    const c = source[i];
    if (quoted) {
      if (c === '"' && source[i + 1] === '"') { field += '"'; i++; }
      else if (c === '"') quoted = false;
      else field += c;
    } else if (c === '"') quoted = true;
    else if (c === ",") { row.push(field); field = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && source[i + 1] === "\n") i++;
      row.push(field); rows.push(row); row = []; field = "";
    } else field += c;
  }
  if (field !== "" || row.length) { row.push(field); rows.push(row); }
  return rows;
}

function messagesFromCsv(source) {
  const rows = parseCsv(source.replace(/^﻿/, ""));
  const header = (rows.shift() || []).map((h) => h.trim().toLowerCase());
  const col = header.indexOf("text");
  if (col === -1) throw new Error('The CSV needs a column named "text".');
  return rows.map((r) => r[col] ?? "");
}

const nonBlank = (lines) => lines.filter((m) => m.trim() !== "");

function currentMessages() {
  return fileMessages ?? nonBlank(batchText.value.split(/\r?\n/));
}

function updateBatchControls() {
  const n = currentMessages().length;
  batchCount.textContent = `${n} / ${MAX_BATCH}`;
  batchCount.classList.toggle("over", n > MAX_BATCH);
  batchSubmit.disabled = n === 0 || n > MAX_BATCH;
}

batchFile.addEventListener("change", async () => {
  const file = batchFile.files[0];
  if (!file) return;
  try {
    const content = await file.text();
    const messages = file.name.toLowerCase().endsWith(".csv")
      ? nonBlank(messagesFromCsv(content))
      : nonBlank(content.split(/\r?\n/));
    // The textarea shows one line per message as a preview; multi-line cells are sent unchanged.
    fileMessages = messages;
    batchText.value = messages.map((m) => m.replace(/\s*\r?\n\s*/g, " ")).join("\n");
    batchResult.replaceChildren();
  } catch (e) {
    batchResult.replaceChildren(el("p", { className: "error", role: "alert" }, e.message));
  }
  batchFile.value = "";
  updateBatchControls();
});

function csvCell(value) {
  let s = String(value);
  // Spreadsheets run cells starting with = + - @ as formulas; customer text must stay text.
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function downloadCsv(messages, results) {
  const lines = [["row", "text", "label", "score", "queue", "needs_review", "evidence"].join(",")];
  results.forEach((r, i) => {
    lines.push([i + 1, messages[i], r.label, r.score, r.queue, r.needs_review, r.evidence.join(" | ")]
      .map(csvCell).join(","));
  });
  const url = URL.createObjectURL(new Blob([lines.join("\r\n") + "\r\n"], { type: "text/csv" }));
  const link = el("a", { href: url, download: "triage-results.csv" });
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function renderBatch(messages, results) {
  const flagged = results.filter((r) => r.needs_review).length;
  const summary = el("p", { className: "sub" },
    `${results.length} messages · ${flagged} need human review`);
  const table = el("table", { className: "batch-table" });
  const head = el("tr");
  for (const h of ["#", "Message", "Intent", "Conf.", "Queue", "Review"]) head.append(el("th", { scope: "col" }, h));
  table.append(el("thead"), el("tbody"));
  table.tHead.append(head);
  results.forEach((r, i) => {
    const tr = el("tr", { className: r.needs_review ? "flagged" : "" });
    const preview = messages[i].length > 70 ? `${messages[i].slice(0, 70)}…` : messages[i];
    tr.append(
      el("td", {}, String(i + 1)),
      el("td", { title: messages[i] }, preview),
      el("td", { title: r.label }, pretty(r.label)),
      el("td", { className: "num" }, pct(r.score)),
      el("td", {}, QUEUE_NAMES[r.queue] ?? pretty(r.queue)),
      el("td", {}, r.needs_review ? "Human first" : ""),
    );
    table.tBodies[0].append(tr);
  });
  const download = el("button", { type: "button", className: "secondary" }, "Download results (.csv)");
  download.addEventListener("click", () => downloadCsv(messages, results));
  const wrap = el("div", { className: "table-wrap" });
  wrap.append(table);
  batchResult.replaceChildren(summary, wrap, download);
}

batchForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const messages = currentMessages();
  if (!messages.length || messages.length > MAX_BATCH) return;
  const requestId = ++latestBatch;
  batchSubmit.disabled = true;
  batchResult.setAttribute("aria-busy", "true");
  batchResult.replaceChildren(el("p", { className: "loading" }, `Classifying ${messages.length} messages…`));
  try {
    const res = await fetch("/predict/batch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ texts: messages }),
    });
    const data = await res.json().catch(() => null);
    if (requestId !== latestBatch) return; // a newer batch replaced this one
    if (!res.ok) {
      const message = data?.error?.message ?? `Request failed (HTTP ${res.status}).`;
      batchResult.replaceChildren(el("p", { className: "error", role: "alert" }, message));
      return;
    }
    renderBatch(messages, data.results);
  } catch {
    if (requestId === latestBatch) {
      batchResult.replaceChildren(el("p", { className: "error", role: "alert" }, "Could not reach the server. Is it running?"));
    }
  } finally {
    if (requestId === latestBatch) {
      batchResult.removeAttribute("aria-busy");
      updateBatchControls();
    }
  }
});

batchText.addEventListener("input", () => {
  fileMessages = null; // edited: the textarea is now the source of truth
  updateBatchControls();
});
updateBatchControls();
