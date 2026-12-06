"""Contract v1 black-box tests, authored before reading API implementation.

Only documented create_app arguments and HTTP behavior are used. Synthetic joblib
pipelines exercise load failures and inference faults without the ML deliverable.
Run from repository root: python -m pytest
"""
import hashlib
import json
import logging
import re
from pathlib import Path

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[2]
LABELS = json.loads((ROOT / "docs/contract-labels.json").read_text(encoding="utf-8"))
STUB = {
    "label": "card_arrival", "score": 0.6,
    "top": [
        {"label": "card_arrival", "score": 0.6},
        {"label": "card_delivery_estimate", "score": 0.3},
        {"label": "lost_or_stolen_card", "score": 0.1},
    ],
    "model_version": "stub-0",
    "needs_review": False,
    "queue": "cards",
    "evidence": ["card", "arrived"],
}


class ContractClassifier(LogisticRegression):
    """Controlled test double behind the documented sklearn pipeline format."""
    seen = []

    def __init__(self, labels=None, fail=False):
        super().__init__()
        self.labels = labels
        self.fail = fail
        self.classes_ = np.array(LABELS if labels is None else labels)
        self.coef_ = np.zeros((len(self.classes_), 4))
        self.intercept_ = np.zeros(len(self.classes_))
        self.n_features_in_ = 4

    def predict_proba(self, texts):
        if self.fail:
            raise RuntimeError("inference failure: " + ContractClassifier.seen[-1])
        scores = np.zeros((texts.shape[0], len(self.classes_)))
        scores[:, :3] = [0.612345, 0.287655, 0.1]
        return scores


class RecordingVectorizer(TfidfVectorizer):
    """Record raw input at the preprocessing boundary, before normalization."""
    def transform(self, raw_documents):
        ContractClassifier.seen.extend(raw_documents)
        return super().transform(raw_documents)


def controlled_pipeline(classifier):
    # v1.3 explanations require a real fitted analyzer and coefficient matrix.
    vectorizer = RecordingVectorizer(vocabulary=["alpha", "beta", "gamma", "delta"],
                                     use_idf=False, norm=None)
    vectorizer.fit(["alpha beta gamma delta"])
    return Pipeline([("tfidf", vectorizer), ("lr", classifier)])


def factory(**kwargs):
    # Lazy import keeps test collection possible before the API slice is present.
    from api.main import create_app
    return create_app(**kwargs)


@pytest.fixture
def client():
    with TestClient(factory(backend="stub"), raise_server_exceptions=False) as result:
        yield result


def assert_error(response, status, code, private_text=None):
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str)
    assert body["error"]["message"].strip()
    if private_text:
        assert private_text not in response.text


def assert_prediction(response, version):
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"label", "score", "top", "model_version", "needs_review", "queue", "evidence"}
    assert body["model_version"] == version
    assert type(body["needs_review"]) is bool
    assert body["label"] in LABELS
    assert type(body["queue"]) is str
    assert body["queue"] == routing_contract()["routes"][body["label"]]
    assert type(body["evidence"]) is list
    assert 0 <= len(body["evidence"]) <= 3
    assert all(type(term) is str and term for term in body["evidence"])
    assert len(set(body["evidence"])) == len(body["evidence"])
    assert len(body["top"]) == 3
    for item in body["top"]:
        assert set(item) == {"label", "score"}
        assert item["label"] in LABELS
        assert type(item["score"]) in (int, float)
        assert 0 <= item["score"] <= 1
        assert item["score"] == round(item["score"], 4)
    assert len({item["label"] for item in body["top"]}) == 3
    scores = [item["score"] for item in body["top"]]
    assert scores == sorted(scores, reverse=True)
    assert body["top"][0] == {"label": body["label"], "score": body["score"]}
    return body


def artifact(tmp_path, *, labels=None, fail=False):
    model = tmp_path / "model.joblib"
    meta = tmp_path / "model_meta.json"
    joblib.dump(controlled_pipeline(ContractClassifier(labels, fail)), model)
    metadata = {
        "model_version": "qa-controlled-1",
        "sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
        "labels": LABELS,
        "sklearn_version": "1.5.2",
        "review_threshold": 0.5,
        "extra_key": "allowed by contract",
    }
    meta.write_text(json.dumps(metadata), encoding="utf-8")
    return model, meta


def real_client(model, meta):
    return TestClient(factory(backend="joblib", model_path=str(model),
                              meta_path=str(meta)), raise_server_exceptions=False)


def test_health_stub(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok", "model_loaded": True, "model_version": "stub-0"
    }


@pytest.mark.parametrize("text", [
    "My card has not arrived.", "  MiXeD CASE  ", "卡在哪里？",
    "😀" * 1000, "x" * 1000, "x" + " " * 999,
])
def test_valid_input_and_exact_stub(client, text):
    assert assert_prediction(client.post("/predict", json={"text": text}), "stub-0") == STUB


def test_determinism(client):
    first = client.post("/predict", json={"text": "Where is my card?"}).json()
    assert all(client.post("/predict", json={"text": "Where is my card?"}).json()
               == first for _ in range(5))


@pytest.mark.parametrize("text", ["", " ", "\t\r\n", "\u2003\u3000", " " * 1001])
def test_empty_precedes_length(client, text):
    assert_error(client.post("/predict", json={"text": text}), 400, "empty_text")


@pytest.mark.parametrize("text", ["x" * 1001, "😀" * 1001, " " + "x" * 1000])
def test_raw_code_point_limit(client, text):
    # ensure_ascii=False avoids crossing the independent body-byte limit.
    response = client.post("/predict", content=json.dumps({"text": text}, ensure_ascii=False).encode(),
                           headers={"Content-Type": "application/json"})
    assert_error(response, 413, "text_too_long")


@pytest.mark.parametrize("value", [{}, {"text": None}, {"text": 1}, {"text": 1.2},
    {"text": True}, {"text": []}, {"text": {}}, {"text": "ok", "extra": 1},
    [], None, "text", 7])
def test_invalid_schema(client, value):
    response = client.post("/predict", content=json.dumps(value),
                           headers={"Content-Type": "application/json"})
    assert_error(response, 422, "validation_error")


@pytest.mark.parametrize("raw", [b"", b"{", b'{"text":}', b'{"text":"x"} trailing',
    b'{"text":"\xff"}', b'{"text":"\xc0\xaf"}', b'{"text":NaN}'])
def test_invalid_json_or_encoding(client, raw):
    # NaN is not JSON even though Python's json decoder accepts it by default.
    assert_error(client.post("/predict", content=raw,
        headers={"Content-Type": "application/json"}), 400, "invalid_request")


@pytest.mark.parametrize("content_type", [None, "text/plain", "application/x-www-form-urlencoded"])
def test_wrong_media_type(client, content_type):
    headers = {} if content_type is None else {"Content-Type": content_type}
    assert_error(client.post("/predict", content=b'{"text":"ok"}', headers=headers),
                 400, "invalid_request")


@pytest.mark.parametrize("raw", [b'{"text":"\\ud800"}', b'{"text":"\\udfff"}'])
def test_lone_surrogate(client, raw):
    assert_error(client.post("/predict", content=raw,
        headers={"Content-Type": "application/json"}), 400, "invalid_request")


def test_validation_precedes_surrogate(client):
    raw = b'{"text":"\\ud800","extra":true}'
    assert_error(client.post("/predict", content=raw,
        headers={"Content-Type": "application/json"}), 422, "validation_error")


def test_body_boundary_and_priority(client):
    raw = b'{"text":"ok"}'
    at_limit = raw + b" " * (16384 - len(raw))
    assert client.post("/predict", content=at_limit,
        headers={"Content-Type": "application/json"}).json() == STUB
    for body, headers in [
        (at_limit + b" ", {"Content-Type": "application/json"}),
        (b"\xff" * 16385, {"Content-Type": "text/plain"}),
        ('😀'.encode() * 4097, {"Content-Type": "application/json"}),
    ]:
        assert_error(client.post("/predict", content=body, headers=headers),
                     413, "payload_too_large")


@pytest.mark.parametrize("method,path,status,code", [
    ("get", "/does-not-exist", 404, "not_found"),
    ("get", "/predict", 405, "method_not_allowed"),
    ("post", "/health", 405, "method_not_allowed"),
])
def test_routing_errors(client, method, path, status, code):
    assert_error(getattr(client, method)(path), status, code)


def test_errors_do_not_echo_input(client, caplog):
    sentinel = "QA_PRIVATE_SENTINEL_4f7c"
    response = client.post("/predict", json={"text": sentinel, "extra": sentinel})
    assert_error(response, 422, "validation_error", sentinel)
    client.post("/predict", json={"text": sentinel})
    assert sentinel not in caplog.text


@pytest.mark.parametrize("fault", [
    "missing_model", "missing_meta", "bad_meta", "hash_mismatch",
    "corrupt_matching_hash", "meta_labels", "model_classes",
])
def test_load_failure_degrades_without_crash(tmp_path, fault):
    model, meta = artifact(tmp_path, labels=list(reversed(LABELS))
                           if fault == "model_classes" else None)
    metadata = json.loads(meta.read_text())
    if fault == "missing_model":
        model.unlink()
    elif fault == "missing_meta":
        meta.unlink()
    elif fault == "bad_meta":
        meta.write_text("{", encoding="utf-8")
    elif fault == "hash_mismatch":
        metadata["sha256"] = "0" * 64
    elif fault == "corrupt_matching_hash":
        model.write_bytes(b"not a joblib artifact")
        metadata["sha256"] = hashlib.sha256(model.read_bytes()).hexdigest()
    elif fault == "meta_labels":
        metadata["labels"] = list(reversed(LABELS))
    if fault not in {"missing_meta", "bad_meta"}:
        meta.write_text(json.dumps(metadata), encoding="utf-8")
    with real_client(model, meta) as degraded:
        health = degraded.get("/health")
        assert health.status_code == 200
        assert health.json() == {
            "status": "degraded", "model_loaded": False, "model_version": None
        }
        assert_error(degraded.post("/predict", json={"text": "card"}), 503, "model_not_loaded")
        assert_error(degraded.post("/predict", json={}), 422, "validation_error")
        assert_error(degraded.post("/predict", json={"text": ""}), 400, "empty_text")


def test_real_pipeline_raw_text_version_and_rounding(tmp_path):
    model, meta = artifact(tmp_path)
    ContractClassifier.seen.clear()
    raw = "  MiXeD\t卡 😀  "
    with real_client(model, meta) as loaded:
        assert loaded.get("/health").json() == {
            "status": "ok", "model_loaded": True, "model_version": "qa-controlled-1"
        }
        body = assert_prediction(loaded.post("/predict", json={"text": raw}), "qa-controlled-1")
        assert body["score"] == 0.6123
        # Prediction and explanation may each transform; every call receives raw text.
        assert ContractClassifier.seen
        assert all(value == raw for value in ContractClassifier.seen)
        assert loaded.post("/predict", json={"text": raw}).json() == body
        # Loaded once: disk damage after startup must not invalidate in-memory model.
        model.write_bytes(b"changed after startup")
        assert loaded.post("/predict", json={"text": raw}).json() == body


def test_internal_error_has_contract_shape(tmp_path, caplog):
    model, meta = artifact(tmp_path, fail=True)
    sentinel = "QA_PRIVATE_INFERENCE_591c"
    with real_client(model, meta) as loaded:
        assert_error(loaded.post("/predict", json={"text": sentinel}),
                     500, "internal_error", sentinel)
    assert sentinel not in caplog.text


def test_explicit_backend_overrides_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("MODEL_BACKEND", "joblib")
    monkeypatch.setenv("MODEL_PATH", str(tmp_path / "missing"))
    with TestClient(factory(backend="stub")) as explicit:
        assert explicit.get("/health").json()["model_version"] == "stub-0"


def test_metadata_path_io_failure_degrades(tmp_path):
    """Contract §6: an unreadable metadata path must not abort startup."""
    model, meta = artifact(tmp_path)
    meta.unlink()
    meta.mkdir()
    with real_client(model, meta) as degraded:
        assert degraded.get("/health").json() == {
            "status": "degraded", "model_loaded": False, "model_version": None
        }
        assert_error(degraded.post("/predict", json={"text": "card"}),
                     503, "model_not_loaded")


# v1.1 issue #20: authored before opening draft PR #21.
@pytest.mark.parametrize("threshold,expected", [
    (0.000001, False),
    (0.6122, False),
    (0.6123, False),  # equality: strict less-than, never <=
    (0.61231, True),  # displayed .6123 < threshold < raw .612345
    (0.7, True),
    (0.9999999999999999, True),
])
def test_v11_review_flag_uses_returned_score(tmp_path, threshold, expected):
    model, meta = artifact(tmp_path)
    metadata = json.loads(meta.read_text(encoding="utf-8"))
    metadata["review_threshold"] = threshold
    meta.write_text(json.dumps(metadata), encoding="utf-8")
    with real_client(model, meta) as loaded:
        body = assert_prediction(loaded.post("/predict", json={"text": "card"}), "qa-controlled-1")
        assert body["label"] == LABELS[0]
        assert body["score"] == 0.6123
        assert body["needs_review"] is expected
        assert body["needs_review"] is (body["score"] < threshold)


@pytest.mark.parametrize("threshold", [
    None, False, True, 0, 1, -0.01, 1.01, "0.5", [], {},
    float("nan"), float("inf"), float("-inf"),
])
def test_v11_invalid_review_threshold_degrades(tmp_path, threshold):
    model, meta = artifact(tmp_path)
    metadata = json.loads(meta.read_text(encoding="utf-8"))
    metadata["review_threshold"] = threshold
    meta.write_text(json.dumps(metadata), encoding="utf-8")
    with real_client(model, meta) as degraded:
        health = degraded.get("/health")
        assert health.status_code == 200
        assert health.json() == {
            "status": "degraded", "model_loaded": False, "model_version": None
        }
        assert_error(degraded.post("/predict", json={"text": "card"}), 503, "model_not_loaded")


def test_v11_missing_review_threshold_degrades(tmp_path):
    model, meta = artifact(tmp_path)
    metadata = json.loads(meta.read_text(encoding="utf-8"))
    del metadata["review_threshold"]
    meta.write_text(json.dumps(metadata), encoding="utf-8")
    with real_client(model, meta) as degraded:
        assert degraded.get("/health").json() == {
            "status": "degraded", "model_loaded": False, "model_version": None
        }
        assert_error(degraded.post("/predict", json={"text": "card"}), 503, "model_not_loaded")


def test_v11_threshold_is_loaded_once(tmp_path):
    model, meta = artifact(tmp_path)
    with real_client(model, meta) as loaded:
        first = assert_prediction(loaded.post("/predict", json={"text": "card"}), "qa-controlled-1")
        assert first["needs_review"] is False
        metadata = json.loads(meta.read_text(encoding="utf-8"))
        metadata["review_threshold"] = 0.9
        meta.write_text(json.dumps(metadata), encoding="utf-8")
        assert loaded.post("/predict", json={"text": "card"}).json() == first
    with real_client(model, meta) as restarted:
        second = assert_prediction(restarted.post("/predict", json={"text": "card"}), "qa-controlled-1")
        assert second["needs_review"] is True
        assert {k: v for k, v in first.items() if k != "needs_review"} == {
            k: v for k, v in second.items() if k != "needs_review"
        }


# v1.2: derived from binding-text PR #30 BEFORE reading application PR #31.
QUEUES = {
    "security", "cards", "card_payments", "transfers",
    "top_ups", "cash_atm", "currency_exchange", "account",
}


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        assert key not in result, "Duplicate JSON key: " + key
        result[key] = value
    return result


def routing_contract():
    return json.loads((ROOT / "docs/routing.json").read_text(encoding="utf-8"),
                      object_pairs_hook=unique_json_object)


def test_v12_routing_file_exact_coverage():
    data = routing_contract()
    assert {"queues", "routes"} <= data.keys()
    assert isinstance(data["queues"], list)
    assert len(data["queues"]) == len(set(data["queues"])) == 8
    assert set(data["queues"]) == QUEUES
    assert isinstance(data["routes"], dict)
    assert len(data["routes"]) == 77
    assert set(data["routes"]) == set(LABELS)
    assert all(type(q) is str and q in QUEUES for q in data["routes"].values())
    assert data["routes"]["card_arrival"] == "cards"
    assert data["routes"]["lost_or_stolen_card"] == "security"


class RoutingClassifier(ContractClassifier):
    """Independent synthetic model makes every contract label the top prediction."""

    def __init__(self, target_label):
        self.target_label = target_label
        super().__init__()

    def predict_proba(self, texts):
        i = LABELS.index(self.target_label)
        scores = np.zeros((texts.shape[0], len(LABELS)))
        scores[:, i] = 0.6
        scores[:, (i + 1) % len(LABELS)] = 0.3
        scores[:, (i + 2) % len(LABELS)] = 0.1
        return scores


@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("threshold,review", [(0.5, False), (0.7, True)])
def test_v12_queue_for_every_top_label_independent_of_review(tmp_path, label, threshold, review):
    model, meta = artifact(tmp_path)
    joblib.dump(controlled_pipeline(RoutingClassifier(label)), model)
    metadata = json.loads(meta.read_text(encoding="utf-8"))
    metadata["sha256"] = hashlib.sha256(model.read_bytes()).hexdigest()
    metadata["review_threshold"] = threshold
    meta.write_text(json.dumps(metadata), encoding="utf-8")
    with real_client(model, meta) as loaded:
        body = assert_prediction(loaded.post("/predict", json={"text": "routing fixture"}),
                                 "qa-controlled-1")
        assert body["label"] == label
        assert body["score"] == 0.6
        assert body["top"] == [
            {"label": label, "score": 0.6},
            {"label": LABELS[(LABELS.index(label) + 1) % len(LABELS)], "score": 0.3},
            {"label": LABELS[(LABELS.index(label) + 2) % len(LABELS)], "score": 0.1},
        ]
        assert body["needs_review"] is review
        assert body["queue"] == routing_contract()["routes"][label]


# v1.3: binding-text PR #36; authored BEFORE opening ML #35 or API/UI source.
def explanation_artifact(tmp_path, *, threshold=0.1, bad_shape=False):
    model, meta = artifact(tmp_path)
    vectorizer = TfidfVectorizer(vocabulary=["alpha", "beta", "gamma", "delta"],
                                use_idf=False, norm=None, ngram_range=(1, 2))
    vectorizer.fit(["alpha beta gamma delta"])
    classifier = LogisticRegression()
    classifier.classes_ = np.array(LABELS)
    classifier.coef_ = np.zeros((77, 4))
    classifier.coef_[LABELS.index("card_arrival")] = [1, 2, 2, -1]
    classifier.intercept_ = np.zeros(77)
    classifier.intercept_[LABELS.index("card_arrival")] = 8
    classifier.n_features_in_ = 4
    if bad_shape:
        # Keep predict_proba valid so the shape error is isolated to explanation.
        classifier = ContractClassifier()
        classifier.coef_ = np.zeros((77, 3))
    joblib.dump(Pipeline([("tfidf", vectorizer), ("lr", classifier)]), model)
    metadata = json.loads(meta.read_text(encoding="utf-8"))
    metadata["sha256"] = hashlib.sha256(model.read_bytes()).hexdigest()
    metadata["review_threshold"] = threshold
    meta.write_text(json.dumps(metadata), encoding="utf-8")
    return model, meta


@pytest.mark.parametrize("threshold,review", [(0.1, False), (0.99999999, True)])
def test_v13_api_returns_top_label_evidence_independent_of_review(tmp_path, caplog,
                                                                 threshold, review):
    model, meta = explanation_artifact(tmp_path, threshold=threshold)
    caplog.set_level(logging.INFO)
    raw = "ALPHA, BETA; GAMMA DELTA"
    with real_client(model, meta) as loaded:
        first = assert_prediction(loaded.post("/predict", json={"text": raw}),
                                  "qa-controlled-1")
        assert first["label"] == "card_arrival"
        assert first["evidence"] == ["beta", "gamma", "alpha"]
        assert first["needs_review"] is review
        assert first["queue"] == "cards"
        assert loaded.post("/predict", json={"text": raw}).json() == first
    assert raw not in caplog.text
    assert all(term not in caplog.text for term in first["evidence"])


def test_v13_api_oov_has_empty_evidence(tmp_path):
    model, meta = explanation_artifact(tmp_path)
    with real_client(model, meta) as loaded:
        body = assert_prediction(loaded.post("/predict", json={"text": "unseenword"}),
                                 "qa-controlled-1")
        assert body["evidence"] == []


def test_v13_coefficient_mismatch_safe_internal_error(tmp_path, caplog):
    model, meta = explanation_artifact(tmp_path, bad_shape=True)
    caplog.set_level(logging.INFO)
    sentinel = "QA_PRIVATE_EXPLANATION_731e"
    with real_client(model, meta) as loaded:
        assert loaded.get("/health").json()["model_loaded"] is True
        assert_error(loaded.post("/predict", json={"text": sentinel}),
                     500, "internal_error", sentinel)
    assert sentinel not in caplog.text


# v1.4: authored from #44 BEFORE reading draft batch implementation #45.
BATCH = "/predict/batch"


def batch_error(response, status, code, index=None):
    assert_error(response, status, code)
    message = response.json()["error"]["message"]
    if index is None:
        assert "texts[" not in message
    else:
        assert message.startswith(f"texts[{index}]: ")


@pytest.mark.parametrize("texts", [
    ["one"], ["same"] * 100, ["  MiXeD  ", "卡 😀", "  MiXeD  "],
    ["😀" * 1000], ["x" * 1000] * 100,
])
def test_v14_stub_exact_parity_order_duplicates(client, texts):
    raw = json.dumps({"texts": texts}, ensure_ascii=False).encode()
    response = client.post(BATCH, content=raw, headers={"Content-Type": "application/json"})
    assert response.status_code == 200, response.text
    assert response.json() == {"results": [
        client.post("/predict", json={"text": text}).json() for text in texts
    ]}
    assert response.json()["results"] == [STUB] * len(texts)


@pytest.mark.parametrize("value", [
    None, [], "x", 7, {}, {"text": "x"}, {"texts": None}, {"texts": "x"},
    {"texts": {}}, {"texts": []}, {"texts": ["x"] * 101},
    {"texts": ["x"], "extra": 1},
])
def test_v14_envelope_errors_unindexed(client, value):
    response = client.post(BATCH, content=json.dumps(value),
                           headers={"Content-Type": "application/json"})
    batch_error(response, 422, "validation_error")


@pytest.mark.parametrize("item,status,code", [
    (None,422,"validation_error"), (True,422,"validation_error"),
    (1,422,"validation_error"), ([],422,"validation_error"), ({},422,"validation_error"),
    ("",400,"empty_text"), (" \t\n",400,"empty_text"),
    (" " * 1001,400,"empty_text"), ("x" * 1001,413,"text_too_long"),
    ("😀" * 1001,413,"text_too_long"), ("\ud800",400,"invalid_request"),
])
def test_v14_indexed_item_errors(client, item, status, code):
    batch_error(client.post(BATCH, content=json.dumps({"texts": ["ok", item]}),
        headers={"Content-Type": "application/json"}), status, code, 1)


@pytest.mark.parametrize("texts,status,code,index", [
    (["", 1],400,"empty_text",0),
    (["x" * 1001, None],413,"text_too_long",0),
    (["ok", "\ud800", ""],400,"invalid_request",1),
])
def test_v14_first_item_failure_wins(client, texts, status, code, index):
    batch_error(client.post(BATCH, content=json.dumps({"texts": texts}),
        headers={"Content-Type": "application/json"}),status,code,index)


@pytest.mark.parametrize("raw", [
    b"", b"{", b'{"texts":["\xff"]}', b'{"texts":[NaN]}',
    b'{"texts":[Infinity]}', b'{"texts":["x"]} trailing',
])
def test_v14_bad_json_utf8(client, raw):
    batch_error(client.post(BATCH, content=raw,
        headers={"Content-Type": "application/json"}),400,"invalid_request")


@pytest.mark.parametrize("media", [None, "text/plain"])
def test_v14_wrong_media(client, media):
    headers = {} if media is None else {"Content-Type": media}
    batch_error(client.post(BATCH,content=b'{"texts":["x"]}',headers=headers),
                400,"invalid_request")


def test_v14_body_boundary_and_single_endpoint_cap(client):
    raw = b'{"texts":["ok"]}'
    at_limit = raw + b" " * (131072-len(raw))
    assert client.post(BATCH,content=at_limit,
        headers={"Content-Type":"application/json"}).json() == {"results":[STUB]}
    for body in [at_limit+b" ", b"\xff"*131073]:
        batch_error(client.post(BATCH,content=body,
            headers={"Content-Type":"text/plain"}),413,"payload_too_large")
    # Valid per-item lengths can still exceed the independent UTF-8 body cap.
    body=json.dumps({"texts":["😀"*1000]*100},ensure_ascii=False).encode()
    batch_error(client.post(BATCH,content=body,
        headers={"Content-Type":"application/json"}),413,"payload_too_large")
    single=b'{"text":"ok"}'+b" "*16384
    assert_error(client.post("/predict",content=single,
        headers={"Content-Type":"application/json"}),413,"payload_too_large")


def test_v14_validate_all_before_inference(tmp_path):
    model,meta=artifact(tmp_path,fail=True)
    ContractClassifier.seen.clear()
    with real_client(model,meta) as loaded:
        batch_error(loaded.post(BATCH,json={"texts":["valid", ""]}),
                    400,"empty_text",1)
    assert ContractClassifier.seen == []


def test_v14_degraded_after_validation(tmp_path):
    with real_client(tmp_path/"absent",tmp_path/"absent-meta") as loaded:
        batch_error(loaded.post(BATCH,json={"texts":["valid"]}),503,"model_not_loaded")
        batch_error(loaded.post(BATCH,json={"texts":["valid",""]}),400,"empty_text",1)


def test_v14_real_parity_privacy_and_determinism(tmp_path,caplog):
    model,meta=explanation_artifact(tmp_path)
    texts=["ALPHA beta gamma","delta","ALPHA beta gamma","unseenword"]
    caplog.set_level(logging.INFO)
    with real_client(model,meta) as loaded:
        singles=[assert_prediction(loaded.post("/predict",json={"text":t}),
                                   "qa-controlled-1") for t in texts]
        first=loaded.post(BATCH,json={"texts":texts})
        assert first.status_code==200,first.text
        assert first.json()=={"results":singles}
        assert loaded.post(BATCH,json={"texts":texts}).json()==first.json()
    assert all(t not in caplog.text for t in texts)
    assert all(term not in caplog.text for b in singles for term in b["evidence"])


def test_v14_inference_failure_no_partials_no_echo(tmp_path,caplog):
    model,meta=artifact(tmp_path,fail=True)
    sentinel="QA_PRIVATE_BATCH_FAILURE_6821"
    caplog.set_level(logging.INFO)
    with real_client(model,meta) as loaded:
        response=loaded.post(BATCH,json={"texts":[sentinel,"valid"]})
        batch_error(response,500,"internal_error")
        assert sentinel not in response.text
    assert sentinel not in caplog.text


# Source-review follow-up: isolate a failure after one successful item.
class BatchFaultClassifier(ContractClassifier):
    def predict_proba(self, texts):
        if "QA_PRIVATE_SECOND_ITEM" in ContractClassifier.seen[-1]:
            raise RuntimeError(ContractClassifier.seen[-1])
        return super().predict_proba(texts)


def test_v14_failure_log_identifies_second_item(tmp_path, caplog):
    model, meta = artifact(tmp_path)
    joblib.dump(controlled_pipeline(BatchFaultClassifier()), model)
    metadata = json.loads(meta.read_text(encoding="utf-8"))
    metadata["sha256"] = hashlib.sha256(model.read_bytes()).hexdigest()
    meta.write_text(json.dumps(metadata), encoding="utf-8")
    caplog.set_level(logging.INFO)
    sentinel = "QA_PRIVATE_SECOND_ITEM"
    with real_client(model, meta) as loaded:
        batch_error(loaded.post(BATCH,json={"texts":["alpha",sentinel]}),
                    500,"internal_error")
    failure_logs = " ".join(r.getMessage() for r in caplog.records
                            if r.levelno >= logging.ERROR)
    assert "RuntimeError" in failure_logs
    assert re.search(r"(?:index|item)\s*[:=]?\s*1\b|(?:texts|batch)\[1\]",
                     failure_logs), failure_logs
    assert sentinel not in caplog.text
