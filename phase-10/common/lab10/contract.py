"""The narrow storage contract every backend implements. Storage only: no policy, no authorization, no ranking rules.
Namespaces are tuples/lists of strings; a prefix matches whole elements (('t','alice') never matches ('t','alice2')).
Policy (who may do what, provenance, supersession, expiry, cascade) lives in `service.MemoryService`, which the application owns.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class Hit:
    ns: tuple
    key: str
    value: dict
    score: float | None = None


class Backend(ABC):
    name = "?"

    @abstractmethod
    def put(self, ns, key, value: dict): ...
    @abstractmethod
    def get(self, ns, key) -> dict | None: ...
    @abstractmethod
    def search(self, ns_prefix, query: str, k: int) -> list[Hit]: ...
    @abstractmethod
    def delete(self, ns, key) -> None: ...
    @abstractmethod
    def delete_prefix(self, ns_prefix) -> int: ...
    @abstractmethod
    def list(self, ns_prefix) -> list[Hit]: ...
    @abstractmethod
    def residue(self, text: str) -> bool:
        """True if `text` (case-insensitive) is still present anywhere the engine keeps data (values, indexes, history, logs it owns)."""

    def reset(self): ...
    def close(self): ...
    def versions(self) -> dict:
        return {}
