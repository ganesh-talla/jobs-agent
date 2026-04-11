"""Tests for app.services.paths."""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from app.services.paths import _slug, ensure_tailored_dir, tailored_resume_path


def test_slug_basic():
    assert _slug("Acme Corp") == "acme-corp"


def test_slug_special_chars():
    assert _slug("Google & Alphabet, Inc.") == "google-alphabet-inc"


def test_slug_consecutive_hyphens_collapsed():
    assert _slug("foo  bar") == "foo-bar"


def test_slug_leading_trailing_stripped():
    assert _slug("  hello world  ") == "hello-world"


def test_slug_empty_string():
    assert _slug("") == "unknown"
    assert _slug("!!!") == "unknown"


def test_slug_max_len():
    long = "a" * 100
    result = _slug(long)
    assert len(result) == 48


def test_slug_max_len_custom():
    result = _slug("abcdefghij", max_len=5)
    assert result == "abcde"


def test_tailored_resume_path_format(tmp_path):
    settings = MagicMock()
    settings.repo_root = tmp_path
    settings.tailored_dir = "data/tailored"

    (tmp_path / "data" / "tailored").mkdir(parents=True)

    path = tailored_resume_path(settings, "Acme Corp", 42, "Senior Software Engineer")
    assert path.suffix == ".md"
    assert "acme-corp" in path.name
    assert "_42_" in path.name
    assert "senior-software-engineer" in path.name


def test_tailored_resume_path_is_under_tailored_dir(tmp_path):
    settings = MagicMock()
    settings.repo_root = tmp_path
    settings.tailored_dir = "data/tailored"

    (tmp_path / "data" / "tailored").mkdir(parents=True)
    path = tailored_resume_path(settings, "Beta", 1, "Engineer")

    tailored_base = (tmp_path / "data" / "tailored").resolve()
    assert str(path).startswith(str(tailored_base))


def test_ensure_tailored_dir_creates_directory(tmp_path):
    settings = MagicMock()
    settings.repo_root = tmp_path
    settings.tailored_dir = "data/tailored"

    result = ensure_tailored_dir(settings)
    assert result.is_dir()
    assert (tmp_path / "data" / "tailored").is_dir()


def test_ensure_tailored_dir_idempotent(tmp_path):
    settings = MagicMock()
    settings.repo_root = tmp_path
    settings.tailored_dir = "data/tailored"

    ensure_tailored_dir(settings)
    ensure_tailored_dir(settings)  # should not raise
    assert (tmp_path / "data" / "tailored").is_dir()
