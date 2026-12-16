"""JSON Schema subset validator."""

from __future__ import annotations

import random

from ..task import Task

PROMPT = (
    "Write `validate(data, schema) -> list[str]` returning a list of "
    "human-readable error strings; an empty list means valid. Each error "
    "must name the offending path (e.g. `$.address.zip`).\n"
    "Support: `type` (object, array, string, integer, number, boolean, "
    "null), `required`, `properties`, `items`, `enum`, `minimum`, "
    "`maximum`, `minLength`, `maxLength`. Validate recursively."
)

TESTS = """\
from solution import validate

USER_SCHEMA = {
    "type": "object",
    "required": ["name", "age"],
    "properties": {
        "name": {"type": "string", "minLength": 1},
        "age": {"type": "integer", "minimum": 0, "maximum": 150},
        "email": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "address": {
            "type": "object",
            "required": ["zip"],
            "properties": {"zip": {"type": "string", "maxLength": 10}},
        },
    },
}

def test_valid():
    doc = {"name": "Ann", "age": 30, "tags": ["a"], "address": {"zip": "12345"}}
    assert validate(doc, USER_SCHEMA) == []

def test_missing_required():
    errs = validate({"age": 30}, USER_SCHEMA)
    assert any("name" in e for e in errs)

def test_wrong_type():
    errs = validate({"name": "Ann", "age": "thirty"}, USER_SCHEMA)
    assert any("age" in e for e in errs)

def test_range():
    errs = validate({"name": "Ann", "age": 200}, USER_SCHEMA)
    assert any("age" in e for e in errs)

def test_nested_required():
    errs = validate({"name": "Ann", "age": 30, "address": {}}, USER_SCHEMA)
    assert any("zip" in e for e in errs)

def test_array_items():
    errs = validate({"name": "Ann", "age": 30, "tags": ["ok", 5]}, USER_SCHEMA)
    assert any("tags" in e for e in errs)

def test_enum():
    schema = {"type": "string", "enum": ["red", "green"]}
    assert validate("red", schema) == []
    assert validate("blue", schema) != []

def test_min_length():
    errs = validate({"name": "", "age": 30}, USER_SCHEMA)
    assert any("name" in e for e in errs)
"""

REFERENCE = """\
def validate(data, schema, path="$"):
    errors = []
    _check(data, schema, path, errors)
    return errors


def _check(data, schema, path, errors):
    t = schema.get("type")
    if t and not _type_ok(data, t):
        errors.append(f"{path}: expected {t}, got {type(data).__name__}")
        return
    if "enum" in schema and data not in schema["enum"]:
        errors.append(f"{path}: {data!r} not in enum {schema['enum']}")
    if t == "object" and isinstance(data, dict):
        for req in schema.get("required", []):
            if req not in data:
                errors.append(f"{path}.{req}: required property missing")
        for key, subschema in schema.get("properties", {}).items():
            if key in data:
                _check(data[key], subschema, f"{path}.{key}", errors)
    if t == "array" and isinstance(data, list):
        items_schema = schema.get("items", {})
        for i, item in enumerate(data):
            _check(item, items_schema, f"{path}[{i}]", errors)
    if isinstance(data, str):
        if "minLength" in schema and len(data) < schema["minLength"]:
            errors.append(f"{path}: shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(data) > schema["maxLength"]:
            errors.append(f"{path}: longer than maxLength {schema['maxLength']}")
    if isinstance(data, (int, float)) and not isinstance(data, bool):
        if "minimum" in schema and data < schema["minimum"]:
            errors.append(f"{path}: {data} below minimum {schema['minimum']}")
        if "maximum" in schema and data > schema["maximum"]:
            errors.append(f"{path}: {data} above maximum {schema['maximum']}")


def _type_ok(data, t):
    return {
        "object": isinstance(data, dict),
        "array": isinstance(data, list),
        "string": isinstance(data, str),
        "integer": isinstance(data, int) and not isinstance(data, bool),
        "number": isinstance(data, (int, float)) and not isinstance(data, bool),
        "boolean": isinstance(data, bool),
        "null": data is None,
    }[t]
"""


_TYPES = ["object", "array", "string", "integer", "number", "boolean", "null"]
_WILD = [True, False, None, 0, 1, -3, 2.5, "", "red", "abcdefgh", [], [1, "a"], {}, {"k0": 1}]


def inputs(rng: random.Random) -> list[tuple]:
    """(data, schema): random schemas, data that usually fits them and sometimes doesn't."""
    cases = []
    for _ in range(300):
        schema = _schema(rng, 0)
        cases.append((_value(rng, schema), schema))
    return cases


def _schema(rng: random.Random, depth: int) -> dict:
    t = rng.choice(_TYPES if depth < 2 else _TYPES[2:])
    s: dict = {"type": t}
    if t == "object":
        s["properties"] = {f"k{i}": _schema(rng, depth + 1) for i in range(rng.randint(0, 3))}
        required = [k for k in s["properties"] if rng.random() < 0.5]
        if required:
            s["required"] = required
    elif t == "array":
        s["items"] = _schema(rng, depth + 1)
    elif t == "string":
        if rng.random() < 0.4:
            s["minLength"] = rng.randint(0, 3)
        if rng.random() < 0.4:
            s["maxLength"] = rng.randint(3, 6)
        if rng.random() < 0.2:
            s["enum"] = ["red", "green", "blue"][: rng.randint(1, 3)]
    elif t in ("integer", "number"):
        if rng.random() < 0.4:
            s["minimum"] = rng.randint(-5, 0)
        if rng.random() < 0.4:
            s["maximum"] = rng.randint(1, 5)
    return s


def _value(rng: random.Random, s: dict) -> object:
    if rng.random() < 0.15:
        return rng.choice(_WILD)
    t = s["type"]
    if t == "object":
        required = s.get("required", [])
        return {
            k: _value(rng, sub)
            for k, sub in s["properties"].items()
            if (k in required and rng.random() < 0.9) or rng.random() < 0.6
        }
    if t == "array":
        return [_value(rng, s["items"]) for _ in range(rng.randint(0, 3))]
    if t == "string":
        return rng.choice(s["enum"]) if "enum" in s and rng.random() < 0.8 else "abcdefg"[: rng.randint(0, 7)]
    if t == "integer":
        return rng.randint(-7, 7)
    if t == "number":
        return rng.choice([rng.randint(-7, 7), rng.randint(-70, 70) / 10])
    if t == "boolean":
        return rng.choice([True, False])
    return None


def same_verdict(args: tuple, want: object, got: object) -> bool:
    """Error wording is free, so compare the verdict: valid (no errors) or not."""
    return isinstance(got, list) and all(type(e) is str for e in got) and (not want) == (not got)


TASK = Task(
    id="json-schema-validator",
    title="JSON Schema subset validator",
    prompt=PROMPT,
    tests=TESTS,
    reference=REFERENCE,
    entry="validate",
    inputs=inputs,
    same=same_verdict,
)
