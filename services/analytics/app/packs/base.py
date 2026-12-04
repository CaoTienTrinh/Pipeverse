from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from app.contracts.models import (
    AnalyzerDescriptor,
    DatasetProfile,
    DomainPackDescriptor,
)


@runtime_checkable
class Analyzer(Protocol):
    id: str
    name: str
    description: str

    def params_schema(self) -> dict[str, Any]: ...

    def is_applicable(self, profile: DatasetProfile) -> bool: ...

    def run(self, df: Any, params: dict[str, Any]) -> dict[str, Any]: ...


@runtime_checkable
class DomainPack(Protocol):
    id: str
    name: str
    description: str

    def match(self, profile: DatasetProfile) -> float: ...

    def column_mapping(self, profile: DatasetProfile) -> dict[str, str]: ...

    def analyzers(self) -> list[Analyzer]: ...

    def dashboard_template(self) -> dict[str, Any]: ...


class PackRegistry:
    def __init__(self) -> None:
        self._packs: dict[str, DomainPack] = {}

    def register(self, pack: DomainPack) -> None:
        self._packs[pack.id] = pack

    def list_descriptors(self) -> list[DomainPackDescriptor]:
        result: list[DomainPackDescriptor] = []
        for pack in self._packs.values():
            result.append(
                DomainPackDescriptor(
                    id=pack.id,
                    name=pack.name,
                    description=pack.description,
                    analyzers=[
                        AnalyzerDescriptor(
                            id=a.id,
                            name=a.name,
                            description=a.description,
                            params_schema=a.params_schema(),
                        )
                        for a in pack.analyzers()
                    ],
                )
            )
        return result


pack_registry = PackRegistry()
