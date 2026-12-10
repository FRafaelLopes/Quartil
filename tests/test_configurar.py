import configurar


def test_write_env_preserves_comments_and_updates_keys(tmp_path, monkeypatch):
    example = tmp_path / ".env.example"
    example.write_text("# comentário\nLOG_LEVEL=DEBUG\nSHOPEE_APP_ID=\nOUTRA=1\n", encoding="utf-8")
    monkeypatch.setattr(configurar, "ENV_EXAMPLE", example)
    env = tmp_path / ".env"

    configurar.write_env(env, {"LOG_LEVEL": "INFO", "SHOPEE_APP_ID": "123", "NOVA": "x"})
    text = env.read_text(encoding="utf-8")
    assert text.startswith("# comentário\n")
    assert configurar.read_env(env) == {"LOG_LEVEL": "INFO", "SHOPEE_APP_ID": "123", "OUTRA": "1", "NOVA": "x"}

    configurar.write_env(env, {"SHOPEE_APP_ID": "456"})
    assert configurar.read_env(env)["SHOPEE_APP_ID"] == "456"
    assert text.count("SHOPEE_APP_ID") == 1


def test_mask_never_reveals_secret():
    assert "SECRETMIDDLE" not in configurar.mask("abcSECRETMIDDLExyz")
    assert configurar.mask("") == "(vazio)"
    assert set(configurar.mask("short")) == {"•"}


def test_ask_strips_invisible_chars_and_validates(monkeypatch):
    answers = iter(["﻿12345​", ])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert configurar.ask("AppID", pattern=r"[0-9]{4,40}") == "12345"


def test_ask_rejects_spaces_then_accepts(monkeypatch, capsys):
    answers = iter(["abc def", "abcdef"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert configurar.ask("X") == "abcdef"
    assert "espaços" in capsys.readouterr().out


class _Result:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def _fake_git(monkeypatch, url, returncode=0):
    monkeypatch.setattr(configurar.shutil, "which", lambda name: "/bin/" + name)
    monkeypatch.setattr(configurar.subprocess, "run", lambda *a, **k: _Result(returncode, url + "\n"))


def test_repo_from_git_reads_https_and_ssh(monkeypatch):
    _fake_git(monkeypatch, "https://github.com/maria/quartil.git")
    assert configurar.repo_from_git() == "maria/quartil"
    _fake_git(monkeypatch, "git@github.com:maria/meu-quartil")
    assert configurar.repo_from_git() == "maria/meu-quartil"


def test_repo_from_git_empty_without_git_remote(monkeypatch):
    _fake_git(monkeypatch, "", returncode=128)
    assert configurar.repo_from_git() == ""
    monkeypatch.setattr(configurar.shutil, "which", lambda name: None)
    assert configurar.repo_from_git() == ""


def test_setup_github_from_zip_asks_repo_and_shows_link_without_values(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(configurar, "ENV_PATH", tmp_path / ".env")
    monkeypatch.setattr(configurar, "ENV_EXAMPLE", tmp_path / "nao-existe")
    monkeypatch.setattr(configurar, "repo_from_git", lambda: "")
    monkeypatch.setattr(configurar, "gh_logged_in", lambda: False)
    monkeypatch.setattr(configurar.shutil, "which", lambda name: None)
    opened = []
    monkeypatch.setattr(configurar.webbrowser, "open", opened.append)
    answers = iter(["maria/quartil", ""])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))

    configurar.setup_github({"SHOPEE_APP_ID": "123456", "SHOPEE_APP_SECRET": "segredo-muito-secreto"}, api_ok=True)

    out = capsys.readouterr().out
    url = "https://github.com/maria/quartil/settings/secrets/actions/new"
    assert url in out and "SHOPEE_APP_SECRET" in out
    assert "segredo-muito-secreto" not in out and "123456" not in out
    assert opened == [url]
    assert configurar.read_env(tmp_path / ".env")["GITHUB_REPO"] == "maria/quartil"


def test_setup_github_with_cli_sends_values_by_stdin(monkeypatch, capsys):
    monkeypatch.setattr(configurar, "repo_from_git", lambda: "maria/quartil")
    monkeypatch.setattr(configurar, "gh_logged_in", lambda: True)
    calls = []
    monkeypatch.setattr(configurar.subprocess, "run", lambda cmd, **k: calls.append((cmd, k.get("input"))) or _Result())
    monkeypatch.setattr("builtins.input", lambda prompt="": "s")

    configurar.setup_github({"SHOPEE_APP_ID": "123456", "SHOPEE_AFFILIATE_TAG": ""}, api_ok=True)

    assert calls == [(["gh", "secret", "set", "SHOPEE_APP_ID", "--repo", "maria/quartil"], "123456")]
    assert "123456" not in capsys.readouterr().out
