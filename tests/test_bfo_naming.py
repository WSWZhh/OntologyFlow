"""BFO 2020 provenance, hierarchy and naming helpers."""

from __future__ import annotations

import hashlib

import pytest

from ontologyflow.core.bfo2020 import BFO_ROWS, IRI_PREFIX, LICENSE, NAMESPACE, SOURCE_URL
from ontologyflow.core.naming import (
    ATTRIBUTE_TYPES,
    coerce_value,
    default_for_type,
    format_default,
    is_python_identifier,
    is_snake_identifier,
    parse_default_input,
    to_namespace,
    to_pascal,
    to_snake,
    unique_class_python_names,
    unique_variable_names,
)
from ontologyflow.core.sample import build_bfo_classes, build_bfo_only_snapshot, build_sample_snapshot


# ---------------------------------------------------------------------------
# BFO 2020
# ---------------------------------------------------------------------------

def test_bfo_has_36_unique_classes_with_valid_parents() -> None:
    assert len(BFO_ROWS) == 36
    ids = [row.bfo_id for row in BFO_ROWS]
    assert len(set(ids)) == 36
    assert len({row.label for row in BFO_ROWS}) == 36
    assert BFO_ROWS[0].bfo_id == "BFO:0000001"
    assert BFO_ROWS[0].label == "entity"
    assert BFO_ROWS[0].parent_number is None
    known = set(ids)
    for row in BFO_ROWS:
        if row.parent_number is not None:
            assert f"BFO:{row.parent_number}" in known
        assert row.number in row.iri
        assert row.definition.strip()
        assert row.examples.strip()
        assert row.iri.startswith("http://purl.obolibrary.org/obo/BFO_")


def test_bfo_top_level_structure() -> None:
    by_label = {row.label: row for row in BFO_ROWS}
    assert by_label["continuant"].parent_number == "0000001"
    assert by_label["occurrent"].parent_number == "0000001"
    assert by_label["independent continuant"].parent_number == "0000002"
    assert by_label["generically dependent continuant"].parent_number == "0000002"
    assert by_label["specifically dependent continuant"].parent_number == "0000002"
    assert by_label["process"].parent_number == "0000003"
    assert by_label["material entity"].parent_number == "0000004"
    assert by_label["object"].parent_number == "0000040"
    assert by_label["object aggregate"].parent_number == "0000040"
    assert by_label["function"].parent_number == "0000016"


def test_bfo_source_metadata() -> None:
    assert NAMESPACE == "Bfo2020"
    assert IRI_PREFIX == "http://purl.obolibrary.org/obo/BFO_"
    assert "release-2024-01-29" in SOURCE_URL
    assert "bfo-core.owl" in SOURCE_URL
    assert LICENSE == "CC BY 4.0"


def test_build_bfo_classes_flags_and_layout() -> None:
    classes = build_bfo_classes()
    assert len(classes) == 36
    assert all(cls.is_builtin and cls.is_bfo and not cls.is_tool for cls in classes)
    assert all(cls.kind == "bfo" and cls.bfo_id and cls.iri for cls in classes)
    roots = [cls for cls in classes if cls.parent_id is None]
    assert len(roots) == 1 and roots[0].name == "entity"
    # layout must be deterministic, finite and spread across columns
    xs = {round(cls.x) for cls in classes}
    ys = {round(cls.y) for cls in classes}
    assert len(xs) >= 5
    assert len(ys) >= 10
    assert len({(cls.x, cls.y) for cls in classes}) == 36


def test_bfo_only_snapshot_has_no_instances_or_flows() -> None:
    snap = build_bfo_only_snapshot()
    assert len(snap.classes) == 36
    assert snap.instances == []
    assert snap.flows == []
    sample = build_sample_snapshot()
    assert len(sample.classes) == 45
    custom = [cls for cls in sample.classes if not cls.is_bfo]
    assert len(custom) == 9
    bfo_ids = {cls.id for cls in sample.classes if cls.is_bfo}
    assert all(cls.parent_id in bfo_ids or cls.parent_id in {c.id for c in custom} for cls in custom)


# ---------------------------------------------------------------------------
# Identifier normalization
# ---------------------------------------------------------------------------

def test_to_pascal_variants() -> None:
    assert to_pascal("sales order") == "SalesOrder"
    assert to_pascal("OrderRepository") == "OrderRepository"
    assert to_pascal("order-item 2") == "OrderItem2"
    assert to_pascal("2fast") == "_2fast"
    chinese = to_pascal("订单")
    expected_hash = hashlib.sha1("订单".encode("utf-8")).hexdigest()[:6].upper()
    assert chinese == f"Class{expected_hash}"
    assert to_pascal("订单") == chinese  # deterministic
    assert to_pascal("") == "ClassDA39A3"
    assert to_pascal("", fallback_prefix="Thing").startswith("Thing")


def test_to_snake_variants() -> None:
    assert to_snake("OrderRepository") == "order_repository"
    assert to_snake("order-item") == "order_item"
    assert to_snake("订单") == to_snake("订单")
    assert to_snake("订单").startswith("item_")
    assert to_snake("") == "item_da39a3"
    assert to_snake("123abc") == "_123abc"


def test_to_namespace() -> None:
    assert to_namespace("enterprise.sales order") == "Enterprise.Sales.Order"
    assert to_namespace("") == "Enterprise"
    assert to_namespace("  ", fallback="Core") == "Core"
    assert to_namespace("acme/warehouse:v2") == "Acme.Warehouse.V2"


def test_identifiers() -> None:
    for good in ("order_id", "price", "_private", "a1", "total"):
        assert is_snake_identifier(good)
    for bad in ("OrderId", "order-id", "1abc", "", "class", "def", "self", "None", "has space"):
        assert not is_snake_identifier(bad)
    assert is_python_identifier("Order")
    assert is_python_identifier("_x1")
    assert not is_python_identifier("1Order")
    assert not is_python_identifier("订单")
    assert ATTRIBUTE_TYPES == ("str", "int", "float", "bool")


@pytest.mark.parametrize(
    ("type_name", "value", "expected"),
    [
        ("str", 123, "123"),
        ("str", None, ""),
        ("int", 5, 5),
        ("int", 5.0, 5),
        ("int", " 42 ", 42),
        ("int", "", 0),
        ("float", 2, 2.0),
        ("float", "1,234.5", 1234.5),
        ("float", "", 0.0),
        ("bool", True, True),
        ("bool", 0, False),
        ("bool", "是", True),
        ("bool", "false", False),
        ("bool", "否", False),
        ("bool", "", False),
    ],
)
def test_coerce_value_success(type_name: str, value: object, expected: object) -> None:
    result = coerce_value(type_name, value)
    assert result == expected
    assert type(result) is type(expected)


@pytest.mark.parametrize(
    ("type_name", "value"),
    [
        ("int", "abc"),
        ("int", 1.5),
        ("int", True),
        ("int", None),
        ("float", "abc"),
        ("float", False),
        ("bool", "maybe"),
        ("bool", 2),
        ("decimal", 1.0),
    ],
)
def test_coerce_value_failure(type_name: str, value: object) -> None:
    with pytest.raises(ValueError):
        coerce_value(type_name, value, field_label="字段 x")


def test_default_helpers_and_unique_names() -> None:
    assert default_for_type("str") == ""
    assert default_for_type("int") == 0
    assert default_for_type("float") == 0.0
    assert default_for_type("bool") is False
    assert parse_default_input("int", "7") == 7
    assert parse_default_input("float", "2.5") == 2.5
    assert parse_default_input("bool", "True") is True
    assert parse_default_input("str", "文本") == "文本"
    assert format_default(True) == "True"
    assert format_default(None) == ""

    classes = [
        type("C", (), {"id": "a", "name": "Object"}),
        type("C", (), {"id": "b", "name": "object"}),
        type("C", (), {"id": "c", "name": "OrderRepository"}),
        type("C", (), {"id": "d", "name": "订单"}),
    ]
    names = unique_class_python_names(classes)
    assert names["a"] == "Object"
    assert names["b"] == "Object_2"
    assert names["c"] == "OrderRepository"
    assert names["d"].startswith("Class")

    variables = unique_variable_names(["order_001", "order-001", "x"])
    assert variables == {"order_001": "order_001", "order-001": "order_001_2", "x": "x"}
