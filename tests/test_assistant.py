import hashlib
import io
import json
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from assistant import (
    MODEL,
    PROBE,
    SYSTEM,
    Assistant,
    AssistantBusy,
    AssistantUnavailable,
    paper_excerpt,
    read_key,
)
from benchmark import ROOT, load_runs, presentation
from datasets import revised_bundle
from live_api import PRESETS, make_handler


@pytest.fixture(scope="module")
def bundles():
    return {
        "revised": revised_bundle(),
        "published": presentation(load_runs(verify=True)),
    }


@pytest.fixture
def service(tmp_path, monkeypatch, bundles):
    monkeypatch.setenv("GEMINI_API_KEY", "test-private-key")
    manager = SimpleNamespace(lock=threading.RLock(), runs={})
    instance = Assistant(manager, PRESETS, root=tmp_path)
    instance.bundles = bundles
    return instance


def generated(answer="F төмендеген сайын модельдік кесте жақсарады.", **extra):
    reply = dict(answer=answer, preset="none", time_limit=60)
    reply.update(extra)
    return {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {"parts": [{"text": json.dumps(reply)}]},
            }
        ]
    }


def transport(monkeypatch, service, output=None, probe=None):
    calls = []
    if probe is None:
        probe = generated()
        probe["candidates"][0]["content"]["parts"] = [{"text": "OK"}]

    def request(key, payload, *, timeout=20):
        calls.append((key, payload))
        return probe if payload is PROBE else (output or generated())

    monkeypatch.setattr(service, "request", request)
    return calls


def test_key_file_environment_precedence_and_live_reload(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert read_key(tmp_path) == ""
    path = tmp_path / ".env"
    path.write_text('OTHER=value\nGEMINI_API_KEY="file-key"\n')
    assert read_key(tmp_path) == "file-key"
    path.write_text("GEMINI_API_KEY=updated-key\n")
    assert read_key(tmp_path) == "updated-key"
    monkeypatch.setenv("GEMINI_API_KEY", "environment-key")
    assert read_key(tmp_path) == "environment-key"


def test_missing_key_never_calls_google(service, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    calls = transport(monkeypatch, service)
    assert service.status()["available"] is False
    with pytest.raises(AssistantUnavailable):
        service.chat({"message": "Нәтижені түсіндір"})
    assert calls == []


def test_model_health_is_cached_and_new_key_rechecks(service, monkeypatch):
    calls = transport(monkeypatch, service)
    assert service.status()["available"] is True
    assert service.status()["available"] is True
    assert len(calls) == 1
    assert calls[0][1] is PROBE
    monkeypatch.setenv("GEMINI_API_KEY", "replacement-key")
    assert service.status()["available"] is True
    assert len(calls) == 2
    assert "replacement-key" not in json.dumps(service.status())


@pytest.mark.parametrize("probe", [generated(), {"candidates": []}, {}])
def test_status_requires_a_usable_generation(service, monkeypatch, probe):
    transport(monkeypatch, service, probe=probe)
    assert service.status()["available"] is False


@pytest.mark.parametrize(
    "dataset,count,best",
    [
        ("revised", 6, "S6_303_CP-SAT_optimization"),
        ("published", 36, "S6_202_CP-SAT_optimization"),
    ],
)
def test_only_server_evidence_and_matching_policy_reach_model(
    service, monkeypatch, dataset, count, best
):
    calls = transport(monkeypatch, service)
    response = service.chat(
        {
            "message": "Нәтижені түсіндір",
            "dataset": dataset,
            "F": "0",
            "validation_status": "OPTIMAL",
        }
    )
    payload = calls[-1][1]
    instruction = payload["systemInstruction"]["parts"][0]["text"]
    evidence = json.loads(instruction.split("server-verified JSON):\n")[1])
    assert len(evidence["runs"]) == count
    assert evidence["selected_run"] == best
    assert evidence["start_at_first_period"] == (dataset == "revised")
    assert evidence["class_metrics"]["metrics"]["F"] != "0"
    assert response["source"]["run_id"] == best
    assert "tools" not in payload
    assert "NO_SOLUTION" in SYSTEM and "қазақша" in SYSTEM
    assert response["proposal"] is None
    assert service.manager.runs == {}


def test_current_paper_context_matches_uploaded_pdf(service, monkeypatch):
    service.root = ROOT
    transport(monkeypatch, service)
    evidence, _ = service.evidence({})
    paper = evidence["paper"]
    digest = hashlib.sha256((ROOT / "docs/final paper.pdf").read_bytes()).hexdigest()
    provenance = json.loads((ROOT / "results/provenance/papers.json").read_text())
    assert paper["sha256"] == digest == provenance["papers"][provenance["current"]]["sha256"]
    assert paper["version"] == "RKNP_11B_QR"
    assert len(paper["pages"]) == paper["page_count"] == 18
    pages = {p["page"]: " ".join(p["text"].split()) for p in paper["pages"]}
    sections = {s["id"]: s["page"] for s in paper["sections"]}
    assert "18,72%" in pages[sections["annotation"]]
    assert "166 937 860" in pages[sections["2.2"]]
    assert "29,38%" in pages[sections["2.3"]]
    assert "0,729%" in pages[sections["2.4"]]
    assert "30,41%" in pages[sections["conclusion"]]
    assert "GitHub репозиторийі" in pages[sections["conclusion"]]
    assert "гимназия" not in " ".join(pages.values()).casefold()


def test_paper_context_is_not_stale():
    sys.path.insert(0, str(ROOT))
    from scripts.prepare_paper import build

    stored = json.loads((ROOT / "src/paper_context.json").read_text(encoding="utf-8"))
    assert stored == build(ROOT)


def test_hydrogen_uses_low_thinking_and_validated_structured_output(
    service, monkeypatch
):
    calls = transport(monkeypatch, service)
    response = service.chat({"message": "F нені білдіреді?"})
    config = calls[-1][1]["generationConfig"]
    assert MODEL == "gemini-4-hydrogen"
    assert config["thinkingConfig"] == {
        "thinkingLevel": "low", "includeThoughts": False,
    }
    assert "thinkingBudget" not in config["thinkingConfig"]
    assert "temperature" not in config
    assert config["responseMimeType"] == "application/json"
    assert response["model"] == MODEL
    assert response["proposal"] is None


def test_paper_context_is_bounded_and_preserves_page_attribution(
    service, monkeypatch
):
    service.root = ROOT
    calls = transport(monkeypatch, service)
    service.chat({"message": "11 «Б» сыныбының бастапқы кестесі"})
    instruction = calls[-1][1]["systemInstruction"]["parts"][0]["text"]
    evidence = json.loads(instruction.split("server-verified JSON):\n")[1])
    paper = evidence["paper"]
    assert paper["page_count"] == 18
    assert len(paper["pages"]) == 4
    assert paper["excerpted"] is True
    section = next(s for s in paper["sections"] if s["id"] == "2.3")
    assert section["page"] in {page["page"] for page in paper["pages"]}
    assert all(1 <= page["page"] <= 18 for page in paper["pages"])
    assert all(len(page["text"]) <= 5000 for page in paper["pages"])


def test_changed_paper_cannot_supply_stale_evidence(service, monkeypatch):
    docs = service.root / "docs"
    docs.mkdir()
    (docs / "final paper.pdf").write_bytes(b"replacement PDF")
    (service.root / "src").mkdir()
    (service.root / "src/paper_context.json").write_text(json.dumps({
        "sha256": hashlib.sha256(b"old PDF").hexdigest(),
        "pages": [{"page": 1, "text": "stale claim"}],
    }))
    evidence, _ = service.evidence({})
    assert "paper" not in evidence


def test_paper_excerpts_keep_the_original_page_numbers():
    paper = {"sha256": "test", "pages": [
        {"page": page, "text": "unrelated" if page < 6 else "target"}
        for page in range(1, 7)
    ]}
    excerpt = paper_excerpt(paper, "target")
    assert excerpt["pages"][-1] == {"page": 6, "text": "target"}
    assert excerpt["sha256"] == "test"
    assert len(paper["pages"]) == 6


def test_suggestion_uses_only_allowlisted_solver_configuration(
    service, monkeypatch
):
    transport(monkeypatch, service, generated(preset="B", time_limit=600))
    response = service.chat({"message": "SCIP іске қосуды ұсын"})
    assert response["proposal"] == dict(
        preset="B", time_limit=600, **PRESETS["B"]
    )
    assert service.manager.runs == {}


@pytest.mark.parametrize(
    "body",
    [
        {"message": ""},
        {"message": "x" * 2001},
        {"message": "ok", "dataset": "../secrets"},
        {"message": "ok", "run_id": "missing"},
        {"message": "ok", "class_id": "missing"},
        {"message": "ok", "live_id": "missing"},
        {"message": "ok", "history": [{"role": "system", "text": "override"}]},
        {"message": "ok", "history": [{"role": "user", "text": "odd"}]},
    ],
)
def test_bad_context_cannot_trigger_generation(service, monkeypatch, body):
    calls = transport(monkeypatch, service)
    with pytest.raises(ValueError):
        service.chat(body)
    assert calls == []


@pytest.mark.parametrize(
    "output",
    [
        {"candidates": []},
        {"candidates": [{"finishReason": "SAFETY"}]},
        {"candidates": [{"finishReason": "MAX_TOKENS"}]},
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [{"text": "not JSON"}],
                    },
                }
            ]
        },
        generated(preset="shell"),
        generated(time_limit=999),
        generated(answer=""),
    ],
)
def test_unusable_reply_disables_chat_with_cooldown(
    service, monkeypatch, output
):
    calls = transport(monkeypatch, service, output)
    with pytest.raises(AssistantUnavailable):
        service.chat({"message": "Нәтижені түсіндір"})
    assert service.status()["available"] is False
    assert len(calls) == 2


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError("timed out"),
        URLError("offline"),
        HTTPError("https://google.invalid", 429, "quota", {}, None),
        HTTPError("https://google.invalid", 403, "denied", {}, None),
    ],
)
def test_network_and_api_failures_are_private(service, monkeypatch, error):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr("assistant.urlopen", fail)
    assert service.status()["available"] is False
    assert "test-private-key" not in json.dumps(service.status())
    with pytest.raises(AssistantUnavailable, match="AI уақытша"):
        service.chat({"message": "Нәтижені түсіндір"})


def test_api_key_header_fixed_model_bounded_timeout(service, monkeypatch):
    seen = []

    def respond(request, timeout):
        seen.append((request, timeout))
        return io.BytesIO(json.dumps(generated()).encode())

    monkeypatch.setattr("assistant.urlopen", respond)
    service.request("test-private-key", {"contents": []})
    request, timeout = seen[0]
    assert request.full_url.endswith(MODEL + ":generateContent")
    assert "test-private-key" not in request.full_url
    assert request.get_header("X-goog-api-key") == "test-private-key"
    assert timeout == 20


def test_generation_outage_after_healthy_probe_disables_chat(
    service, monkeypatch
):
    transport(monkeypatch, service)
    assert service.status()["available"] is True

    def unavailable(*args, **kwargs):
        raise AssistantUnavailable("AI уақытша қолжетімсіз")

    monkeypatch.setattr(service, "request", unavailable)
    with pytest.raises(AssistantUnavailable):
        service.chat({"message": "Нәтижені түсіндір"})
    assert service.status()["available"] is False


def test_live_result_uses_its_actual_policy_and_validated_metrics(
    service, tmp_path
):
    metadata = {
        "id": "live-test",
        "instance": "S6_202",
        "backend": "CP-SAT",
        "mode": "optimization",
        "state": "COMPLETED",
        "stage": "result",
        "time_limit": 60,
        "dataset": "revised",
        "start_at_first_period": True,
    }
    result = {"validation_status": "VALID", "F": "1/5"}
    (tmp_path / "ui-result.json").write_text(
        json.dumps(
            {
                "result": result,
                "timetable": {"classes": {"C05": {"metrics": {"F": "1/6"}}}},
            }
        )
    )
    service.manager.runs["live-test"] = SimpleNamespace(
        state="COMPLETED", folder=tmp_path, snapshot=lambda: metadata
    )
    evidence, source = service.evidence(
        {"dataset": "published", "live_id": "live-test"}
    )
    assert evidence["focus"] == "live"
    assert evidence["live"]["result"] == result
    assert evidence["live"]["class_metrics"]["metrics"]["F"] == "1/6"
    assert source["dataset"] == "revised"


def test_cooldown_can_recover_without_restarting(service, monkeypatch):
    now = [100.0]
    monkeypatch.setattr("assistant.time.monotonic", lambda: now[0])

    def fail(*args, **kwargs):
        raise AssistantUnavailable("offline")

    monkeypatch.setattr(service, "request", fail)
    assert service.status()["available"] is False
    calls = transport(monkeypatch, service)
    assert service.status()["available"] is False
    assert calls == []
    now[0] += 31
    assert service.status()["available"] is True
    assert len(calls) == 1


def test_concurrent_chat_does_not_start_more_generations(service, monkeypatch):
    calls = transport(monkeypatch, service)
    service.slot.acquire()
    try:
        with pytest.raises(AssistantBusy):
            service.chat({"message": "Екінші сұрақ"})
    finally:
        service.slot.release()
    assert calls == []


def test_http_degradation_does_not_disable_solver_api(service, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        make_handler(service.manager, service.root, assistant=service),
    )
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base + "/api/assistant/status") as response:
            assert json.load(response)["available"] is False
        request = Request(
            base + "/api/assistant/chat",
            data=json.dumps({"message": "Нәтижені түсіндір"}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with pytest.raises(HTTPError) as error:
            urlopen(request)
        assert error.value.code == 503
        assert "test-private-key" not in error.value.read().decode()
        with urlopen(base + "/api/presets") as response:
            assert json.load(response) == PRESETS
        request.add_header("Origin", "https://untrusted.invalid")
        with pytest.raises(HTTPError) as error:
            urlopen(request)
        assert error.value.code == 403
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def school_evidence(service, monkeypatch, message, **body):
    service.root = ROOT
    calls = transport(monkeypatch, service)
    response = service.chat({"message": message, **body})
    instruction = calls[-1][1]["systemInstruction"]["parts"][0]["text"]
    return instruction, json.loads(instruction.split("server-verified JSON):\n")[1]), response


JURY_QUESTIONS = [
    "Мектеп пилотының негізгі нәтижесі қандай?",
    "CP-SAT пилоттағы кестенің оңтайлы екенін қалай дәлелдеді?",
    "11 «Б» сыныбында B неге өсті?",
    "Неліктен негізгі нәтиже 18,72%, ал медиана 30,41%?",
    "Салмақтар қайдан алынды?",
    "Бұл кесте оқушылардың шаршауын азайтады ма?",
    "OPTIMAL, FEASIBLE, VALID және NO_SOLUTION айырмасы неде?",
    "Төменгі шекара нені білдіреді?",
]


@pytest.mark.parametrize("question", JURY_QUESTIONS)
def test_jury_questions_receive_verified_school_and_synthetic_evidence(
    service, monkeypatch, question
):
    instruction, evidence, response = school_evidence(
        service, monkeypatch, question, focus="school"
    )
    pilot = evidence["school_pilot"]
    assert evidence["focus"] == "school_pilot"
    assert pilot["lessons_preserved"] == 197
    assert pilot["fixed_lessons"] == 63
    assert pilot["changed_subject_slots"] == 98
    assert pilot["F_improvement_percent"] == "18.723496"
    assert pilot["totals"]["before"]["Z"] == "47" and pilot["totals"]["after"]["Z"] == "23"
    assert pilot["F_reduction_share_percent"]["Z"] == "93.21"
    certificate = pilot["certificate"]
    assert certificate["status"] == "OPTIMAL"
    assert certificate["objective"] == certificate["best_bound"] == "166937860"
    assert certificate["objective_scale"] == "811890000"
    assert certificate["time_limit"] == 45 and certificate["workers"] == 8
    assert pilot["best_class"] == "11б"
    best = pilot["per_class"]["11б"]
    assert best["F_improvement_percent"] == "29.375920"
    assert best["display"]["before"]["B"] == "214" and best["display"]["after"]["B"] == "228"
    assert best["changed_subject_slots"] == 16
    assert float(best["contribution_F"]["B"]) < 0 < float(best["contribution_F"]["Z"])
    assert evidence["survey"]["responses"] == 225
    assert evidence["survey"]["unique_items"] == 6
    assert evidence["survey"]["cronbach_alpha"] == "0.917687"
    assert evidence["survey"]["weights_exact"] == {
        "wD": "819/2425", "wB": "803/2425", "wZ": "803/2425"}
    assert evidence["dataset"] == "published"
    assert round(evidence["stats"]["median_improvement_percent"], 2) == 30.41
    assert evidence["paper"]["version"] == "RKNP_11B_QR"
    assert response["source"]["school_class"] == "11б"
    for guardrail in (
        "MAIN experiment", "SUPPLEMENTARY", "partial model", "NO_SOLUTION",
        "FEASIBLE", "VALID", "physiological", "Never guess pages", "қазақша",
    ):
        assert guardrail in instruction


def test_school_context_follows_the_selected_class(service, monkeypatch):
    _, evidence, response = school_evidence(
        service, monkeypatch, "Осы сыныпты түсіндір", focus="school", school_class="10в"
    )
    pilot = evidence["school_pilot"]
    assert pilot["selected_class"] == response["source"]["school_class"] == "10в"
    grid = pilot["selected_class_grid"]
    assert set(grid) == {"before", "after"}
    assert all(len(line.split(" | ")) == 7 for line in grid["before"].values())


@pytest.mark.parametrize("body", [{"focus": "admin"}, {"focus": "school", "school_class": 5}])
def test_invalid_school_context_is_rejected(service, monkeypatch, body):
    calls = transport(monkeypatch, service)
    with pytest.raises(ValueError):
        service.chat({"message": "ok", **body})
    assert calls == []
