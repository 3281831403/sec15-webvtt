"""WebVTT cue document gate: header, blocks, timings, settings and policy."""

from __future__ import annotations

ERROR = "invalid webvtt document"
STAGES = ("header", "block", "timing", "setting", "policy")
POLICIES = ("strict", "relaxed")
DEFAULT_POLICY = "strict"
ALIGNMENTS = ("start", "center", "end")
SIGNATURE = "WEBVTT"
TOKEN = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-")
MAX_REGIONS = 4
MAX_BLOCKS = 8
MAX_LINES = 3
MAX_LINE_LEN = 79
MAX_ID_LEN = 16
MAX_SPAN = 60000
SAFE_LEFT = 10
SAFE_RIGHT = 94
DEFAULT_SETTINGS = {"align": "center", "line": 0, "position": 10, "size": 80}


class Reject(ValueError):
    """Validation failure that remembers the stage which rejected the input."""

    def __init__(self, stage):
        super().__init__(ERROR)
        self.stage = stage


def _text(value, low, high, stage):
    """Length-bounded string check; length counts Unicode characters."""
    if not isinstance(value, str):
        raise Reject(stage)
    if not low <= len(value) <= high:
        raise Reject(stage)
    return value


def _ascii_digits(text, length):
    return (
        isinstance(text, str)
        and len(text) == length
        and all("0" <= char <= "9" for char in text)
    )


def _count(value, low, high, stage):
    if not isinstance(value, int) or isinstance(value, bool):
        raise Reject(stage)
    if not low <= value <= high:
        raise Reject(stage)
    return value


def _token(value, stage):
    text = _text(value, 1, MAX_ID_LEN, stage)
    if any(char not in TOKEN for char in text):
        raise Reject(stage)
    return text


def profile(policy=DEFAULT_POLICY):
    """Report the vocabulary, the stage order and the cue budgets."""
    if policy not in POLICIES:
        raise ValueError(ERROR)
    return {
        "policy": policy,
        "policies": list(POLICIES),
        "stages": list(STAGES),
        "alignments": list(ALIGNMENTS),
        "signature": SIGNATURE,
        "max_regions": MAX_REGIONS,
        "max_blocks": MAX_BLOCKS,
        "max_lines": MAX_LINES,
        "max_span": MAX_SPAN,
        "safe_area": [SAFE_LEFT, SAFE_RIGHT],
        "defaults": dict(DEFAULT_SETTINGS),
    }


def parse_document(document):
    """Validate the header and the block list without touching timings."""
    if not isinstance(document, dict):
        raise Reject("header")
    if set(document) != {"header", "blocks"}:
        raise Reject("header")
    header = document["header"]
    if not isinstance(header, dict) or set(header) != {"signature", "regions"}:
        raise Reject("header")
    if header["signature"] != SIGNATURE:
        raise Reject("header")
    regions = header["regions"]
    if not isinstance(regions, list) or len(regions) > MAX_REGIONS:
        raise Reject("header")
    seen = []
    for item in regions:
        token = _token(item, "header")
        if token in seen:
            raise Reject("header")
        seen.append(token)

    blocks = document["blocks"]
    if not isinstance(blocks, list) or not 1 <= len(blocks) <= MAX_BLOCKS:
        raise Reject("block")
    kept = []
    identifiers = []
    for block in blocks:
        if not isinstance(block, dict):
            raise Reject("block")
        if set(block) == {"note"}:
            _text(block["note"], 1, MAX_LINE_LEN, "block")
            kept.append({"kind": "note", "note": block["note"]})
            continue
        if set(block) != {"id", "start", "end", "lines", "settings"}:
            raise Reject("block")
        identifier = block["id"]
        if not isinstance(identifier, str):
            raise Reject("block")
        if identifier:
            _token(identifier, "block")
            if identifier in identifiers:
                raise Reject("block")
            identifiers.append(identifier)
        start = _text(block["start"], 12, 12, "block")
        end = _text(block["end"], 12, 12, "block")
        lines = block["lines"]
        if not isinstance(lines, list) or not 1 <= len(lines) <= MAX_LINES:
            raise Reject("block")
        payload = []
        for line in lines:
            payload.append(_text(line, 1, MAX_LINE_LEN, "block"))
        settings = block["settings"]
        if not isinstance(settings, dict):
            raise Reject("block")
        if not set(settings) <= {"align", "line", "position", "size"}:
            raise Reject("block")
        kept.append(
            {
                "kind": "cue",
                "id": identifier,
                "start": start,
                "end": end,
                "lines": payload,
                "settings": dict(settings),
            }
        )
    return {
        "signature": header["signature"],
        "regions": list(seen),
        "blocks": kept,
    }


def parse_timestamp(text):
    """Decode one HH:MM:SS.mmm stamp into milliseconds."""
    if not isinstance(text, str) or len(text) != 12:
        raise Reject("timing")
    if text[2] != ":" or text[5] != ":" or text[8] != ".":
        raise Reject("timing")
    hours_text, minutes_text, seconds_text, millis_text = (
        text[0:2], text[3:5], text[6:8], text[9:12]
    )
    if not (
        _ascii_digits(hours_text, 2)
        and _ascii_digits(minutes_text, 2)
        and _ascii_digits(seconds_text, 2)
        and _ascii_digits(millis_text, 3)
    ):
        raise Reject("timing")
    hour = int(hours_text)
    minute = int(minutes_text)
    second = int(seconds_text)
    millis = int(millis_text)
    if hour > 99 or minute > 59 or second > 59:
        raise Reject("timing")
    return ((hour * 60 + minute) * 60 + second) * 1000 + millis


def cue_span(cue):
    """Window of one cue in milliseconds; a zero or negative span rejects."""
    if not isinstance(cue, dict) or "start" not in cue or "end" not in cue:
        raise Reject("timing")
    start = parse_timestamp(cue["start"])
    end = parse_timestamp(cue["end"])
    if end <= start:
        raise Reject("timing")
    if end - start > MAX_SPAN:
        raise Reject("timing")
    return {"start": start, "end": end, "duration": end - start}


def apply_settings(cue):
    """Normalise cue settings, filling the documented defaults."""
    if not isinstance(cue, dict) or not isinstance(cue.get("settings"), dict):
        raise Reject("setting")
    settings = cue["settings"]
    result = dict(DEFAULT_SETTINGS)
    for key, value in settings.items():
        if key == "align":
            if value not in ALIGNMENTS:
                raise Reject("setting")
            result["align"] = value
        elif key == "line":
            result["line"] = _count(value, 0, 100, "setting")
        elif key == "position":
            result["position"] = _count(value, 0, 100, "setting")
        elif key == "size":
            result["size"] = _count(value, 1, 100, "setting")
        else:
            raise Reject("setting")
    return result


def layout(document):
    """Resolve blocks into ordered cue windows; starts must not move backwards.

    Block appearance order is the chronological order, so rows are returned in
    that order and never re-sorted.  Timing is resolved for every cue before
    settings are normalised, matching the fixed stage order; any failure stops
    the pipeline at its stage.
    """
    state = parse_document(document)
    cue_blocks = [block for block in state["blocks"] if block["kind"] == "cue"]

    # Timing stage: decode every window and enforce non-decreasing starts.
    resolved = []
    previous_start = None
    for block in cue_blocks:
        span = cue_span(block)
        if previous_start is not None and span["start"] < previous_start:
            raise Reject("timing")
        resolved.append((block, span))
        previous_start = span["start"]

    # Setting stage: normalise every cue's settings with documented defaults.
    rows = []
    for block, span in resolved:
        settings = apply_settings(block)
        rows.append(
            {
                "id": block["id"],
                "start": span["start"],
                "end": span["end"],
                "duration": span["duration"],
                "lines": len(block["lines"]),
                "settings": settings,
            }
        )
    return rows


def _reject(stage, reason, policy):
    try:
        reached = STAGES.index(stage) + 1
    except ValueError:
        reached = len(STAGES)
    return {
        "state": "rejected",
        "stage": stage,
        "reason": reason,
        "stages": list(STAGES[:reached]),
        "policy": policy,
        "cues": [],
        "cue_count": 0,
        "duration": 0,
        "regions": 0,
    }


def check_document(document, policy=DEFAULT_POLICY):
    """Run header, block, timing, setting and policy over one document."""
    if policy not in POLICIES:
        raise ValueError(ERROR)
    try:
        state = parse_document(document)
    except Reject as exc:
        return _reject(exc.stage, "document_shape", policy)
    try:
        rows = layout(document)
    except Reject as exc:
        reason = {
            "timing": "timeline",
            "setting": "settings",
        }.get(exc.stage, "document_shape")
        return _reject(exc.stage, reason, policy)
    if policy == "strict":
        for index, row in enumerate(rows):
            if not row["id"]:
                return _reject("policy", "strict_policy", policy)
            settings = row["settings"]
            if settings["position"] < SAFE_LEFT:
                return _reject("policy", "strict_policy", policy)
            if settings["position"] + settings["size"] > SAFE_RIGHT:
                return _reject("policy", "strict_policy", policy)
            if index and row["start"] < rows[index - 1]["end"]:
                return _reject("policy", "strict_policy", policy)
    return {
        "state": "valid",
        "stage": "policy",
        "reason": "",
        "stages": list(STAGES),
        "policy": policy,
        "cues": rows,
        "cue_count": len(rows),
        "duration": sum(row["duration"] for row in rows),
        "regions": len(state["regions"]),
    }