import json
import subprocess
import sys
from types import SimpleNamespace

import pytest


def _mock_prerequisites(
    monkeypatch, doctor, *, inspect_version="0.3.260", docker_path="docker",
    acp_version="0.12.1", acp_helpers=True,
):
    monkeypatch.setattr(doctor.sys, "version_info", (3, 13, 5))

    def version(name):
        if name == "inspect-ai":
            return inspect_version
        assert name == "agent-client-protocol"
        if acp_version is None:
            raise doctor.metadata.PackageNotFoundError(name)
        return acp_version

    def find_spec(name, path=None):
        if name == "acp":
            assert path is None
            return SimpleNamespace(submodule_search_locations=["synthetic-acp"])
        assert name == "acp.helpers"
        assert path == ["synthetic-acp"]
        return SimpleNamespace(loader=object()) if acp_helpers else None

    monkeypatch.setattr(doctor.metadata, "version", version)
    monkeypatch.setattr(doctor, "PathFinder", SimpleNamespace(find_spec=find_spec), raising=False)
    monkeypatch.setattr(doctor.shutil, "which", lambda name: docker_path)


def test_doctor_reports_local_prerequisites_without_model_or_daemon_calls(monkeypatch):
    from godprompt_bench import doctor

    _mock_prerequisites(monkeypatch, doctor)
    calls = []

    def run(args, **kwargs):
        calls.append((args, kwargs))
        if args == ["docker", "compose", "version", "--short"]:
            return SimpleNamespace(returncode=0, stdout="2.39.1-desktop.1\n")
        return SimpleNamespace(returncode=0, stdout="Docker version 27.4.1, build abcdef")

    monkeypatch.setattr(doctor.subprocess, "run", run)
    report = doctor.check_local_runtime()
    assert report["local_prerequisites_present"] is True
    assert report["checks"]["python"]["status"] == "ok"
    assert report["checks"]["inspect_ai"]["version"] == "0.3.260"
    assert report["checks"]["acp_helpers"] == {"status": "ok", "version": "0.12.1"}
    assert report["checks"]["docker_cli"]["version"] == "27.4.1"
    assert report["checks"]["docker_compose"] == {"status": "ok", "version": "2.39.1-desktop.1"}
    assert report["docker_daemon_checked"] is False
    assert report["provider_credentials_checked"] is False
    assert report["provider_calls_made"] is False
    assert len(calls) == 2
    assert calls[0][0] == ["docker", "--version"]
    assert calls[0][1]["timeout"] <= 5
    assert calls[0][1].get("shell") is not True
    assert calls[1][0] == ["docker", "compose", "version", "--short"]
    assert calls[1][1]["timeout"] <= 5
    assert calls[1][1].get("shell") is not True


@pytest.mark.parametrize("failure,expected_status", [
    (SimpleNamespace(returncode=1, stdout="secret=abc"), "unverifiable"),
    (SimpleNamespace(returncode=0, stdout="2.39.1\nsecret=abc"), "unverifiable"),
    (SimpleNamespace(returncode=0, stdout="2.39.1\ufffd"), "unverifiable"),
    (subprocess.TimeoutExpired(cmd=["docker", "compose", "version"], timeout=3), "timeout"),
    (OSError("secret=abc"), "unverifiable"),
])
def test_doctor_rejects_unavailable_compose_without_echoing_errors(monkeypatch, failure, expected_status):
    from godprompt_bench import doctor

    _mock_prerequisites(monkeypatch, doctor)

    def run(args, **kwargs):
        if args == ["docker", "--version"]:
            return SimpleNamespace(returncode=0, stdout="Docker version 27.4.1, build abcdef")
        assert args == ["docker", "compose", "version", "--short"]
        if isinstance(failure, BaseException):
            raise failure
        return failure

    monkeypatch.setattr(doctor.subprocess, "run", run)
    report = doctor.check_local_runtime()
    assert report["checks"]["docker_cli"]["status"] == "ok"
    assert report["checks"]["docker_compose"] == {"status": expected_status, "version": None}
    assert report["local_prerequisites_present"] is False
    assert "docker compose version" in doctor.format_text(report)
    assert "secret=abc" not in json.dumps(report)
    assert "secret=abc" not in doctor.format_text(report)


@pytest.mark.parametrize("acp_version,expected", [
    (None, "missing"),
    ("1.0.0", "missing_helpers"),
])
def test_doctor_rejects_missing_acp_prerequisite(monkeypatch, acp_version, expected):
    from godprompt_bench import doctor

    _mock_prerequisites(monkeypatch, doctor, acp_version=acp_version, acp_helpers=False)
    monkeypatch.setattr(doctor.subprocess, "run", lambda *_a, **_k: SimpleNamespace(
        returncode=0, stdout="Docker version 27.4.1, build abcdef",
    ))
    report = doctor.check_local_runtime()
    assert report["checks"]["acp_helpers"] == {"status": expected, "version": acp_version}
    assert report["local_prerequisites_present"] is False
    assert "pip install -e" in doctor.format_text(report)


def test_doctor_does_not_echo_acp_discovery_error(monkeypatch):
    from godprompt_bench import doctor

    _mock_prerequisites(monkeypatch, doctor, docker_path=None)

    def failing_find_spec(*_a):
        raise OSError("private host path")

    monkeypatch.setattr(doctor.PathFinder, "find_spec", failing_find_spec)
    report = doctor.check_local_runtime()
    assert report["checks"]["acp_helpers"]["status"] == "unverifiable"
    assert report["local_prerequisites_present"] is False
    assert "private host path" not in json.dumps(report)
    assert "private host path" not in doctor.format_text(report)


def test_doctor_fails_closed_when_inspect_is_missing_and_docker_unavailable(monkeypatch):
    from godprompt_bench import doctor

    _mock_prerequisites(monkeypatch, doctor, docker_path=None)

    def missing(_name):
        raise doctor.metadata.PackageNotFoundError("inspect-ai")

    monkeypatch.setattr(doctor.metadata, "version", missing)
    monkeypatch.setattr(doctor.subprocess, "run", lambda *_a, **_k: pytest.fail("no Docker executable"))
    report = doctor.check_local_runtime()
    assert report["local_prerequisites_present"] is False
    assert report["checks"]["inspect_ai"]["status"] == "missing"
    assert report["checks"]["docker_cli"]["status"] == "missing"
    assert report["checks"]["docker_compose"]["status"] == "not_checked"


def test_doctor_rejects_wrong_inspect_version_without_claiming_readiness(monkeypatch):
    from godprompt_bench import doctor

    _mock_prerequisites(monkeypatch, doctor, inspect_version="0.3.261", docker_path=None)
    report = doctor.check_local_runtime()
    assert report["local_prerequisites_present"] is False
    assert report["checks"]["inspect_ai"]["status"] == "version_mismatch"
    assert report["checks"]["inspect_ai"]["required"] == "0.3.260"


def test_doctor_rejects_unsupported_python(monkeypatch):
    from godprompt_bench import doctor

    _mock_prerequisites(monkeypatch, doctor, docker_path=None)
    monkeypatch.setattr(doctor.sys, "version_info", (3, 10, 12))
    report = doctor.check_local_runtime()
    assert report["local_prerequisites_present"] is False
    assert report["checks"]["python"]["status"] == "unsupported"
    assert report["checks"]["python"]["minimum"] == "3.11"


@pytest.mark.parametrize("failure", [
    SimpleNamespace(returncode=1, stdout="failure with possible secret=abc"),
    subprocess.TimeoutExpired(cmd=["docker", "--version"], timeout=3),
    OSError("host-specific credential/path string"),
])
def test_doctor_does_not_reveal_raw_docker_errors(monkeypatch, failure):
    from godprompt_bench import doctor

    _mock_prerequisites(monkeypatch, doctor)

    def failing_run(*_args, **_kwargs):
        if isinstance(failure, BaseException):
            raise failure
        return failure

    monkeypatch.setattr(doctor.subprocess, "run", failing_run)
    report = doctor.check_local_runtime()
    assert report["local_prerequisites_present"] is False
    assert report["checks"]["docker_cli"]["status"] != "ok"
    output = json.dumps(report)
    assert "secret=abc" not in output
    assert "credential/path" not in output


@pytest.mark.filterwarnings("error::pytest.PytestUnhandledThreadExceptionWarning")
@pytest.mark.parametrize("stream,expected_status", [
    ("stdout", "unverifiable"),
    ("stderr", "ok"),
])
def test_doctor_handles_non_utf8_cli_output(monkeypatch, capsys, stream, expected_status):
    from godprompt_bench import doctor

    _mock_prerequisites(monkeypatch, doctor)
    real_run = subprocess.run
    # Exercise actual subprocess decoding without invoking Docker or a daemon.
    script = (
        "import sys; sys.stdout.buffer.write(b'Docker version 27.4.1, build abcdef\\n'); "
        f"sys.{stream}.buffer.write(bytes([255]))"
    )

    def run(args, **kwargs):
        if args == ["docker", "compose", "version", "--short"]:
            return SimpleNamespace(returncode=0, stdout="2.39.1")
        assert args == ["docker", "--version"]
        return real_run([sys.executable, "-c", script], **kwargs)

    monkeypatch.setattr(doctor.subprocess, "run", run)
    report = doctor.check_local_runtime()
    assert report["checks"]["docker_cli"]["status"] == expected_status
    assert report["local_prerequisites_present"] is (expected_status == "ok")
    assert report["checks"]["docker_cli"]["version"] == (
        "27.4.1" if expected_status == "ok" else None
    )
    assert capsys.readouterr().err == ""


def test_doctor_cli_prints_json_and_nonzero_when_prerequisites_fail(monkeypatch, capsys):
    from godprompt_bench import doctor

    monkeypatch.setattr(sys, "argv", ["godprompt_bench.doctor"])
    monkeypatch.setattr(doctor, "check_local_runtime", lambda: {
        "local_prerequisites_present": False, "provider_calls_made": False,
    })
    with pytest.raises(SystemExit) as exc:
        doctor.main()
    assert exc.value.code == 1
    assert json.loads(capsys.readouterr().out)["local_prerequisites_present"] is False


def test_doctor_cli_success_is_machine_readable(monkeypatch, capsys):
    from godprompt_bench import doctor

    monkeypatch.setattr(sys, "argv", ["godprompt_bench.doctor"])
    monkeypatch.setattr(doctor, "check_local_runtime", lambda: {
        "local_prerequisites_present": True, "provider_calls_made": False,
    })
    doctor.main()
    assert json.loads(capsys.readouterr().out) == {
        "local_prerequisites_present": True, "provider_calls_made": False,
    }


@pytest.mark.parametrize(
    "component,status,expected",
    [
        ("python", "unsupported", "Python 3.11 or newer"),
        ("inspect_ai", "missing", "pip install -e"),
        ("inspect_ai", "version_mismatch", "pinned Inspect AI"),
        ("docker_cli", "missing", "Docker CLI"),
        ("docker_cli", "timeout", "docker --version"),
        ("docker_cli", "unverifiable", "docker --version"),
    ],
)
def test_doctor_text_gives_actionable_local_remediation(monkeypatch, capsys, component, status, expected):
    from godprompt_bench import doctor

    checks = {
        "python": {"status": "ok", "version": "3.13.5", "minimum": "3.11"},
        "inspect_ai": {"status": "ok", "version": "0.3.260", "required": "0.3.260"},
        "docker_cli": {"status": "ok", "version": "27.4.1"},
    }
    checks[component]["status"] = status
    monkeypatch.setattr(sys, "argv", ["godprompt_bench.doctor", "--format", "text"])
    monkeypatch.setattr(doctor, "check_local_runtime", lambda: {
        "local_prerequisites_present": False,
        "checks": checks,
        "docker_daemon_checked": False,
        "provider_calls_made": False,
    })

    with pytest.raises(SystemExit) as exc:
        doctor.main()
    assert exc.value.code == 1
    output = capsys.readouterr().out
    assert expected in output
    assert "NOT READY" in output
    assert "not verify Docker daemon" in output


@pytest.mark.parametrize("inspect_status", ["missing", "version_mismatch"])
@pytest.mark.parametrize(
    "platform,install_command",
    [
        ("win32", r".\.venv\Scripts\python.exe -m pip install -e '.[test,openai]'"),
        ("linux", "python -m pip install -e '.[test,openai]'"),
    ],
)
def test_doctor_inspect_remediation_uses_platform_venv_python(
    monkeypatch, inspect_status, platform, install_command
):
    from godprompt_bench import doctor

    report = {
        "local_prerequisites_present": False,
        "checks": {
            "python": {"status": "ok"},
            "inspect_ai": {"status": inspect_status},
            "docker_cli": {"status": "ok"},
        },
    }
    with monkeypatch.context() as patch:
        patch.setattr(doctor.sys, "platform", platform)
        output = doctor.format_text(report)

    assert install_command in output
    assert "pinned Inspect AI 0.3.260" in output
    assert "No model/provider calls were made" in output


def test_doctor_text_success_and_default_json_stay_distinct(monkeypatch, capsys):
    from godprompt_bench import doctor

    report = {
        "local_prerequisites_present": True,
        "checks": {
            "python": {"status": "ok", "version": "3.13.5", "minimum": "3.11"},
            "inspect_ai": {"status": "ok", "version": "0.3.260", "required": "0.3.260"},
            "docker_cli": {"status": "ok", "version": "27.4.1"},
        },
        "docker_daemon_checked": False,
        "provider_calls_made": False,
    }
    monkeypatch.setattr(doctor, "check_local_runtime", lambda: report)
    monkeypatch.setattr(sys, "argv", ["godprompt_bench.doctor", "--format", "text"])
    doctor.main()
    output = capsys.readouterr().out
    assert "Local prerequisites: PASS" in output
    assert "not verify Docker daemon" in output
    assert not output.startswith("{")

    monkeypatch.setattr(sys, "argv", ["godprompt_bench.doctor"])
    doctor.main()
    assert json.loads(capsys.readouterr().out) == report


def test_doctor_text_uses_only_known_statuses_not_raw_error_text(monkeypatch, capsys):
    from godprompt_bench import doctor

    monkeypatch.setattr(sys, "argv", ["godprompt_bench.doctor", "--format", "text"])
    monkeypatch.setattr(doctor, "check_local_runtime", lambda: {
        "local_prerequisites_present": False,
        "checks": {"docker_cli": {
            "status": "unverifiable", "version": "sensitive-host-error-do-not-print",
        }},
    })
    with pytest.raises(SystemExit):
        doctor.main()
    assert "sensitive-host-error-do-not-print" not in capsys.readouterr().out


def test_doctor_rejects_unknown_output_format_without_probe(monkeypatch, capsys):
    from godprompt_bench import doctor

    monkeypatch.setattr(sys, "argv", ["godprompt_bench.doctor", "--format", "yaml"])
    monkeypatch.setattr(doctor, "check_local_runtime", lambda: pytest.fail("not called"))
    with pytest.raises(SystemExit) as exc:
        doctor.main()
    assert exc.value.code == 2
    assert capsys.readouterr().out == ""
