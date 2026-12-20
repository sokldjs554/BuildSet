"""Offline checks only. All credentials, provider responses and transports are fixtures."""

import json
import os

import pytest

from scripts import paired_vision as pv


@pytest.fixture
def cases(tmp_path, monkeypatch):
    monkeypatch.setattr(pv, "LEDGER", tmp_path / "test-only")
    for i, spec in enumerate(pv.MODELS.values()):
        monkeypatch.setenv(spec[3], f"test-{i}")
    monkeypatch.setattr(
        pv.http.client, "HTTPSConnection", lambda *a, **k: pytest.fail("network")
    )
    return [
        dict(
            doc=str(i),
            page=3,
            region=region,
            png=pv.digest(str(i).encode()),
            gold="1.95",
            image=b"mock",
            baseline={"ocr": True, "vlm": False},
        )
        for i, region in enumerate(list(pv.PROMPTS) * 8)
    ]


def response(provider, value="1.95", count=90):
    body = dict(
        model=pv.MODELS[provider][2], usage=dict(input_tokens=count, output_tokens=4)
    )
    if provider == "openai":
        body.update(
            status="completed",
            output=[
                dict(type="message", content=[dict(type="output_text", text=value)])
            ],
        )
    else:
        body.update(stop_reason="end_turn", content=[dict(type="text", text=value)])
    return body


def test_dry_run_and_budget(cases, monkeypatch):
    pv.run(cases)
    assert not pv.LEDGER.exists()
    monkeypatch.setattr(pv, "LIMIT", 985087)
    with pytest.raises(ValueError, match="budget"):
        pv.run(cases, True)


def test_both_keys_required_before_first_call(cases, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        pv.run(cases, True)
    assert list(pv.LEDGER.iterdir()) == []


def test_replay_does_not_charge_again(cases, monkeypatch):
    calls = []

    def mock(p, c, key):
        calls.append((p, c["png"]))
        return response(p, "1.95 V" if c["region"] == "cell" else "1.95")

    monkeypatch.setattr(pv, "request", mock)
    pv.run(cases, True)
    pv.run(cases, True)
    assert len(set(calls)) == len(calls) == 32
    raw = (pv.LEDGER / "comparison.json").read_text()
    assert "test-0" not in raw and "test-1" not in raw
    report = json.loads(raw)
    assert report["exact_out_of_8"]["openai"] == {"row": 8, "cell": 0}
    assert report["estimated_usd"] == 16 * (90 * 14 + 4 * 66) / pv.USD


@pytest.mark.parametrize("failure", ["timeout", "overflow"])
def test_fail_closed(cases, monkeypatch, failure):
    calls = []

    def mock(p, c, key):
        calls.append(p)
        if failure == "timeout":
            raise TimeoutError(key)
        return response(p, count=4097)

    monkeypatch.setattr(pv, "request", mock)
    for _ in range(2):
        with pytest.raises(RuntimeError) as err:
            pv.run(cases, True)
        assert "test-0" not in str(err.value)
    assert calls == ["openai"]


@pytest.mark.parametrize("provider", ["openai", "anthropic"])
def test_isolated_transport(cases, monkeypatch, provider):
    class Connection:
        def __init__(self, host, timeout):
            assert host == pv.MODELS[provider][0]

        def request(self, method, path, body, headers):
            assert method == "POST" and path == pv.MODELS[provider][1]
            assert ("Authorization" in headers) == (provider == "openai")
            assert ("x-api-key" in headers) == (provider == "anthropic")
            assert all(s not in body for s in (b"1.95", b"test-0", b"test-1", b"gold"))
            assert "64" in body.decode()

        def getresponse(self):
            self.status = 200
            return self

        def read(self, n):
            return json.dumps(response(provider)).encode()

        def close(self):
            pass

    monkeypatch.setattr(pv.http.client, "HTTPSConnection", Connection)
    r = pv.request(provider, cases[0], "test-0")
    assert pv.observation(provider, cases[0], r, 1)["exact"]


@pytest.mark.skipif(not os.getenv("DEEP_RAW"), reason="external PDF inputs")
def test_frozen_crops():
    assert len(pv.crops()) == 16


def test_certificate_failure_before_credentials(cases, monkeypatch):
    seen = []

    class BadTLS:
        def __init__(self, host, timeout):
            self.host = host

        def connect(self):
            seen.append(self.host)
            if self.host == "api.anthropic.com":
                raise pv.ssl.SSLCertVerificationError()

        def close(self):
            pass

    monkeypatch.setattr(pv.http.client, "HTTPSConnection", BadTLS)
    monkeypatch.setattr(pv, "read_keys", lambda *_: pytest.fail("asked for keys"))
    with pytest.raises(RuntimeError, match="api.anthropic.com TLS"):
        pv.run(cases, True, True)
    assert seen == ["api.openai.com", "api.anthropic.com"]
    assert not list(pv.LEDGER.iterdir())


def test_pdf_certificate_diagnostic(cases, monkeypatch):
    def fail(*args, **kwargs):
        raise pv.URLError(pv.ssl.SSLCertVerificationError("untrusted issuer"))

    monkeypatch.setattr(pv, "source", fail)
    with pytest.raises(
        RuntimeError,
        match=r"bosch.pdf .+certificate verification failed. No API request",
    ):
        pv.crops(True)
    assert not pv.LEDGER.exists()


def test_frozen_images_without_network(monkeypatch, tmp_path):
    monkeypatch.setattr(pv, "source", lambda *a, **k: pytest.fail("network"))
    cases = pv.crops(frozen=True)
    assert len(cases) == 16
    monkeypatch.setattr(pv, "FROZEN", tmp_path)
    (tmp_path / "bosch-row.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="image mismatch"):
        pv.crops(frozen=True)


def legacy_first_401(cases):
    case = cases[0]
    pv.LEDGER.mkdir()
    for p in pv.MODELS:
        pv.start_path(p, case).write_text(pv.MODELS[p][2])
    saved = pv.start_path("openai", case).with_suffix(".json")
    saved.write_text(
        json.dumps(pv.observation("openai", case, response("openai"), 879))
    )
    return saved


def test_recover_legacy_401(cases, monkeypatch):
    saved = legacy_first_401(cases)
    original = saved.read_bytes()
    calls = []
    monkeypatch.setattr(pv, "check_hosts", lambda: None)
    monkeypatch.setattr(pv, "read_keys", lambda *_: dict(openai="a", anthropic="b"))
    monkeypatch.setattr(pv, "check_anthropic", lambda k: calls.append(("check", k)))

    def mock(provider, case, key):
        calls.append((provider, case["png"]))
        return response(provider)

    monkeypatch.setattr(pv, "request", mock)
    with pytest.raises(RuntimeError, match="unresolved"):
        pv.run(cases, live=True)
    assert calls == []
    pv.run(cases, live=True, interactive=True, resume_401=True)
    assert calls.pop(0) == ("check", "b")
    assert calls[0] == ("anthropic", cases[0]["png"])
    assert len(calls) == len(set(calls)) == 31
    assert ("openai", cases[0]["png"]) not in calls
    assert saved.read_bytes() == original
    assert len(json.loads((pv.LEDGER / "comparison.json").read_text())["records"]) == 32
    with pytest.raises(RuntimeError, match="No matching"):
        pv.run(cases, live=True, resume_401=True)


@pytest.mark.parametrize("status", [401, 403, 404])
def test_failed_model_access_sends_no_image(cases, monkeypatch, status, capsys):
    legacy_first_401(cases)
    before = set(pv.LEDGER.iterdir())

    class Metadata:
        def __init__(self, host, timeout):
            assert host == "api.anthropic.com"

        def request(self, method, path, headers):
            assert method == "GET" and path == "/v1/models/" + pv.MODELS["anthropic"][2]
            assert headers["x-api-key"] == "test-1"

        def getresponse(self):
            self.status = status
            return self

        def close(self):
            pass

    monkeypatch.setattr(pv.http.client, "HTTPSConnection", Metadata)
    monkeypatch.setattr(pv, "request", lambda *_: pytest.fail("image sent"))
    with pytest.raises(RuntimeError, match=f"model check HTTP {status}") as e:
        pv.run(cases, live=True, resume_401=True)
    assert "test-1" not in str(e.value) + capsys.readouterr().out
    assert set(pv.LEDGER.iterdir()) == before


def test_no_401_recovery_on_new_folder_or_uncertain_result(cases, monkeypatch):
    with pytest.raises(RuntimeError, match="No matching"):
        pv.run(cases, live=True, resume_401=True)

    def interrupted(p, case, key):
        if p == "anthropic":
            raise TimeoutError()
        return response(p)

    monkeypatch.setattr(pv, "request", interrupted)
    with pytest.raises(RuntimeError, match="TimeoutError"):
        pv.run(cases, live=True)
    with pytest.raises(RuntimeError, match="Retry blocked"):
        pv.run(cases, live=True, resume_401=True)


def test_retry_401_preserves_uncertain_retry(cases, monkeypatch):
    legacy_first_401(cases)
    monkeypatch.setattr(pv, "check_anthropic", lambda *_: None)
    failures = iter([pv.AuthRejected(), TimeoutError()])

    def reject(*_):
        raise next(failures)

    monkeypatch.setattr(pv, "request", reject)
    for expected in ["HTTP 401", "TimeoutError", "Retry blocked"]:
        with pytest.raises(RuntimeError, match=expected):
            pv.run(cases, live=True, resume_401=True)
    assert len(list(pv.LEDGER.glob("*.started"))) == 4
