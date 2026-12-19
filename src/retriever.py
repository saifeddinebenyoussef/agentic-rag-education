"""Étape 6 - Retrieval : recherche des Top-k chunks pertinents.

Recherche bilingue : le corpus est en anglais, les questions en français.
1. La question est traduite en anglais par un petit LLM (Groq).
2. Chaque version (FR et EN) est vectorisée avec le même modèle e5
   (préfixe « query: ») et interrogée dans Chroma (Top-k).
3. Les résultats sont fusionnés : pour chaque chunk on garde le meilleur
   score, puis on retient le Top-k final.
Si Groq est indisponible, la recherche se fait avec la question française seule.

Vérification : python -m src.retriever
"""

from dataclasses import dataclass, field

from groq import Groq

from src.embeddings import Embedder
from src.vector_store import query

TRANSLATION_PROMPT = (
    "Translate the user question into English. Output only the translation, nothing else. "
    "Keep proper nouns and acronyms unchanged. If the question is already in English, repeat it unchanged."
)


@dataclass
class RetrievalResult:
    question: str
    translation: str | None              # traduction anglaise utilisée (None si absente)
    chunks: list[dict]                   # Top-k : chunk_id, text, metadata, score, matched_by
    threshold: float | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def best_score(self) -> float:
        return max((c["score"] for c in self.chunks), default=0.0)

    @property
    def sufficient(self) -> bool:
        """Faux si aucun chunk n'atteint le seuil de pertinence."""
        return bool(self.chunks) and (self.threshold is None or self.best_score >= self.threshold)


def translate_to_english(client: Groq, model: str, question: str) -> str:
    """Traduction de la question en anglais (réponse courte, température 0)."""
    response = client.chat.completions.create(
        model=model,
        temperature=0,
        max_completion_tokens=300,
        reasoning_effort="low",
        include_reasoning=False,
        messages=[{"role": "system", "content": TRANSLATION_PROMPT},
                  {"role": "user", "content": question}],
    )
    return (response.choices[0].message.content or "").strip()


class Retriever:
    def __init__(self, embedder: Embedder, collection, groq_client: Groq | None,
                 translation_model: str, threshold: float | None = None):
        self.embedder = embedder
        self.collection = collection
        self.groq_client = groq_client
        self.translation_model = translation_model
        self.threshold = threshold

    def retrieve(self, question: str, k: int, bilingual: bool = True) -> RetrievalResult:
        question = question.strip()
        warnings, translation = [], None
        if bilingual and self.groq_client is not None:
            try:
                translation = translate_to_english(self.groq_client, self.translation_model, question)
            except Exception as e:  # réseau, quota... : on continue avec la question seule
                warnings.append(f"Traduction indisponible ({type(e).__name__}) : recherche en français seul.")

        queries = [("fr", question)]
        if translation and translation.casefold() != question.casefold():
            queries.append(("en", translation))
        else:
            translation = None

        merged: dict[str, dict] = {}
        for lang, text in queries:
            for hit in query(self.collection, self.embedder.embed_query(text), k):
                best = merged.get(hit["chunk_id"])
                if best is None:
                    merged[hit["chunk_id"]] = {**hit, "matched_by": [lang]}
                else:
                    best["matched_by"].append(lang)
                    if hit["score"] > best["score"]:
                        best.update(score=hit["score"], distance=hit["distance"])

        top = sorted(merged.values(), key=lambda h: h["score"], reverse=True)[:k]
        return RetrievalResult(question, translation, top, self.threshold, warnings)


def build_retriever(cfg) -> Retriever:
    """Assemble le retriever à partir de config.py (modèle, index Chroma, client Groq)."""
    from src.vector_store import get_client, get_collection

    embedder = Embedder(cfg.EMBEDDING_MODEL)
    collection = get_collection(get_client(cfg.CHROMA_DIR), cfg.COLLECTION_NAME, cfg.EMBEDDING_MODEL)
    groq_client = Groq(api_key=cfg.GROQ_API_KEY) if cfg.GROQ_API_KEY else None
    return Retriever(embedder, collection, groq_client, cfg.TRANSLATION_MODEL, cfg.SCORE_THRESHOLD)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import config

    retriever = build_retriever(config)
    questions = sys.argv[1:] or [
        ("Quels sont les niveaux de progression du cadre de compétences pour les élèves ?", "students"),
        ("Quelles sont les compétences des enseignants en IA ?", "teachers"),
        ("Pourquoi les modèles d'IA générative sont-ils qualifiés de boîtes noires ?", "guidance"),
        ("Quelles mesures l'UNESCO recommande-t-elle pour réguler l'IA générative ?", "guidance"),
        ("Quelle est la recette de la pizza margherita ?", None),
        ("Qui a gagné la Coupe du monde de football 2022 ?", None),
    ]
    best_in, best_out = [], []
    for item in questions:
        q, expected = item if isinstance(item, tuple) else (item, "?")
        print(f"\n### {q}  (attendu : {expected or 'hors corpus'})")
        for label, bilingual in (("FR seul   ", False), ("Bilingue  ", True)):
            r = retriever.retrieve(q, config.TOP_K, bilingual=bilingual)
            ids = ", ".join(f"{c['chunk_id']}({c['score']:.3f}{'/' + '+'.join(c['matched_by']) if bilingual else ''})"
                            for c in r.chunks)
            print(f"  {label} max {r.best_score:.3f} | {ids}")
            if bilingual:
                print(f"  Traduction : {r.translation}")
                (best_out if expected is None else best_in).append(r.best_score)
            for w in r.warnings:
                print("  !", w)
    if best_in and best_out:
        print(f"\nScore max (bilingue) - questions du corpus : min {min(best_in):.3f} ; "
              f"hors corpus : max {max(best_out):.3f}")
