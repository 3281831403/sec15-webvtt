"""Public smoke tests for the WebVTT cue document exercise."""

from __future__ import annotations

import pytest

from webvttcue import (
    STAGES,
    apply_settings,
    check_document,
    cue_span,
    layout,
    parse_document,
    parse_timestamp,
    profile,
)


def cue(identifier="c1", start="00:00:01.000", end="00:00:02.000",
        lines=("hello",), settings=None):
    return {
        "id": identifier,
        "start": start,
        "end": end,
        "lines": list(lines),
        "settings": dict(settings or {}),
    }


def document(signature="WEBVTT", regions=(), cues=None):
    return {
        "header": {"signature": signature, "regions": list(regions)},
        "blocks": list(cues if cues is not None else [cue()]),
    }


def test_profile_and_header_gate():
    prof = profile()
    assert prof["stages"] == list(STAGES)
    assert prof["signature"] == "WEBVTT"
    assert prof["safe_area"] == [10, 94]
    assert parse_document(document(regions=["r1"]))["regions"] == ["r1"]
    with pytest.raises(ValueError):
        parse_document(document(signature="webvtt"))
    with pytest.raises(ValueError):
        profile("loose")


def test_timestamp_decoding():
    assert parse_timestamp("00:00:00.000") == 0
    assert parse_timestamp("01:02:03.004") == 3723004
    assert parse_timestamp("00:00:02.500") == 2500
    with pytest.raises(ValueError):
        parse_timestamp("00:60:00.000")
    with pytest.raises(ValueError):
        parse_timestamp("1:00:00.000")


def test_cue_span_bounds():
    span = cue_span(cue(start="00:00:01.000", end="00:00:02.500"))
    assert span == {"start": 1000, "end": 2500, "duration": 1500}
    with pytest.raises(ValueError):
        cue_span(cue(start="00:00:02.000", end="00:00:02.000"))
    with pytest.raises(ValueError):
        cue_span(cue(start="00:00:01.000", end="00:02:01.000"))


def test_settings_defaults_and_alignment():
    assert apply_settings(cue()) == {
        "align": "center",
        "line": 0,
        "position": 10,
        "size": 80,
    }
    custom = apply_settings(cue(settings={"align": "end", "line": 3, "size": 40}))
    assert custom == {"align": "end", "line": 3, "position": 10, "size": 40}
    with pytest.raises(ValueError):
        apply_settings(cue(settings={"align": "middle"}))
    with pytest.raises(ValueError):
        apply_settings(cue(settings={"size": 0}))


def test_document_states_and_rejection_rollback():
    out = check_document(document())
    assert out["state"] == "valid" and out["stage"] == "policy"
    assert out["cue_count"] == 1 and out["duration"] == 1000
    assert out["stages"] == list(STAGES)
    backwards = document(
        cues=[
            cue(start="00:00:02.000", end="00:00:03.000"),
            cue(identifier="c2", start="00:00:01.500", end="00:00:02.500"),
        ]
    )
    bad = check_document(backwards)
    assert bad["state"] == "rejected" and bad["stage"] == "timing"
    assert bad["stages"] == list(STAGES[:3])
    assert bad["cues"] == [] and bad["duration"] == 0
    assert [row["id"] for row in layout(document())] == ["c1"]