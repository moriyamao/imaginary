"use strict";

const MAX_CHARS = 1000;
const form = document.getElementById("form");
const textEl = document.getElementById("text");
const submitEl = document.getElementById("submit");
const countEl = document.getElementById("count");
const resultEl = document.getElementById("result");
const healthEl = document.getElementById("health");

function el(tag, attrs = {}, text) {
  const node = document.createElement(tag);
  Object.assign(node, attrs);
  if (text !== undefined) node.textContent = text;
  return node;
}

function show(...nodes) {
  resultEl.replaceChildren(...nodes);
}

let latestRequest = 0;

function updateControls() {
  const n = charCount(textEl.value);
  countEl.textContent = `${n} / ${MAX_CHARS}`;
  countEl.classList.toggle("over", n > MAX_CHARS);
  submitEl.disabled = textEl.value.trim() === "" || n > MAX_CHARS;
}

// Contract §8: the queue is advisory; a flagged result shows it muted, never as urgent.
function renderQueue(queue, needsReview) {
  const name = QUEUE_NAMES[queue] ?? pretty(queue);
  const line = el("p", { className: "queue" });
  if (needsReview) {
    line.classList.add("muted");
    line.textContent = `Suggested queue: ${name}`;
  } else {
    const urgent = queue === "security";
    line.classList.toggle("urgent", urgent);
    line.append("Route to: ", el("strong", {}, urgent ? `${name} (urgent)` : name));
  }
  return line;
}

function renderEvidence(text, evidence) {
  const box = el("div", { className: "evidence" });
  if (!evidence.length) {
    box.append(el("p", { className: "why" }, "Why: no terms in this message supported the label."));
    return box;
  }
  box.append(el("p", { className: "why" }, `Why: ${evidence.join(" · ")}`));
  const quote = el("p", { className: "quote" });
  let pos = 0;
  for (const [start, end] of evidenceRanges(text, evidence)) {
    quote.append(text.slice(pos, start), el("mark", {}, text.slice(start, end)));
    pos = end;
  }
  quote.append(text.slice(pos));
  box.append(quote);
  return box;
}

function renderResult(data, text) {
  const card = el("div", { className: "card" });
  if (data.needs_review) {
    card.append(el("p", { className: "review", role: "status" },
      "Low confidence: route this message to a human agent."));
  }
  card.append(
    el("p", { className: "kicker" }, "Most likely intent"),
    el("p", { className: "top-label", title: data.label }, pretty(data.label)),
  );
  const bar = el("div", { className: "bar" });
  const fill = el("span");
  fill.style.width = pct(data.score);
  bar.append(fill);
  card.append(bar, el("span", { className: "pct" }, `${pct(data.score)} confidence`));
  card.append(renderQueue(data.queue, data.needs_review));
  card.append(renderEvidence(text, data.evidence));

  const alts = el("ul", { className: "alts" });
  for (const alt of data.top.slice(1)) {
    const li = el("li");
    li.append(el("span", { title: alt.label }, pretty(alt.label)), el("span", { className: "pct" }, pct(alt.score)));
    alts.append(li);
  }
  card.append(el("p", { className: "kicker", style: "margin-top:18px" }, "Runners-up"), alts);
  card.append(el("p", { className: "version" }, `Model: ${data.model_version}`));
  show(card);
}

async function classify(text) {
  const requestId = ++latestRequest;
  submitEl.disabled = true;
  resultEl.setAttribute("aria-busy", "true");
  show(el("p", { className: "loading" }, "Classifying…"));
  try {
    const res = await fetch("/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await res.json().catch(() => null);
    if (requestId !== latestRequest) return; // a newer request replaced this one
    if (!res.ok) {
      const message = data?.error?.message ?? `Request failed (HTTP ${res.status}).`;
      show(el("p", { className: "error", role: "alert" }, message));
      return;
    }
    renderResult(data, text);
  } catch {
    if (requestId === latestRequest) {
      show(el("p", { className: "error", role: "alert" }, "Could not reach the server. Is it running?"));
    }
  } finally {
    if (requestId === latestRequest) resultEl.removeAttribute("aria-busy");
    updateControls();
  }
}

async function checkHealth() {
  try {
    const res = await fetch("/health");
    const data = await res.json();
    if (data.model_loaded) {
      healthEl.textContent = `Model ready (${data.model_version})`;
      healthEl.className = "health ok";
    } else {
      healthEl.textContent = "Model not loaded. Predictions will fail until the server has a model.";
      healthEl.className = "health bad";
    }
  } catch {
    healthEl.textContent = "Server unreachable.";
    healthEl.className = "health bad";
  }
}

textEl.addEventListener("input", updateControls);
textEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && !submitEl.disabled) form.requestSubmit();
});
form.addEventListener("submit", (e) => {
  e.preventDefault();
  if (!submitEl.disabled) classify(textEl.value);
});
document.querySelectorAll(".chip").forEach((chip) =>
  chip.addEventListener("click", () => {
    textEl.value = chip.textContent;
    updateControls();
    classify(textEl.value);
  }),
);

updateControls();
checkHealth();
