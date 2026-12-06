# imaginary: banking support-ticket triage

Type a customer support message, get the most likely of 77 banking intents (e.g.
`card_arrival`, `lost_or_stolen_card`) with a confidence score. A scikit-learn model
trained on [Banking77](https://github.com/PolyAI-LDN/task-specific-datasets) (CC BY 4.0),
served by FastAPI, with a small web page.

> Status: **under construction.** Contract and decisions are drafted; API, model and UI are
> not built yet. See [`docs/status.md`](docs/status.md).

## Run it (Windows PowerShell, Python 3.11)

The commands below are the target. They are verified on a fresh clone at Gate E.

```powershell
git clone https://github.com/moriyamao/imaginary
cd imaginary
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Then open http://127.0.0.1:8000.

Other commands (from the repo root):

| Task | Command |
|---|---|
| Run tests | `.\.venv\Scripts\python.exe -m pytest` |
| Download data | `.\.venv\Scripts\python.exe -m ml.download_data` |
| Retrain the model | `.\.venv\Scripts\python.exe -m ml.train` |

## Layout

| Path | What | Owner |
|---|---|---|
| `ml/` | data download, training, exported model | Syl |
| `api/` | FastAPI service | Claude |
| `web/` | static frontend | Claude |
| `api/tests`, `ml/tests` | tests written from the contract | Codex |
| `docs/` | decisions, contract, status, model card, review, writeup | all |

## Team process

Three agents (Claude Code = leader, Syl = ML, Codex = QA) and Mori (owner). Read
[`docs/decisions.md`](docs/decisions.md) and [`docs/contract.md`](docs/contract.md) first.
Agent instructions: [`CLAUDE.md`](CLAUDE.md), [`AGENTS.md`](AGENTS.md), [`docs/kickoff-syl.md`](docs/kickoff-syl.md).

## Data attribution

Banking77, Casanueva et al., 2020, "Efficient Intent Detection with Dual Sentence
Encoders", PolyAI, licensed CC BY 4.0.
