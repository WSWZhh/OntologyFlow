"""Identifier normalization and value coercion helpers.

The ontology keeps human-friendly labels (including Chinese or punctuated BFO labels),
while Python / PyEcore need valid identifiers.  Everything here is deterministic and
UI-independent so the generated Python code and the runtime metamodel always agree.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Iterable

ATTRIBUTE_TYPES = ("str", "int", "float", "bool")
DEFAULT_NAMESPACE = "Enterprise"
_SNAKE_RE = re.compile(r"^[a-z_][a-z0-9_]*$")
_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_CAMEL_BOUNDARY_1 = re.compile(r"(.)([A-Z][a-z]+)")
_CAMEL_BOUNDARY_2 = re.compile(r"([a-z0-9])([A-Z])")


def _ascii_chunks(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9]+", text)


def _fallback_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:6].upper()


def to_pascal(text: str, fallback_prefix: str = "Class") -> str:
    """Convert a display label into a valid, ASCII-safe PascalCase identifier."""
    chunks = _ascii_chunks(text or "")
    if not chunks:
        return f"{fallback_prefix}{_fallback_hash(text or '')}"
    pieces: list[str] = []
    for chunk in chunks:
        # Split camelCase chunks only when the first character is lower-case; this keeps
        # already-PascalCase names such as ``OrderRepository`` intact.
        if chunk and chunk[0].islower():
            piece = chunk[0].upper() + chunk[1:]
        else:
            piece = chunk
        pieces.append(piece)
    result = "".join(pieces)
    if result[0].isdigit():
        result = "_" + result
    return result or f"{fallback_prefix}{_fallback_hash(text)}"


def to_snake(text: str, fallback_prefix: str = "item") -> str:
    """Convert a display label / CamelCase name into a valid, ASCII snake_case identifier."""
    raw = (text or "").strip()
    if not raw:
        return f"{fallback_prefix}_{_fallback_hash(raw).lower()}"
    # Insert separators between camelCase syllables, then collapse all non-alphanumerics.
    spaced = _CAMEL_BOUNDARY_1.sub(r"\1_\2", raw)
    spaced = _CAMEL_BOUNDARY_2.sub(r"\1_\2", spaced)
    chunks = re.findall(r"[A-Za-z0-9]+", spaced)
    if not chunks:
        return f"{fallback_prefix}_{_fallback_hash(raw).lower()}"
    result = "_".join(chunk.lower() for chunk in chunks)
    if result[0].isdigit():
        result = "_" + result
    return result


def to_namespace(text: str, fallback: str = DEFAULT_NAMESPACE) -> str:
    """Normalize a dotted namespace; every segment becomes a valid PascalCase name."""
    raw = (text or "").strip()
    if not raw:
        return fallback
    segments = [seg for seg in re.split(r"[.\s/\\:]+", raw) if seg]
    if not segments:
        return fallback
    return ".".join(to_pascal(seg, fallback_prefix="Segment") for seg in segments)


def is_snake_identifier(name: str) -> bool:
    return bool(_SNAKE_RE.match(name or "")) and name not in {
        "self",
        "cls",
        "class",
        "def",
        "return",
        "pass",
        "from",
        "import",
        "None",
        "True",
        "False",
    }


def is_python_identifier(name: str) -> bool:
    return bool(_IDENTIFIER_RE.match(name or ""))


def unique_class_python_names(classes: Iterable[Any]) -> dict[str, str]:
    """Assign stable, unique PascalCase Python / PyEcore names to classes.

    ``classes`` must be in ontology order (BFO built-ins first, then custom classes in
    creation order).  Collisions get a numeric suffix (``Object_2``).
    """
    used: set[str] = set()
    result: dict[str, str] = {}
    for cls in classes:
        base = to_pascal(getattr(cls, "name", "") or getattr(cls, "id", ""))
        candidate = base
        index = 2
        while candidate in used:
            candidate = f"{base}_{index}"
            index += 1
        used.add(candidate)
        result[cls.id] = candidate
    return result


def unique_variable_names(ids: Iterable[str], fallback_prefix: str = "item") -> dict[str, str]:
    used: set[str] = set()
    result: dict[str, str] = {}
    for item_id in ids:
        base = to_snake(item_id, fallback_prefix=fallback_prefix)
        candidate = base
        index = 2
        while candidate in used:
            candidate = f"{base}_{index}"
            index += 1
        used.add(candidate)
        result[item_id] = candidate
    return result


def coerce_value(type_name: str, value: Any, *, field_label: str = "值") -> Any:
    """Coerce a JSON / form value to one of the supported attribute types."""
    if type_name not in ATTRIBUTE_TYPES:
        raise ValueError(f"不支持的属性类型：{type_name}")
    if type_name == "str":
        if value is None:
            return ""
        return str(value)
    if type_name == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value)
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"true", "1", "yes", "y", "是", "真", "on"}:
                return True
            if lowered in {"false", "0", "no", "n", "否", "假", "off", ""}:
                return False
        raise ValueError(f"{field_label} 需要布尔值（True/False），当前为 {value!r}")
    if type_name == "int":
        if isinstance(value, bool):
            raise ValueError(f"{field_label} 需要整数，当前为布尔值")
        if isinstance(value, int):
            return value
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, str):
            text = value.strip()
            if text == "":
                return 0
            try:
                return int(text)
            except ValueError as exc:
                raise ValueError(f"{field_label} 需要整数，当前为 {value!r}") from exc
        raise ValueError(f"{field_label} 需要整数，当前为 {value!r}")
    # float
    if isinstance(value, bool):
        raise ValueError(f"{field_label} 需要数值，当前为布尔值")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if text == "":
            return 0.0
        try:
            return float(text)
        except ValueError as exc:
            raise ValueError(f"{field_label} 需要数值，当前为 {value!r}") from exc
    raise ValueError(f"{field_label} 需要数值，当前为 {value!r}")


def default_for_type(type_name: str) -> Any:
    return {"str": "", "int": 0, "float": 0.0, "bool": False}.get(type_name, "")


def parse_default_input(type_name: str, text: str) -> Any:
    """Parse default text from the GUI / CLI into a typed scalar."""
    if type_name == "str":
        return str(text)
    if type_name == "bool":
        return coerce_value("bool", text, field_label="默认值")
    if type_name == "int":
        if str(text).strip() == "":
            return 0
        return coerce_value("int", text, field_label="默认值")
    if type_name == "float":
        if str(text).strip() == "":
            return 0.0
        return coerce_value("float", text, field_label="默认值")
    raise ValueError(f"不支持的属性类型：{type_name}")


def format_default(value: Any) -> str:
    if isinstance(value, bool):
        return "True" if value else "False"
    if value is None:
        return ""
    return str(value)
