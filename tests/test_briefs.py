import pytest
from pydantic import ValidationError

from learncast.briefs import render_brief, resolve_format, resolve_length
from learncast.models import AudioFormat, AudioLength, EpisodeSpec, EpisodeType


def spec(**kw):
    base = {"title": "IS-LM", "sources": {"urls": ["https://example.org/a"]}}
    base.update(kw)
    return EpisodeSpec.model_validate(base)


def test_core_brief_german_contains_learning_rules():
    b = render_brief(spec(language="de", key_terms=["IS-Kurve"], must_cover=["Gütermarkt", "Geldmarkt"]))
    assert "Selbsttest" in b
    assert "Abbildungen" in b  # audio-only rule
    assert "1. Gütermarkt" in b and "2. Geldmarkt" in b
    assert "IS-Kurve" in b
    assert "SPRACHE: Deutsch" in b


def test_recall_brief_is_question_heavy_and_interleaves():
    b = render_brief(spec(type="recall", language="en", review_topics=["IS curve", "LM curve"]))
    assert "RECALL" in b
    assert "IS curve; LM curve" in b
    assert "BODY" not in b


def test_other_language_falls_back_to_english_with_language_instruction():
    b = render_brief(spec(language="fr"))
    assert "Speak entirely in the language with code 'fr'" in b


def test_agent_brief_wins():
    assert render_brief(spec(brief="  custom  ")) == "custom"


def test_presets():
    s = spec(type="recall")
    assert resolve_format(s) == AudioFormat.brief
    assert resolve_length(s) == AudioLength.short
    s = spec(type="core", length="long")
    assert resolve_length(s) == AudioLength.long
    assert s.type == EpisodeType.core


def test_spec_requires_sources():
    with pytest.raises(ValidationError):
        EpisodeSpec.model_validate({"title": "x y"})


def test_spec_rejects_non_http_urls():
    with pytest.raises(ValidationError):
        spec(sources={"urls": ["file:///etc/passwd"]})
