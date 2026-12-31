"""Relecture humaine des réponses (colonnes « Exactitude » et « Hallucination » des rapports).

Les jugements sont saisis à la main dans evaluation/relecture.json, avec une clé par réponse :
« système:question » pour les comparaisons (rag:C1, agent_docs:C1, agent:C1, multi:C2), « F12 » pour
un test fonctionnel. Les rapports les relisent à chaque génération ; une réponse absente est « non relue ».
"""

import json
from pathlib import Path

REVIEW_FILE = Path(__file__).resolve().parent / "relecture.json"
NOT_REVIEWED = {"exactitude": "non relue", "hallucination": "non relue"}


def review(key: str) -> dict:
    reviews = json.loads(REVIEW_FILE.read_text(encoding="utf-8")) if REVIEW_FILE.exists() else {}
    return {**NOT_REVIEWED, **reviews.get(key, {})}
