"""Indexation du corpus : étapes 1 à 5 (chargement -> stockage dans Chroma).

Usage : python ingest.py
À relancer si le corpus (data/) ou les paramètres (config.py) changent :
la collection est supprimée puis recréée.
"""

import time

import numpy as np

import config
from src.chunking import chunk_pages
from src.embeddings import Embedder
from src.loader import load_documents
from src.preprocessing import parse_documents
from src.vector_store import build_collection, get_client, get_collection, query

CHECK_QUESTION = "Pourquoi les modèles d'IA générative sont-ils qualifiés de boîtes noires ?"
CHECK_K = 5


def main() -> None:
    t_start = time.perf_counter()

    # 1. Loading
    documents = load_documents(config.DATA_DIR)
    print(f"[1] Loading            : {len(documents)} documents, "
          f"{sum(d.page_count for d in documents)} pages")

    # 2. Parsing & Preprocessing
    pages = parse_documents(documents)
    print(f"[2] Parsing            : {len(pages)} pages nettoyées, "
          f"{sum(len(p.text) for p in pages)} caractères")

    # 3. Chunking & Metadata
    chunks = chunk_pages(pages, documents, config.CHUNK_SIZE, config.CHUNK_OVERLAP, config.CHUNK_SEPARATORS)
    print(f"[3] Chunking           : {len(chunks)} chunks "
          f"(taille {config.CHUNK_SIZE}, chevauchement {config.CHUNK_OVERLAP})")

    # 4. Embeddings
    t0 = time.perf_counter()
    embedder = Embedder(config.EMBEDDING_MODEL)
    vectors = embedder.embed_passages(chunks, show_progress=True)
    print(f"[4] Embeddings         : {vectors.shape[0]} vecteurs de dimension {vectors.shape[1]} "
          f"({config.EMBEDDING_MODEL}, {time.perf_counter() - t0:.1f} s)")

    # 5. Indexing & Storage
    client = get_client(config.CHROMA_DIR)
    build_collection(client, config.COLLECTION_NAME, chunks, vectors, config.EMBEDDING_MODEL)
    collection = get_collection(client, config.COLLECTION_NAME, config.EMBEDDING_MODEL)
    print(f"[5] Indexing & Storage : {collection.count()} éléments dans la collection "
          f"« {config.COLLECTION_NAME} » ({config.CHROMA_DIR})")

    # Contrôles
    assert collection.count() == len(chunks), "nombre d'éléments en base différent du nombre de chunks"
    q = embedder.embed_query(CHECK_QUESTION)
    expected = [chunks[i].chunk_id for i in np.argsort(-(vectors @ q))[:CHECK_K]]
    hits = query(collection, q, CHECK_K)
    got = [h["chunk_id"] for h in hits]
    print(f"\nContrôle : « {CHECK_QUESTION} »")
    for h in hits:
        print(f"  {h['score']:.3f}  {h['chunk_id']:22} p. {h['metadata']['original_page']} du PDF original")
    print("  Chroma = recherche en mémoire :", "OK" if got == expected else f"DIFFÉRENT {expected}")

    print(f"\nIndexation terminée en {time.perf_counter() - t_start:.1f} s.")


if __name__ == "__main__":
    main()
