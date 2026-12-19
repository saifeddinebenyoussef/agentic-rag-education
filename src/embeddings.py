"""Étape 4 - Embeddings : calcul des embeddings des chunks.

Modèle Sentence Transformers multilingue (intfloat/multilingual-e5-base) :
les questions sont en français, le corpus en anglais. Les modèles e5 exigent
un préfixe : « passage: » pour les textes indexés, « query: » pour les questions.
Les vecteurs sont normalisés (norme 1) : la similarité cosinus est alors un
simple produit scalaire.

Vérification : python -m src.embeddings
"""

import numpy as np
from sentence_transformers import SentenceTransformer

from src.chunking import Chunk

PASSAGE_PREFIX = "passage: "
QUERY_PREFIX = "query: "


class Embedder:
    """Encapsule le modèle d'embedding (chargé une seule fois)."""

    def __init__(self, model_name: str, device: str = "cpu", batch_size: int = 32):
        self.model_name = model_name
        self.batch_size = batch_size
        self.model = SentenceTransformer(model_name, device=device)

    @property
    def dimension(self) -> int:
        return self.model.get_embedding_dimension()

    def _encode(self, texts: list[str], show_progress: bool = False) -> np.ndarray:
        return self.model.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=show_progress,
        )

    def embed_passages(self, chunks: list[Chunk], show_progress: bool = False) -> np.ndarray:
        """Embeddings des chunks (texte enrichi du titre, préfixe « passage: »)."""
        return self._encode([PASSAGE_PREFIX + c.text_for_embedding for c in chunks], show_progress)

    def embed_query(self, question: str) -> np.ndarray:
        """Embedding d'une question (préfixe « query: »)."""
        return self._encode([QUERY_PREFIX + question.strip()])[0]


if __name__ == "__main__":
    import sys
    import time
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import config
    from src.chunking import chunk_pages
    from src.loader import load_documents
    from src.preprocessing import parse_documents

    docs = load_documents(config.DATA_DIR)
    chunks = chunk_pages(parse_documents(docs), docs,
                         config.CHUNK_SIZE, config.CHUNK_OVERLAP, config.CHUNK_SEPARATORS)

    t0 = time.perf_counter()
    embedder = Embedder(config.EMBEDDING_MODEL)
    print(f"Modèle : {config.EMBEDDING_MODEL} (chargé en {time.perf_counter() - t0:.1f} s), "
          f"dimension {embedder.dimension}")

    t0 = time.perf_counter()
    vectors = embedder.embed_passages(chunks, show_progress=True)
    norms = np.linalg.norm(vectors, axis=1)
    print(f"{len(chunks)} chunks encodés en {time.perf_counter() - t0:.1f} s -> matrice {vectors.shape}, "
          f"normes min {norms.min():.4f} / max {norms.max():.4f}")

    # Contrôle interlingue : questions en français, recherche en mémoire (produit scalaire)
    questions = sys.argv[1:] or [
        "Quelles sont les compétences des enseignants en IA ?",
        "Quels sont les niveaux de progression du cadre de compétences pour les élèves ?",
        "Pourquoi les modèles d'IA générative sont-ils qualifiés de boîtes noires ?",
    ]
    for q in questions:
        scores = vectors @ embedder.embed_query(q)
        print(f"\nQ : {q}")
        for i in np.argsort(-scores)[:3]:
            c = chunks[i]
            print(f"  {scores[i]:.3f}  {c.chunk_id:22} p. {c.metadata['original_page']} du PDF original"
                  f" | {c.text[:90].replace(chr(10), ' ')}...")
