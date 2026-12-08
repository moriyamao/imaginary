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

// The 77 contract labels (docs/contract-labels.json; a unit test keeps them identical).
const LABELS = [
  "Refund_not_showing_up", "activate_my_card", "age_limit", "apple_pay_or_google_pay",
  "atm_support", "automatic_top_up", "balance_not_updated_after_bank_transfer",
  "balance_not_updated_after_cheque_or_cash_deposit", "beneficiary_not_allowed",
  "cancel_transfer", "card_about_to_expire", "card_acceptance", "card_arrival",
  "card_delivery_estimate", "card_linking", "card_not_working", "card_payment_fee_charged",
  "card_payment_not_recognised", "card_payment_wrong_exchange_rate", "card_swallowed",
  "cash_withdrawal_charge", "cash_withdrawal_not_recognised", "change_pin", "compromised_card",
  "contactless_not_working", "country_support", "declined_card_payment",
  "declined_cash_withdrawal", "declined_transfer", "direct_debit_payment_not_recognised",
  "disposable_card_limits", "edit_personal_details", "exchange_charge", "exchange_rate",
  "exchange_via_app", "extra_charge_on_statement", "failed_transfer", "fiat_currency_support",
  "get_disposable_virtual_card", "get_physical_card", "getting_spare_card",
  "getting_virtual_card", "lost_or_stolen_card", "lost_or_stolen_phone", "order_physical_card",
  "passcode_forgotten", "pending_card_payment", "pending_cash_withdrawal", "pending_top_up",
  "pending_transfer", "pin_blocked", "receiving_money", "request_refund",
  "reverted_card_payment?", "supported_cards_and_currencies", "terminate_account",
  "top_up_by_bank_transfer_charge", "top_up_by_card_charge", "top_up_by_cash_or_cheque",
  "top_up_failed", "top_up_limits", "top_up_reverted", "topping_up_by_card",
  "transaction_charged_twice", "transfer_fee_charged", "transfer_into_account",
  "transfer_not_received_by_recipient", "transfer_timing", "unable_to_verify_identity",
  "verify_my_identity", "verify_source_of_funds", "verify_top_up", "virtual_card_not_working",
  "visa_or_mastercard", "why_verify_identity", "wrong_amount_of_cash_received",
  "wrong_exchange_rate_for_cash_withdrawal",
];

// Contract v1.5 section 8: the message goes with feedback only when the server keeps it.
function feedbackBody(result, correct, text, storesText) {
  const body = { predicted: result.label, correct, model_version: result.model_version };
  if (storesText) body.text = text;
  return body;
}

// Contract v1.5 section 4a: the key the user typed, sent as a Bearer token (surrounding spaces from a paste dropped).
function jsonHeaders(key) {
  const headers = { "Content-Type": "application/json" };
  const trimmed = (key || "").trim();
  if (trimmed) headers.Authorization = `Bearer ${trimmed}`;
  return headers;
}

// Node (tests) sees module.exports; the browser just gets the globals above.
if (typeof module !== "undefined") {
  module.exports = { pretty, pct, charCount, QUEUE_NAMES, evidenceRanges, parseCsv, messagesFromCsv, nonBlank, csvCell,
    MAX_BATCH_BYTES, batchBodyBytes, batchTooLarge, resultsCsv,
    LABELS, feedbackBody, jsonHeaders };
}
