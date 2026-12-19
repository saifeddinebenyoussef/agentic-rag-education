"""Étape 5 - Indexing & Storage : stockage des vecteurs dans Chroma.

- Base persistante sur disque (dossier chroma_db/, non versionné, reconstruit
  par ingest.py).
- Distance cosinus (vecteurs e5 normalisés).
- Les embeddings sont fournis par src.embeddings.Embedder : la fonction
  d'embedding intégrée de Chroma est désactivée, ce qui garantit le même
  modèle et les préfixes e5 pour les chunks et les questions.
"""

from pathlib import Path

import chromadb
import numpy as np
from chromadb.config import Settings
from chromadb.errors import NotFoundError

from src.chunking import Chunk


def get_client(path: Path) -> chromadb.ClientAPI:
    """Client Chroma persistant (télémétrie anonyme désactivée)."""
    return chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False))


def build_collection(client: chromadb.ClientAPI, name: str, chunks: list[Chunk],
                     vectors: np.ndarray, embedding_model: str) -> chromadb.Collection:
    """Supprime puis recrée la collection, et y stocke chunks, vecteurs et métadonnées."""
    try:
        client.delete_collection(name)
    except NotFoundError:
        pass
    collection = client.create_collection(
        name,
        configuration={"hnsw": {"space": "cosine"}},
        metadata={"embedding_model": embedding_model},  # contrôlé au chargement
        embedding_function=None,
    )
    collection.add(
        ids=[c.chunk_id for c in chunks],
        embeddings=vectors,
        documents=[c.text for c in chunks],          # texte d'origine, affiché
        metadatas=[c.metadata for c in chunks],
    )
    return collection


def get_collection(client: chromadb.ClientAPI, name: str, embedding_model: str) -> chromadb.Collection:
    """Ouvre la collection existante ; erreur explicite si l'index est absent ou incompatible."""
    try:
        collection = client.get_collection(name, embedding_function=None)
    except NotFoundError:
        raise RuntimeError("Index introuvable : lancez d'abord « python ingest.py ».") from None
    indexed_with = (collection.metadata or {}).get("embedding_model")
    if indexed_with != embedding_model:
        raise RuntimeError(f"Index construit avec {indexed_with!r}, modèle configuré {embedding_model!r} : "
                           "relancez « python ingest.py ».")
    return collection


def query(collection: chromadb.Collection, query_vector: np.ndarray, k: int) -> list[dict]:
    """Top-k chunks les plus proches : id, texte, métadonnées, distance et score (1 - distance)."""
    res = collection.query(query_embeddings=[query_vector], n_results=k,
                           include=["documents", "metadatas", "distances"])
    return [
        {"chunk_id": cid, "text": doc, "metadata": meta, "distance": dist, "score": 1 - dist}
        for cid, doc, meta, dist in zip(res["ids"][0], res["documents"][0],
                                        res["metadatas"][0], res["distances"][0])
    ]
