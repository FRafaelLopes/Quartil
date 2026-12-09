import configurar


def test_write_env_preserves_comments_and_updates_keys(tmp_path, monkeypatch):
    example = tmp_path / ".env.example"
    example.write_text("# comentário\nCOLLECTOR_MODE=scraper\nSHOPEE_APP_ID=\nOUTRA=1\n", encoding="utf-8")
    monkeypatch.setattr(configurar, "ENV_EXAMPLE", example)
    env = tmp_path / ".env"

    configurar.write_env(env, {"COLLECTOR_MODE": "api", "SHOPEE_APP_ID": "123", "NOVA": "x"})
    text = env.read_text(encoding="utf-8")
    assert text.startswith("# comentário\n")
    assert configurar.read_env(env) == {"COLLECTOR_MODE": "api", "SHOPEE_APP_ID": "123", "OUTRA": "1", "NOVA": "x"}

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
