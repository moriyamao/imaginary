"""Run the preregistered #51 temperature-scaling experiment (evaluation only)."""

from hashlib import sha256
from io import BytesIO
import json
import sys

import joblib
import numpy as np
import scipy
from scipy.special import logsumexp
import sklearn
from sklearn.model_selection import StratifiedGroupKFold
from threadpoolctl import threadpool_limits

from ml.calibration import THRESHOLD, load_train, summarize
from ml.download_data import ROOT
from ml.oos_eval import CLINC_COMMIT, CLINC_SHA256, MODEL_SHA256, load_oos
from ml.train import SEED, fit, key, make_pipeline

UNITS = 10_000
FOLDS = 5


def center(logits, n_rows, n_classes):
    logits = np.asarray(logits, dtype=np.float64)
    if (logits.shape != (n_rows, n_classes) or not np.isfinite(logits).all()
            or np.any(np.abs(logits) > 1e100)):
        raise ValueError("Unexpected logit shape, nonfinite value, or magnitude above 1e100.")
    return logits - logits.max(axis=1, keepdims=True)


def distribution(centered, beta):
    z = centered * beta
    lp = z - logsumexp(z, axis=1, keepdims=True)
    with np.errstate(under="ignore"):
        p = np.exp(lp)
    if not np.isfinite(lp).all() or not np.isfinite(p).all() or not np.allclose(
        p.sum(axis=1), 1, rtol=0, atol=1e-12
    ):
        raise ValueError("Nonfinite or nonnormalized softmax.")
    return lp, p


def fit_beta(centered, y):
    true_logits = centered[np.arange(len(y)), y]

    def derivative(beta):
        _, p = distribution(centered, beta)
        value = np.mean(np.sum(p * centered, axis=1) - true_logits)
        if not np.isfinite(value):
            raise ValueError("Nonfinite temperature derivative.")
        return value

    lo, hi = 0.05, 20.0
    dlo, dhi = derivative(lo), derivative(hi)
    if dlo == 0 and dhi == 0:
        return 1.0
    if dlo >= 0:
        return lo
    if dhi <= 0:
        return hi
    for _ in range(96):
        if hi - lo <= 1e-10:
            return (lo + hi) / 2
        mid = (lo + hi) / 2
        if derivative(mid) < 0:
            lo = mid
        else:
            hi = mid
    raise ValueError("Temperature bisection did not converge.")


def top_three(p):
    return np.argsort(-p, axis=1, kind="stable")[:, :3]


def score_units(p, top):
    return np.array(
        [round(round(float(v), 4) * UNITS) for v in p[np.arange(len(top)), top[:, 0]]],
        dtype=int,
    )


def observations(centered, beta):
    lp, p = distribution(centered, beta)
    top = top_three(p)
    return lp, top, score_units(p, top)


def cutoff(scores, correct):
    def tails(x):
        return np.bincount(x, minlength=UNITS + 1)[::-1].cumsum()[::-1]

    counts, hits = tails(scores), tails(scores[correct])
    qualifying = np.flatnonzero((counts > 0) & (hits * 20 >= counts * 19))
    return next((int(i) for i in qualifying if 0 < i < UNITS), None)


def select(centered, y):
    beta = fit_beta(centered, y)
    _, raw_top, raw = observations(centered, 1.0)
    _, cal_top, cal = observations(centered, beta)
    return beta, cutoff(raw, raw_top[:, 0] == y), cutoff(cal, cal_top[:, 0] == y)


def predict(model, x, labels):
    if model.classes_.tolist() != labels:
        raise ValueError("Fitted pipeline does not have all contract classes in contract order.")
    logits = center(model.decision_function(x), len(x), len(labels))
    p = model.predict_proba(x)
    _, raw = distribution(logits, 1.0)
    if not np.allclose(raw, p, atol=1e-14, rtol=1e-12) or not np.array_equal(
        top_three(raw), top_three(p)
    ):
        raise ValueError("T=1 does not reproduce the existing probability/rank behavior.")
    return logits


def splits(x, y, groups):
    cv = StratifiedGroupKFold(n_splits=FOLDS, shuffle=True, random_state=SEED)
    for tr, va in cv.split(x, y, groups):
        if set(groups[tr]) & set(groups[va]):
            raise ValueError("Group leakage.")
        yield tr, va


def fit_fold(x, y, labels, tr, va):
    model = fit(make_pipeline("word"), x[tr].tolist(), [labels[i] for i in y[tr]])
    return predict(model, x[va].tolist(), labels)


def seen_once(seen):
    if not np.all(seen == 1):
        raise ValueError("Missing or repeated OOF predictions.")


def policy(accepted, correct):
    if accepted is None:
        return None
    count = int(accepted.sum())
    errors = int((~correct).sum())
    caught = int((~accepted & ~correct).sum())
    hits = int((accepted & correct).sum())
    return {"accepted": count, "accepted_correct": hits,
            "accepted_accuracy": hits / count if count else None,
            "coverage": count / len(correct), "errors": errors, "errors_caught": caught,
            "error_capture": caught / errors if errors else None}


def mark(scores, threshold):
    return None if threshold is None else scores >= threshold


def oos_guard(labels, beta, raw_t, cal_t):
    payload = (ROOT / "ml" / "artifacts" / "model.joblib").read_bytes()
    if sha256(payload).hexdigest() != MODEL_SHA256:
        raise ValueError("Frozen joblib hash mismatch.")
    model = joblib.load(BytesIO(payload))
    texts = load_oos()
    z = predict(model, texts, labels)
    _, _, raw = observations(z, 1.0)
    _, _, cal = observations(z, beta)

    def flags(scores, threshold):
        return None if threshold is None else int(np.count_nonzero(scores < threshold))

    return {"n": len(texts), "temperature": 1 / beta,
            "raw_cutoff_units": raw_t, "cal_cutoff_units": cal_t,
            "shipped_raw_flags": flags(raw, round(THRESHOLD * UNITS)),
            "rederived_raw_flags": flags(raw, raw_t),
            "calibrated_flags": flags(cal, cal_t),
            "clinc_commit": CLINC_COMMIT, "clinc_sha256": CLINC_SHA256,
            "model_sha256": MODEL_SHA256}


def evaluate():
    if sys.version_info[:2] != (3, 11) or (sklearn.__version__, joblib.__version__) != ("1.5.2", "1.4.2"):
        raise ValueError("Use Python 3.11 and the pinned requirements.")
    labels = json.loads((ROOT / "docs" / "contract-labels.json").read_text(encoding="utf-8"))
    if len(labels) != 77 or labels != sorted(set(labels)):
        raise ValueError("Unexpected contract label order.")
    texts, target = load_train()
    lookup = {label: i for i, label in enumerate(labels)}
    x = np.array(texts, dtype=object)
    y = np.array([lookup[label] for label in target])
    groups = np.array([key(t) for t in texts], dtype=object)
    raw_logits = np.empty((len(x), len(labels)))
    outer_seen = np.zeros(len(x), dtype=int)
    raw_scores, cal_scores = np.empty(len(x), int), np.empty(len(x), int)
    raw_lp, cal_lp = np.empty(len(x)), np.empty(len(x))
    raw_top, cal_top = np.empty((len(x), 3), int), np.empty((len(x), 3), int)
    raw_keep, cal_keep = np.zeros(len(x), bool), np.zeros(len(x), bool)
    fold_report = []
    with threadpool_limits(limits=1):
        for tr, va in splits(x, y, groups):
            inner_seen = np.zeros(len(tr), int)
            inner = np.empty((len(tr), len(labels)))
            for it, iv in splits(x[tr], y[tr], groups[tr]):
                inner[iv] = fit_fold(x, y, labels, tr[it], tr[iv])
                inner_seen[iv] += 1
            seen_once(inner_seen)
            beta, rt, ct = select(inner, y[tr])
            z = fit_fold(x, y, labels, tr, va)
            outer_seen[va] += 1
            raw_logits[va] = z
            rlp, raw_top[va], raw_scores[va] = observations(z, 1.0)
            clp, cal_top[va], cal_scores[va] = observations(z, beta)
            ids = np.arange(len(va))
            raw_lp[va], cal_lp[va] = rlp[ids, y[va]], clp[ids, y[va]]
            rk, ck = mark(raw_scores[va], rt), mark(cal_scores[va], ct)
            if rk is not None:
                raw_keep[va] = rk
            if ck is not None:
                cal_keep[va] = ck
            fold_report.append({"fold": len(fold_report) + 1, "fit": len(tr), "outer": len(va),
                                "temperature": 1 / beta, "raw_cutoff_units": rt, "cal_cutoff_units": ct,
                                "raw_accepted": None if rk is None else int(rk.sum()),
                                "cal_accepted": None if ck is None else int(ck.sum())})
        seen_once(outer_seen)
        # The same predeclared five-way OOF logits also fit the OOS candidate; do not
        # choose from the five fold-specific temperatures or use the outer results to tune.
        oo_beta, oo_raw_t, oo_cal_t = select(raw_logits, y)
        oos = oos_guard(labels, oo_beta, oo_raw_t, oo_cal_t)
    raw_correct, cal_correct = raw_top[:, 0] == y, cal_top[:, 0] == y
    raw_nll, cal_nll = float(-raw_lp.mean()), float(-cal_lp.mean())
    raw_ece = summarize(raw_scores / UNITS, raw_correct)["ece"]
    cal_ece = summarize(cal_scores / UNITS, cal_correct)["ece"]
    raw_qualified = all(f["raw_cutoff_units"] is not None for f in fold_report)
    cal_qualified = all(f["cal_cutoff_units"] is not None for f in fold_report)
    raw_p = policy(raw_keep if raw_qualified else None, raw_correct)
    cal_p = policy(cal_keep if cal_qualified else None, cal_correct)
    top_changed = int(np.any(raw_top != cal_top, axis=1).sum())
    gates = {
        "qualifying_cutoffs": raw_qualified and cal_qualified and oo_raw_t is not None and oo_cal_t is not None,
        "nll_strictly_lower": cal_nll < raw_nll,
        "ece_drop_at_least_0_05": raw_ece - cal_ece >= 0.05,
        "accepted_accuracy_and_nonempty_folds": cal_p is not None
        and all(f["cal_accepted"] for f in fold_report)
        and cal_p["accepted_correct"] * 20 >= cal_p["accepted"] * 19,
        "coverage_loss_at_most_2_pp": raw_p is not None and cal_p is not None
        and (raw_p["accepted"] - cal_p["accepted"]) * 50 <= len(y),
        "identical_top_order": top_changed == 0,
        "oos_flag_rate_at_least_91_1_pct": oos["calibrated_flags"] is not None
        and oos["calibrated_flags"] * 1000 >= 911 * oos["n"],
    }
    return {"n": len(x), "seed": SEED, "groups": len(set(groups)),
            "versions": {"python": sys.version.split()[0], "sklearn": sklearn.__version__,
                         "numpy": np.__version__, "scipy": scipy.__version__, "joblib": joblib.__version__},
            "folds": fold_report,
            "raw": {"nll": raw_nll, "ece": raw_ece, "policy": raw_p,
                    "shipped_cutoff_policy": policy(mark(raw_scores, round(THRESHOLD * UNITS)), raw_correct)},
            "calibrated": {"nll": cal_nll, "ece": cal_ece, "policy": cal_p},
            "top_order_changed_rows": top_changed, "oos": oos, "gates": gates,
            "all_gates_pass": all(gates.values())}


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, allow_nan=False))

