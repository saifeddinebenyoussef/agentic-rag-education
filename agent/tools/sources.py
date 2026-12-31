"""Registre des sources consultées pendant une question.

Chaque source reçoit un identifiant stable préfixé par son type :
[D1], [D2]… pour les documents, [S1]… pour les requêtes SQL, [W1]… pour le web.
Si la même source revient (même chunk, même requête, même URL), elle garde son
identifiant : l'agent peut citer [D3] sans ambiguïté même après plusieurs recherches.
Le registre est remis à zéro au début de chaque question.
"""

import threading
from dataclasses import asdict, dataclass, field

PREFIX = {"doc": "D", "sql": "S", "web": "W"}


@dataclass
class Source:
    id: str                       # "D1", "S2", "W3"
    kind: str                     # "doc" | "sql" | "web"
    label: str                    # texte affiché dans la liste des sources
    url: str | None = None
    detail: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


class SourceRegistry:
    def __init__(self):
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        self.sources: dict[str, Source] = {}   # id -> Source, dans l'ordre d'ajout
        self._by_key: dict[tuple, str] = {}
        self._counters = {kind: 0 for kind in PREFIX}

    def add(self, kind: str, key: str, label: str, url: str | None = None, **detail) -> Source:
        with self._lock:
            if (kind, key) in self._by_key:
                return self.sources[self._by_key[(kind, key)]]
            self._counters[kind] += 1
            source = Source(f"{PREFIX[kind]}{self._counters[kind]}", kind, label, url, detail)
            self.sources[source.id] = source
            self._by_key[(kind, key)] = source.id
            return source

    def get(self, source_id: str) -> Source | None:
        return self.sources.get(source_id)

    def all(self) -> list[Source]:
        return list(self.sources.values())
