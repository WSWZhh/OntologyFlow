"""PyEcore-backed dynamic metamodel.

Every ontology class (BFO 2020 built-ins and user-created classes) becomes a real
``EClass`` inside an ``EPackage``: inheritance maps to ``eSuperTypes`` and data fields
map to typed ``EAttribute``s.  Instances are genuine PyEcore ``EObject``s created from
those dynamic classes, so the GUI is not merely drawing boxes next to a separate data
structure: it really builds and instantiates an Ecore metamodel at runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from pyecore.ecore import (
    EAttribute,
    EBoolean,
    EClass,
    EDouble,
    EInt,
    EObject,
    EPackage,
    EString,
)
from pyecore.resources import global_registry

from ontologyflow.core.model import ClassSpec, InstanceSpec
from ontologyflow.core.naming import unique_class_python_names
from ontologyflow.core.ontology import all_attributes, ancestry, coerce_instance_values

DATATYPE_MAP = {
    "str": EString,
    "int": EInt,
    "float": EDouble,
    "bool": EBoolean,
}

DEFAULT_NS_URI = "http://ontologyflow.local/ontology/ecore"


@dataclass
class InstantiatedObject:
    """A PyEcore EObject plus convenient metadata for inspection / UI."""

    instance_id: str
    class_id: str
    spec: ClassSpec
    eobject: EObject
    eclass: EClass
    python_name: str


class MetamodelRuntime:
    """Builds and owns the runtime Ecore package for one ontology snapshot."""

    def __init__(self, classes: Iterable[ClassSpec], ns_uri: str = DEFAULT_NS_URI):
        self.specs: list[ClassSpec] = list(classes)
        self.spec_by_id: dict[str, ClassSpec] = {spec.id: spec for spec in self.specs}
        self.ns_uri = ns_uri
        self.python_names = unique_class_python_names(self.specs)
        self.package = EPackage(name="ontologyflow", nsURI=ns_uri, nsPrefix="of")
        self.eclasses: dict[str, EClass] = {}
        self.eattributes: dict[str, list[EAttribute]] = {}

        # 1) Create EClasses first so super-type references can resolve in any order.
        for spec in self.specs:
            eclass = EClass(self.python_names[spec.id])
            eclass.abstract = False
            self.eclasses[spec.id] = eclass
            self.package.eClassifiers.append(eclass)

        # 2) Attach inheritance.
        for spec in self.specs:
            if spec.parent_id and spec.parent_id in self.eclasses:
                eclass = self.eclasses[spec.id]
                parent = self.eclasses[spec.parent_id]
                if parent not in eclass.eSuperTypes:
                    eclass.eSuperTypes.append(parent)

        # 3) Attach typed attributes (own attributes only; PyEcore exposes inheritance).
        for spec in self.specs:
            eclass = self.eclasses[spec.id]
            features: list[EAttribute] = []
            for attr in spec.attributes:
                datatype = DATATYPE_MAP.get(attr.type, EString)
                feature = EAttribute(
                    name=attr.name,
                    eType=datatype,
                    defaultValueLiteral=_default_literal(attr.type, attr.default),
                )
                eclass.eStructuralFeatures.append(feature)
                features.append(feature)
            self.eattributes[spec.id] = features

        try:
            global_registry[ns_uri] = self.package
        except Exception:
            # Registration is a convenience for EPackage lookup; the runtime still works
            # via direct references if a host application uses a custom ResourceSet.
            pass

    # -- lookups ---------------------------------------------------------
    def eclass_for(self, class_id: str) -> EClass:
        if class_id not in self.eclasses:
            raise KeyError(f"未知类：{class_id}")
        return self.eclasses[class_id]

    def spec_for(self, class_id: str) -> ClassSpec:
        return self.spec_by_id[class_id]

    def python_name_for(self, class_id: str) -> str:
        return self.python_names[class_id]

    def eattr_names(self, class_id: str) -> list[str]:
        """All EAttribute names including inherited ones, in ontology order."""
        eclass = self.eclass_for(class_id)
        try:
            names = {attr.name for attr in eclass.eAllAttributes()}
        except Exception:
            names = set()
        ordered = [attr.name for attr in all_attributes(self.specs, class_id) if attr.name in names]
        for name in names:
            if name not in ordered:
                ordered.append(name)
        return ordered

    def mro_python_names(self, class_id: str) -> list[str]:
        """Root-first Python class names for the inheritance chain."""
        return [self.python_names.get(cls.id, cls.id) for cls in ancestry(self.specs, class_id)]

    # -- instantiation ---------------------------------------------------
    def instantiate(self, class_id: str, values: dict[str, Any] | None = None) -> EObject:
        """Create a typed PyEcore EObject, coercing values against inherited attributes."""
        eclass = self.eclass_for(class_id)
        coerced = coerce_instance_values(self.specs, class_id, values, use_defaults=True)
        eobject = eclass()
        for attr in all_attributes(self.specs, class_id):
            setattr(eobject, attr.name, coerced[attr.name])
        return eobject

    def instantiate_spec(self, instance: InstanceSpec) -> InstantiatedObject:
        eobject = self.instantiate(instance.class_id, instance.values)
        spec = self.spec_by_id[instance.class_id]
        return InstantiatedObject(
            instance_id=instance.id,
            class_id=instance.class_id,
            spec=spec,
            eobject=eobject,
            eclass=self.eclasses[instance.class_id],
            python_name=self.python_names[instance.class_id],
        )

    def instantiate_all(self, instances: Iterable[InstanceSpec]) -> list[InstantiatedObject]:
        result: list[InstantiatedObject] = []
        for instance in instances:
            if instance.class_id in self.eclasses:
                result.append(self.instantiate_spec(instance))
        return result

    def is_instance_of(self, eobject: EObject, class_id: str) -> bool:
        eclass = self.eclasses.get(class_id)
        if eclass is None:
            return False
        return eobject.eClass is eclass or eclass in eobject.eClass.eAllSuperTypes()

    def describe(self) -> dict[str, Any]:
        return {
            "package": self.package.name,
            "ns_uri": self.package.nsURI,
            "eclasses": len(self.eclasses),
            "eattributes": sum(len(v) for v in self.eattributes.values()),
            "python_names": dict(self.python_names),
        }


def _default_literal(type_name: str, value: Any) -> str:
    if type_name == "bool":
        return "True" if bool(value) else "False"
    if type_name == "str":
        return "" if value is None else str(value)
    if type_name == "int":
        try:
            return str(int(value))
        except (TypeError, ValueError):
            return "0"
    if type_name == "float":
        try:
            return str(float(value))
        except (TypeError, ValueError):
            return "0.0"
    return str(value)
