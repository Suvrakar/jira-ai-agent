"""Choosing the model from .env, through LangChain's init_chat_model."""
import asyncio

import pytest
from langchain_anthropic import ChatAnthropic
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama

import agent
import demo
import main
from tests.test_main import run, setup  # noqa: F401  (fixture)


@pytest.mark.parametrize("value, expected", [
    (None, ("anthropic", "claude-opus-5-5")),
    ("claude-haiku-5-5", ("anthropic", "claude-haiku-5-5")),
    ("google_genai:gemini-3.8-flash", ("google_genai", "gemini-3.8-flash")),
    ("ollama:qwen2.5vl:7b", ("ollama", "qwen2.5vl:7b"))])
def test_model_setting(value, expected):
    assert agent.model_choice({"MODEL": value}) == expected


def test_each_provider_needs_its_own_key():
    assert agent.model_key({}) == "ANTHROPIC_API_KEY"
    assert agent.model_key({"MODEL": "google_genai:g"}) == "GOOGLE_API_KEY"
    assert agent.model_key({"MODEL": "openai:o"}) == "OPENAI_API_KEY"
    assert agent.model_key({"MODEL": "ollama:l"}) is None


def test_builds_the_right_langchain_class():
    claude = agent.make_model({"ANTHROPIC_API_KEY": "k"})
    assert isinstance(claude, ChatAnthropic) and claude.model_kwargs["fallbacks"] == "default"
    gemini = agent.make_model({"MODEL": "google_genai:gemini-3.8-flash", "GOOGLE_API_KEY": "k"})
    assert isinstance(gemini, ChatGoogleGenerativeAI) and gemini.google_api_key.get_secret_value() == "k"
    local = agent.make_model({"MODEL": "ollama:llama3.2", "MODEL_BASE_URL": "http://127.0.0.1:9"})
    assert isinstance(local, ChatOllama) and local.num_ctx == 16384
    assert local.base_url == "http://127.0.0.1:9"


def test_missing_key_is_named(setup):
    config, *_ = setup
    with pytest.raises(main.Stop, match="GOOGLE_API_KEY"):
        run({**config, "MODEL": "google_genai:gemini-3.8-flash"})


def test_a_repository_can_have_its_own_model():
    config = {"MODEL": "claude-opus-5-5", "REPO_PATH_X": "/x", "TEST_COMMAND_X": "t",
              "MODEL_X": "ollama:llama3.2"}
    assert main.select_repo(config, "x")["MODEL"] == "ollama:llama3.2"
    assert main.select_repo(config, None)["MODEL"] == "claude-opus-5-5"


def test_practice_takes_only_model_settings(monkeypatch):
    monkeypatch.setattr(main, "load_config", lambda: {
        "MODEL": "claude-opus-5-5", "MODEL_PRACTICE": "google_genai:g", "GOOGLE_API_KEY": "k",
        "JIRA_URL": "https://real", "GITHUB_TOKEN": "real", "TEAMS_WEBHOOK_URL": "https://real",
        "ANTHROPIC_BASE_URL": "https://proxy"})
    assert demo.model_settings() == {"MODEL": "google_genai:g", "GOOGLE_API_KEY": "k",
                                     "ANTHROPIC_BASE_URL": "https://proxy"}


def test_practice_without_a_key_says_so(monkeypatch, capsys):
    monkeypatch.setattr(main, "load_config", lambda: {"MODEL_PRACTICE": "google_genai:g"})
    assert demo.demo(auto=True, real=True) == 1
    assert "GOOGLE_API_KEY" in capsys.readouterr().out
