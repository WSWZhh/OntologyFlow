"""PyEcore dynamic metamodel: EClass inheritance, EAttributes and EObjects."""

from __future__ import annotations

import pytest
from pyecore.ecore import EBoolean, EClass, EDouble, EInt, EObject, EString

from ontologyflow.core.model import AttributeSpec
from ontologyflow.core.ontology import coerce_instance_values


def test_package_and_class_count(workspace) -> None:
    runtime = workspace.runtime
    desc = runtime.describe()
    assert desc["package"] == "ontologyflow"
    assert desc["ns_uri"] == "http://ontologyflow.local/ontology/ecore"
    assert desc["eclasses"] == 45
    assert desc["eattributes"] == 27
    assert runtime.package.name == "ontologyflow"
    assert runtime.package.nsPrefix == "of"
    assert len(runtime.package.eClassifiers) == 45
    assert all(isinstance(eclass, EClass) for eclass in runtime.eclasses.values())


def test_inheritance_maps_to_esupertypes(workspace) -> None:
    runtime = workspace.runtime
    order = runtime.eclass_for("cls_order")
    bfo_object = runtime.eclass_for("BFO:0000030")
    entity = runtime.eclass_for("BFO:0000001")
    assert order.name == "Order"
    assert bfo_object.name == "Object"
    assert entity.name == "Entity"
    assert bfo_object in order.eSuperTypes
    all_supers = order.eAllSuperTypes()
    assert bfo_object in all_supers
    assert entity in all_supers
    # root has no supertypes
    assert list(entity.eSuperTypes) == []
    # python names are valid & unique
    assert runtime.python_name_for("cls_order") == "Order"
    assert runtime.python_name_for("cls_customer") == "Customer"
    assert len(set(runtime.python_names.values())) == 45


def test_eattribute_types_and_inheritance(workspace) -> None:
    runtime = workspace.runtime
    order_attrs = {attr.name: attr for attr in runtime.eclass_for("cls_order").eAllAttributes()}
    assert order_attrs["order_id"].eType is EString
    assert order_attrs["quantity"].eType is EInt
    assert order_attrs["price"].eType is EDouble
    assert set(order_attrs) == {
        "order_id",
        "customer_name",
        "customer_level",
        "product_name",
        "price",
        "quantity",
        "credit_limit",
        "status",
        "total",
    }
    assert runtime.eattr_names("cls_order")[0] == "order_id"
    assert runtime.eclass_for("cls_customer").findEStructuralFeature("credit_limit").eType is EDouble

    new_cls = workspace.add_class(
        "VipCustomer",
        parent_id="cls_customer",
        kind="domain_model",
        attributes=[
            AttributeSpec("vip_code", "str", "V0"),
            AttributeSpec("active", "bool", True),
            AttributeSpec("tier", "int", 2),
            AttributeSpec("rebate", "float", 0.05),
        ],
    )
    runtime = workspace.runtime
    eclass = runtime.eclass_for(new_cls.id)
    assert eclass.name == "VipCustomer"
    assert eclass.eSuperTypes[0] is runtime.eclass_for("cls_customer")
    attrs = {attr.name: attr for attr in eclass.eAllAttributes()}
    assert attrs["name"].eType is EString  # inherited from Customer
    assert attrs["active"].eType is EBoolean
    assert attrs["tier"].eType is EInt
    assert attrs["rebate"].eType is EDouble
    assert runtime.eattr_names(new_cls.id) == [
        "name",
        "level",
        "credit_limit",
        "vip_code",
        "active",
        "tier",
        "rebate",
    ]
    assert runtime.mro_python_names(new_cls.id)[-2:] == ["Customer", "VipCustomer"]
    assert "Entity" in runtime.mro_python_names(new_cls.id)


def test_instantiate_eobject_with_defaults_and_coercion(workspace) -> None:
    runtime = workspace.runtime
    eobj = runtime.instantiate("cls_order", {})
    assert isinstance(eobj, EObject)
    assert eobj.eClass is runtime.eclass_for("cls_order")
    assert eobj.order_id == "ORD-001"
    assert eobj.quantity == 1
    assert eobj.price == 0.0
    assert eobj.credit_limit == 50000.0
    assert eobj.status == "pending"

    eobj2 = runtime.instantiate(
        "cls_order",
        {
            "order_id": "ORD-9",
            "price": "12.5",
            "quantity": "4",
            "customer_level": "VIP",
        },
    )
    assert eobj2.order_id == "ORD-9"
    assert eobj2.price == 12.5
    assert eobj2.quantity == 4
    assert isinstance(eobj2.quantity, int)
    assert isinstance(eobj2.price, float)


def test_instantiate_rejects_unknown_and_bad_types(workspace) -> None:
    runtime = workspace.runtime
    with pytest.raises(ValueError, match="未知属性"):
        runtime.instantiate("cls_order", {"nope": 1})
    with pytest.raises(ValueError, match="整数"):
        runtime.instantiate("cls_order", {"quantity": "many"})
    with pytest.raises(ValueError, match="数值"):
        runtime.instantiate("cls_order", {"price": "free"})
    with pytest.raises(KeyError):
        runtime.instantiate("does_not_exist", {})


def test_instantiate_all_and_metadata(workspace) -> None:
    items = workspace.eobjects()
    assert len(items) == 3
    by_id = {item.instance_id: item for item in items}
    assert by_id["order_001"].python_name == "Order"
    assert by_id["order_001"].eobject.customer_name == "华星科技"
    assert by_id["order_001"].spec.id == "cls_order"
    assert by_id["order_001"].eclass is workspace.runtime.eclass_for("cls_order")
    assert by_id["customer_01"].eobject.level == "VIP"


def test_is_instance_of_checks_class_and_supertypes(workspace) -> None:
    runtime = workspace.runtime
    eobj = runtime.instantiate("cls_order", {})
    assert runtime.is_instance_of(eobj, "cls_order")
    assert runtime.is_instance_of(eobj, "BFO:0000030")
    assert runtime.is_instance_of(eobj, "BFO:0000001")
    assert not runtime.is_instance_of(eobj, "cls_customer")
    assert not runtime.is_instance_of(eobj, "missing")


def test_runtime_rebuilt_after_class_mutation(workspace) -> None:
    before = workspace.runtime
    cls = workspace.add_class("Invoice", parent_id="cls_order", kind="domain_model", attributes=[AttributeSpec("invoice_no", "str", "INV-1")])
    after = workspace.runtime
    assert after is not before
    assert len(after.eclasses) == 46
    eclass = after.eclass_for(cls.id)
    assert after.eclass_for("cls_order") in eclass.eSuperTypes
    attrs = {attr.name for attr in eclass.eAllAttributes()}
    assert {"order_id", "invoice_no"} <= attrs
    eobj = after.instantiate(cls.id, {"invoice_no": "INV-9", "customer_name": "客户 X"})
    assert eobj.invoice_no == "INV-9"
    assert eobj.customer_name == "客户 X"  # inherited default overridden

    # deleting the class rebuilds again
    workspace.delete_class(cls.id)
    assert len(workspace.runtime.eclasses) == 45
    assert "cls_order" in workspace.runtime.eclasses


def test_coerce_instance_values_shapes(workspace) -> None:
    values = coerce_instance_values(
        workspace.snapshot.classes,
        "cls_order",
        {"order_id": "", "price": None, "quantity": ""},
        use_defaults=True,
    )
    assert values["order_id"] == ""
    assert values["price"] == 0.0
    assert values["quantity"] == 1  # empty non-str falls back to attribute default
    with pytest.raises(ValueError):
        coerce_instance_values(workspace.snapshot.classes, "cls_order", {"ghost": 1})
