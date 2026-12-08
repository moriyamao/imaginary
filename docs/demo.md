# Demo: 3-minute walkthrough

Prerequisite: the README setup (venv + `pip install -r requirements-dev.txt`).

## 0. Start (10 s)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1
```

The script uses the first free port from 8000 up and checks that the model loaded. It prints
the showcase below in the terminal, opens the browser, and stops the server when you press
Enter.

## 1. Single message (60 s)

Click the example **"I was charged twice for the same coffee"**.

- **Intent:** *Transaction charged twice*, 99.9%. It routes to **Card payments**.
- **Why:** `twice · charged twice · same`, highlighted in the message. These are the words that
  pushed the model toward this label, taken straight from its weights.

Then type **"someone stole my phone"**. It routes to **Security (urgent)** in red.

## 2. When the model isn't sure (40 s)

Type **"Someone used my card in another country and I don't recognise the payment"**.

- Confidence is only about 20%, so the amber banner says **"Low confidence: route this message
  to a human agent."** The queue is shown only as a muted *suggestion*, even though it's
  security: human review comes first.
- Point to keep in mind: there's no "none of these" class. The review flag is the safety net,
  and it caught 94.1% of an out-of-scope benchmark (CLINC150).

Under any result, **Was this right?** records feedback. Click **No** and the runners-up are
offered first. Only the labels are stored unless the operator opts in to keeping the message.

## 3. Batch triage (50 s)

Scroll to **Batch triage**, paste a few messages (one per line), and click **Run batch**. You
get a table with flagged rows highlighted, and **Download results (.csv)** exports it. Cells
that start with `= + - @` are prefixed so spreadsheets don't run them as formulas.

## 4. Close (20 s)

- 77 banking intents, macro-F1 **0.891** on the single official test run (majority baseline about 0.0003).
- 415 Python + 45 JavaScript tests on Windows CI, plus a container smoke test; a fresh clone runs from the README alone.
- Honest limits: scores are underconfident on held-out data (shown ~72% when right 88% of the
  time); English only; one label per message. Contractions are split by the tokenizer, so
  evidence can read `don` or `hasn`.

## Talking points if asked

- **Why not a bigger model?** TF-IDF + logistic regression cleared the 0.85 bar on the first try,
  trains in under a minute, and is explainable term by term.
- **Why wasn't calibration fixed?** It was tried (v1.5). It fixed calibration but weakened the
  out-of-scope safety net below a gate set in advance, so it wasn't shipped (D15).
