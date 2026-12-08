"use strict";
// Pure helpers shared by app.js and batch.js: no DOM access, unit-tested with `node --test "web/tests/*.test.js"`.

// "card_payment_not_recognised" -> "Card payment not recognised"
const pretty = (label) => {
  const s = label.replace(/_/g, " ").replace(/\?$/, "").trim();
  return s.charAt(0).toUpperCase() + s.slice(1).toLowerCase();
};

const pct = (score) => `${(score * 100).toFixed(1)}%`;

// Count Unicode code points, as the API does (String.length counts UTF-16 units).
const charCount = (s) => [...s].length;

const QUEUE_NAMES = {
  security: "Security", cards: "Cards", card_payments: "Card payments",
  transfers: "Transfers", top_ups: "Top-ups", cash_atm: "Cash & ATM",
  currency_exchange: "Currency exchange", account: "Account & identity",
};

// Contract v1.3 section 8: evidence is shown as text; only spans that really occur are highlighted.
function evidenceRanges(text, terms) {
  const ranges = [];
  for (const term of terms) {
    const words = term.split(" ").map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    const boundary = String.raw`[\p{L}\p{N}]`;
    const gap = String.raw`[^\p{L}\p{N}]+`;
    const re = new RegExp(`(?<!${boundary})${words.join(gap)}(?!${boundary})`, "giu");
    for (const m of text.matchAll(re)) ranges.push([m.index, m.index + m[0].length]);
  }
  ranges.sort((a, b) => a[0] - b[0]);
  const merged = [];
  for (const r of ranges) {
    const last = merged[merged.length - 1];
    if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]);
    else merged.push([...r]);
  }
  return merged;
}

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

// Contract v1.4: /predict/batch rejects bodies over 131,072 bytes. Multi-byte text can reach that
// before 100 x 1000 characters, so measure the exact body fetch() will send.
const MAX_BATCH_BYTES = 131072;
const batchBodyBytes = (messages) => new TextEncoder().encode(JSON.stringify({ texts: messages })).length;
const batchTooLarge = (messages) => batchBodyBytes(messages) > MAX_BATCH_BYTES;

function csvCell(value) {
  let s = String(value);
  // Spreadsheets run cells starting with = + - @ as formulas; customer text must stay text.
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

// The batch results download. The BOM makes Excel on Windows read the file as UTF-8 (without it,
// accented text and emoji are shown as mojibake); messagesFromCsv strips it again on re-upload.
function resultsCsv(messages, results) {
  const lines = [["row", "text", "label", "score", "queue", "needs_review", "evidence"].join(",")];
  results.forEach((r, i) => {
    lines.push([i + 1, messages[i], r.label, r.score, r.queue, r.needs_review, r.evidence.join(" | ")]
      .map(csvCell).join(","));
  });
  return "﻿" + lines.join("\r\n") + "\r\n";
}

// Node (tests) sees module.exports; the browser just gets the globals above.
if (typeof module !== "undefined") {
  module.exports = { pretty, pct, charCount, QUEUE_NAMES, evidenceRanges, parseCsv, messagesFromCsv, nonBlank, csvCell,
    MAX_BATCH_BYTES, batchBodyBytes, batchTooLarge, resultsCsv };
}
