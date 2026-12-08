"use strict";
// Unit tests for the browser helpers (no dependencies): node --test "web/tests/*.test.js"
const test = require("node:test");
const assert = require("node:assert/strict");
const lib = require("../static/lib.js");

test("pretty turns labels into readable text", () => {
  assert.equal(lib.pretty("card_payment_not_recognised"), "Card payment not recognised");
  assert.equal(lib.pretty("reverted_card_payment?"), "Reverted card payment");
  assert.equal(lib.pretty("Refund_not_showing_up"), "Refund not showing up");
});

test("pct formats a score with one decimal", () => {
  assert.equal(lib.pct(0.9991), "99.9%");
  assert.equal(lib.pct(0.2), "20.0%");
});

test("charCount counts code points like the API", () => {
  assert.equal(lib.charCount("abc"), 3);
  assert.equal(lib.charCount("🙂".repeat(600)), 600); // String.length would say 1200
});

test("every routing queue has a display name", () => {
  for (const q of ["security", "cards", "card_payments", "transfers", "top_ups", "cash_atm", "currency_exchange", "account"]) {
    assert.ok(lib.QUEUE_NAMES[q], q);
  }
});

test("evidenceRanges: case-insensitive, word-bounded, overlaps merged", () => {
  const text = "My NEW card... my new\ncard!";
  assert.deepEqual(lib.evidenceRanges(text, ["my new", "card"]), [[0, 6], [7, 11], [15, 21], [22, 26]]);
  assert.deepEqual(lib.evidenceRanges("my new card", ["my new", "new card"]), [[0, 11]]);
  assert.deepEqual(lib.evidenceRanges("cardboard", ["card"]), []); // not inside a longer word
  assert.deepEqual(lib.evidenceRanges("card", ["arrived"]), []); // stub terms may be absent
});

test("evidenceRanges escapes regex characters in terms", () => {
  assert.deepEqual(lib.evidenceRanges("aab", ["a+b"]), []); // "+" is literal, not "one or more"
  assert.deepEqual(lib.evidenceRanges("a+b x", ["a+b"]), [[0, 3]]);
  assert.deepEqual(lib.evidenceRanges("what? yes", ["what"]), [[0, 4]]);
});

test("parseCsv handles quotes, escaped quotes, commas and newlines in fields", () => {
  const csv = 'id,text\r\n1,"charged twice, same coffee"\r\n2,"He said ""hi""\nthen left"\n3,plain\n';
  assert.deepEqual(lib.parseCsv(csv), [
    ["id", "text"],
    ["1", "charged twice, same coffee"],
    ["2", 'He said "hi"\nthen left'],
    ["3", "plain"],
  ]);
});

test("messagesFromCsv finds the text column, tolerates a BOM, needs the column", () => {
  assert.deepEqual(lib.messagesFromCsv("﻿ID,Text,channel\n1,hello,app\n2,,app\n"), ["hello", ""]);
  assert.throws(() => lib.messagesFromCsv("a,b\n1,2\n"), /column named "text"/);
});

test("nonBlank drops empty and whitespace-only lines", () => {
  assert.deepEqual(lib.nonBlank(["a", "", "  ", "b"]), ["a", "b"]);
});

test("csvCell quotes when needed and neutralises spreadsheet formulas", () => {
  assert.equal(lib.csvCell("plain"), "plain");
  assert.equal(lib.csvCell('has "quote"'), '"has ""quote"""');
  assert.equal(lib.csvCell("a,b"), '"a,b"');
  for (const risky of ["=SUM(A1)", "+1", "-1", "@cmd", "\tx"]) {
    assert.equal(lib.csvCell(risky).replace(/^"/, "")[0], "'", risky);
  }
  assert.equal(lib.csvCell(0.9991), "0.9991");
});

test("batchBodyBytes measures the exact UTF-8 request body the browser sends", () => {
  assert.equal(lib.batchBodyBytes(["hi"]), Buffer.byteLength('{"texts":["hi"]}'));
  // "é" is 2 bytes, "💳" 4 bytes, a quote is escaped to 2 bytes.
  assert.equal(lib.batchBodyBytes(['é💳"']), Buffer.byteLength(JSON.stringify({ texts: ['é💳"'] }), "utf8"));
  assert.equal(lib.batchBodyBytes(['é💳"']), '{"texts":[""]}'.length + 2 + 4 + 2);
});

test("batchTooLarge matches the server's 131,072-byte cap", () => {
  assert.equal(lib.MAX_BATCH_BYTES, 131072);
  const ascii = Array(100).fill("a".repeat(1000)); // 100 x 1000 ASCII: under the cap
  assert.equal(lib.batchTooLarge(ascii), false);
  const multibyte = Array(100).fill("é".repeat(1000)); // 2 bytes each: ~200 KB, over
  assert.equal(lib.batchTooLarge(multibyte), true);
  const exact = ["x".repeat(131072 - '{"texts":[""]}'.length)];
  assert.equal(lib.batchBodyBytes(exact), 131072);
  assert.equal(lib.batchTooLarge(exact), false);
  assert.equal(lib.batchTooLarge([exact[0] + "x"]), true);
});

const RESULT = { label: "card_arrival", score: 0.42, queue: "cards", needs_review: true, evidence: ["card", "arrived"] };

test("resultsCsv starts with a UTF-8 BOM so Excel on Windows reads accents and emoji", () => {
  const csv = lib.resultsCsv(["Café card 💳"], [RESULT]);
  assert.equal(csv.charCodeAt(0), 0xfeff);
  assert.equal(csv.slice(1).split("\r\n")[0], "row,text,label,score,queue,needs_review,evidence");
  assert.equal(csv.slice(1).split("\r\n")[1], "1,Café card 💳,card_arrival,0.42,cards,true,card | arrived");
  assert.ok(csv.endsWith("\r\n"));
});

test("resultsCsv keeps the formula guard and quoting", () => {
  const csv = lib.resultsCsv(['=HYPERLINK("x")', "a,b\nc"], [RESULT, RESULT]);
  const rows = lib.parseCsv(csv.slice(1));
  assert.equal(rows[1][1], `'=HYPERLINK("x")`);
  assert.equal(rows[2][1], "a,b\nc");
});

test("a downloaded results file loads back into the batch form unchanged", () => {
  const messages = ["Café card 💳", "a,b\nc", "plain"];
  assert.deepEqual(lib.messagesFromCsv(lib.resultsCsv(messages, messages.map(() => RESULT))), messages);
});

test("LABELS matches docs/contract-labels.json exactly", () => {
  const fs = require("node:fs");
  const path = require("node:path");
  const contract = JSON.parse(fs.readFileSync(path.join(__dirname, "../../docs/contract-labels.json"), "utf8"));
  assert.deepEqual(lib.LABELS, contract);
});

test("feedbackBody sends labels only unless the server stores text", () => {
  const result = { label: "card_arrival", model_version: "m1" };
  assert.deepEqual(lib.feedbackBody(result, "card_arrival", "secret words", false),
    { predicted: "card_arrival", correct: "card_arrival", model_version: "m1" });
  assert.deepEqual(lib.feedbackBody(result, "lost_or_stolen_card", "secret words", true),
    { predicted: "card_arrival", correct: "lost_or_stolen_card", model_version: "m1", text: "secret words" });
});

test("jsonHeaders adds a Bearer key only when one is entered", () => {
  assert.deepEqual(lib.jsonHeaders(""), { "Content-Type": "application/json" });
  assert.deepEqual(lib.jsonHeaders("   "), { "Content-Type": "application/json" });
  assert.deepEqual(lib.jsonHeaders(" abc-123 "), { "Content-Type": "application/json", Authorization: "Bearer abc-123" });
});
