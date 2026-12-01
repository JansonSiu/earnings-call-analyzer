"""Shared response schema and transcript-bound report checks."""

from decimal import Decimal, ROUND_HALF_UP


def obj(**fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def array(items):
    return {"type": "array", "items": items}


def choices(*values):
    return {"type": "string", "enum": list(values)}


TEXT = {"type": "string"}
OPTIONAL_TEXT = {"type": ["string", "null"]}
SCORE = {"type": ["number", "null"], "minimum": 0, "maximum": 10}

SCHEMA = obj(
    call_id=TEXT,
    qa_status=choices("available", "absent", "visibly_incomplete", "speaker_roles_unclear"),
    graded_unit_count={"type": "integer", "minimum": 0},
    nervousness_score_0_10=SCORE,
    business_outlook_score_0_10=SCORE,
    qa_units=array(obj(
        unit_id={"type": "integer", "minimum": 1}, question_excerpt=TEXT, answer_excerpt=TEXT,
        management_speaker=OPTIONAL_TEXT, timestamp=OPTIONAL_TEXT,
        grade={"type": "integer", "enum": [0, 1, 2]}, reason=TEXT,
    )),
    guidance=array(obj(
        metric=TEXT, period=OPTIONAL_TEXT,
        direction=choices("raised", "reaffirmed", "lowered", "withdrawn", "initiated", "unclear"),
        evidence_quote=TEXT,
    )),
    capex_tone=choices("accelerating", "maintained", "decelerating", "paused", "unclear", "not_discussed"),
    forward_looking_specificity=choices("quantitative_guidance", "qualitative_only",
                                        "explicitly_declined", "not_discussed", "unclear"),
    cautious_evidence={**array(obj(quote=TEXT, speaker=OPTIONAL_TEXT, section=TEXT,
                                   timestamp=OPTIONAL_TEXT, context=TEXT)), "maxItems": 3},
    biggest_narrative_shift_vs_prior_quarter=OPTIONAL_TEXT,
    data_notes=array(TEXT),
)


def check_shape(value, schema, path="report"):
    types = {dict: "object", list: "array", str: "string", int: "integer",
             float: "number", type(None): "null"}
    kind = types.get(type(value))
    allowed = schema["type"]
    if isinstance(allowed, str):
        allowed = [allowed]
    if kind not in allowed and not (kind == "integer" and "number" in allowed):
        raise ValueError(f"{path} must have type {' or '.join(allowed)}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{path} must be one of {schema['enum']}")
    if kind == "object":
        fields = schema["properties"]
        if value.keys() != fields.keys():
            raise ValueError(f"{path} has missing or unexpected keys: {sorted(value.keys() ^ fields.keys())}")
        for name, field in fields.items():
            check_shape(value[name], field, f"{path}.{name}")
    elif kind == "array":
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            raise ValueError(f"{path} exceeds {schema['maxItems']} entries")
        for i, item in enumerate(value):
            check_shape(item, schema["items"], f"{path}[{i}]")
    elif kind in ("integer", "number"):
        if not schema.get("minimum", float("-inf")) <= value <= schema.get("maximum", float("inf")):
            raise ValueError(f"{path} is outside its range")
    elif kind == "string" and not value.strip():
        raise ValueError(f"{path} is empty")


def locate(transcript, excerpt, field, start=0):
    index = transcript.find(excerpt, start)
    if index < 0:
        raise ValueError(f"{field} does not match the current transcript at an eligible position")
    return index


def check_attribution(transcript, entry, speaker_field):
    for field in (speaker_field, "timestamp"):
        if entry[field] is not None:
            locate(transcript, entry[field], field)


def summarize(units, status):
    if status != "available" or not units:
        return None
    score = Decimal(5 * sum(unit["grade"] for unit in units)) / len(units)
    return float(score.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


MISSING_PRIOR = "No prior-quarter transcript was supplied."


def review(report, call_id, current, prior, *, finalize=False):
    """Validate a report. In generation mode, compute the two derived fields locally."""
    check_shape(report, SCHEMA)
    if report["call_id"] != call_id:
        raise ValueError("call_id does not match the input")
    units = report["qa_units"]
    status = report["qa_status"]
    if status == "absent" and units:
        raise ValueError("Absent Q&A cannot contain graded units")
    if status in ("visibly_incomplete", "speaker_roles_unclear") and not report["data_notes"]:
        raise ValueError("Explain the Q&A limitation in data_notes")

    question_position = 0
    for i, unit in enumerate(units, 1):
        if unit["unit_id"] != i:
            raise ValueError(f"Expected consecutive unit_id {i}")
        question = unit["question_excerpt"]
        question_position = locate(current, question, f"unit {i} question_excerpt", question_position)
        locate(current, unit["answer_excerpt"], f"unit {i} answer_excerpt", question_position + len(question))
        check_attribution(current, unit, "management_speaker")

    for entry in report["guidance"]:
        locate(current, entry["evidence_quote"], "guidance evidence_quote")
    for entry in report["cautious_evidence"]:
        locate(current, entry["quote"], "cautious_evidence quote")
        check_attribution(current, entry, "speaker")

    if prior is None and report["biggest_narrative_shift_vs_prior_quarter"] is not None:
        raise ValueError("A narrative shift requires a prior-quarter transcript")
    expected = {"graded_unit_count": len(units),
                "nervousness_score_0_10": summarize(units, status)}
    if finalize:
        report.update(expected)
        if prior is None and MISSING_PRIOR not in report["data_notes"]:
            report["data_notes"].append(MISSING_PRIOR)
    else:
        if prior is None and not report["data_notes"]:
            raise ValueError("Record the missing prior-quarter transcript in data_notes")
        for field, value in expected.items():
            if report[field] != value:
                raise ValueError(f"{field} should be {value}")
    return report
