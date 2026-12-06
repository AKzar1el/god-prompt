import importlib.util
import os
import sys
from pathlib import Path

import pytest


@pytest.fixture
def compiler(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("godprompt_compiler", root / "build.py")
    module = importlib.util.module_from_spec(spec)
    with monkeypatch.context() as import_patch:
        import_patch.setattr(sys, "dont_write_bytecode", True)
        spec.loader.exec_module(module)
    monkeypatch.setattr(module, "__file__", str(tmp_path / "build.py"))
    monkeypatch.setattr(module, "_MAX_PROMPT_BYTES", 512)
    (tmp_path / "references").mkdir()
    for name in ("SKILL.md", "references/01-PROTOCOLS.md",
                 "references/02-GATES.md", "references/03-ANTI-PATTERNS.md"):
        (tmp_path / name).write_bytes(b"valid\r\nsource\r\n")
    return module


def test_prompt_read_accepts_limit_and_normalizes_newlines(compiler, tmp_path):
    path = tmp_path / "sample.md"
    path.write_bytes(b"a" * 509 + b"\r\nb")
    assert compiler.read_prompt(path) == "a" * 509 + "\nb"
    path.write_bytes(b"a" * 513)
    with pytest.raises(ValueError, match="sample.md exceeds the prompt size limit"):
        compiler.read_prompt(path)


@pytest.mark.parametrize("name", ["SKILL.md", "references/01-PROTOCOLS.md",
                                  "references/02-GATES.md", "references/03-ANTI-PATTERNS.md"])
def test_oversized_source_does_not_replace_existing_prompt(compiler, tmp_path, monkeypatch, name):
    output = tmp_path / "GodPrompt.md"
    output.write_bytes(b"existing artifact")
    (tmp_path / name).write_bytes(b"a" * 513)
    monkeypatch.setattr(sys, "argv", ["build.py"])
    with pytest.raises(ValueError, match="exceeds the prompt size limit"):
        compiler.main()
    assert output.read_bytes() == b"existing artifact"


def test_compiled_prompt_must_fit_same_bound(compiler, tmp_path, monkeypatch):
    output = tmp_path / "GodPrompt.md"
    output.write_bytes(b"existing artifact")
    (tmp_path / "SKILL.md").write_bytes(b"a" * 400)
    monkeypatch.setattr(sys, "argv", ["build.py"])
    with pytest.raises(ValueError, match="GodPrompt.md exceeds the prompt size limit"):
        compiler.main()
    assert output.read_bytes() == b"existing artifact"


def test_sync_check_rejects_oversized_artifact(compiler, tmp_path, monkeypatch):
    (tmp_path / "GodPrompt.md").write_bytes(b"a" * 513)
    monkeypatch.setattr(sys, "argv", ["build.py", "--check"])
    with pytest.raises(ValueError, match="GodPrompt.md exceeds the prompt size limit"):
        compiler.main()


def test_valid_output_round_trips_within_limit(compiler, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["build.py"])
    compiler.main()
    output = (tmp_path / "GodPrompt.md").read_bytes()
    assert output == compiler.compile_godprompt().encode("utf-8")
    assert b"\r" not in output
    monkeypatch.setattr(sys, "argv", ["build.py", "--check"])
    with pytest.raises(SystemExit) as result:
        compiler.main()
    assert result.value.code == 0


@pytest.mark.parametrize("replacement", ["  \n", "\t\n", "\u2028", "\u0085", "\x0b"])
def test_sync_check_rejects_content_drift(compiler, tmp_path, monkeypatch, replacement):
    output = tmp_path / "GodPrompt.md"
    changed = compiler.compile_godprompt().replace("\n", replacement, 1).encode("utf-8")
    output.write_bytes(changed)
    monkeypatch.setattr(sys, "argv", ["build.py", "--check"])
    with pytest.raises(SystemExit) as result:
        compiler.main()
    assert result.value.code == 1
    assert output.read_bytes() == changed


def test_sync_check_rejects_missing_final_newline(compiler, tmp_path, monkeypatch):
    output = tmp_path / "GodPrompt.md"
    output.write_bytes(compiler.compile_godprompt().removesuffix("\n").encode("utf-8"))
    monkeypatch.setattr(sys, "argv", ["build.py", "--check"])
    with pytest.raises(SystemExit) as result:
        compiler.main()
    assert result.value.code == 1


def test_sync_check_accepts_windows_line_endings(compiler, tmp_path, monkeypatch):
    output = tmp_path / "GodPrompt.md"
    output.write_bytes(compiler.compile_godprompt().replace("\n", "\r\n").encode("utf-8"))
    monkeypatch.setattr(sys, "argv", ["build.py", "--check"])
    with pytest.raises(SystemExit) as result:
        compiler.main()
    assert result.value.code == 0


@pytest.mark.parametrize("arguments", [["--chek"], ["--chec"], ["--check", "extra"], ["extra"]])
def test_invalid_cli_arguments_do_not_replace_output(compiler, tmp_path, monkeypatch, arguments):
    output = tmp_path / "GodPrompt.md"
    output.write_bytes(b"existing artifact")
    monkeypatch.setattr(sys, "argv", ["build.py", *arguments])
    with pytest.raises(SystemExit) as result:
        compiler.main()
    assert result.value.code == 2
    assert output.read_bytes() == b"existing artifact"


def test_cli_help_does_not_replace_output(compiler, tmp_path, monkeypatch, capsys):
    output = tmp_path / "GodPrompt.md"
    output.write_bytes(b"existing artifact")
    monkeypatch.setattr(sys, "argv", ["build.py", "--help"])
    with pytest.raises(SystemExit) as result:
        compiler.main()
    assert result.value.code == 0
    assert "--check" in capsys.readouterr().out
    assert output.read_bytes() == b"existing artifact"


def test_failed_replacement_preserves_output_and_removes_temporary_file(
    compiler, tmp_path, monkeypatch
):
    output = tmp_path / "GodPrompt.md"
    output.write_bytes(b"existing artifact")
    monkeypatch.setattr(sys, "argv", ["build.py"])

    def fail_replace(source, destination):
        assert Path(source).parent == tmp_path
        assert Path(source).read_bytes() == compiler.compile_godprompt().encode("utf-8")
        assert Path(destination) == output
        assert output.read_bytes() == b"existing artifact"
        raise PermissionError("simulated replacement failure")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(PermissionError, match="simulated replacement failure"):
        compiler.main()
    assert output.read_bytes() == b"existing artifact"
    assert not list(tmp_path.glob(".GodPrompt.md.*.tmp"))


def test_rebuild_replaces_existing_output_without_temporary_files(
    compiler, tmp_path, monkeypatch
):
    output = tmp_path / "GodPrompt.md"
    output.write_bytes(b"old artifact")
    monkeypatch.setattr(sys, "argv", ["build.py"])
    compiler.main()
    assert output.read_bytes() == compiler.compile_godprompt().encode("utf-8")
    assert not list(tmp_path.glob(".GodPrompt.md.*.tmp"))
