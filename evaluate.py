"""Étape 10 - Évaluation du pipeline RAG sur le jeu de test evaluation/questions.json.

Pour chaque question : retrieval (k par défaut), génération, puis mesures automatiques :
- Retrieval : le document et les pages attendus sont-ils parmi les k chunks ?
  (rappel des pages attendues dans les chunks récupérés)
- Sources : les pages citées dans la réponse font-elles partie des pages attendues ?
- Information insuffisante : la réponse la signale-t-elle quand c'est attendu (et seulement alors) ?
Les critères qualitatifs (exactitude, fidélité) sont jugés à la lecture, dans
evaluation/tableau_evaluation.md.

Usage : python evaluate.py
Sorties : evaluation/resultats.md (détail) et evaluation/resultats.csv (synthèse)
"""

import csv
import json
import time
from pathlib import Path

import config
from src.generator import build_generator
from src.retriever import build_retriever

EVAL_DIR = config.BASE_DIR / "evaluation"


def evaluate_one(item: dict, retriever, generator) -> dict:
    t0 = time.perf_counter()
    retrieval = retriever.retrieve(item["question"], config.TOP_K)
    t_retrieval = time.perf_counter() - t0
    answer = generator.generate(retrieval)

    expected_src, expected_pages = item["expected_source"], set(item["expected_pages"])
    retrieved = [(c["metadata"]["source"], c["metadata"]["original_page"]) for c in retrieval.chunks]
    is_expected = lambda src, page: expected_src and expected_src in src and page in expected_pages
    pages_found = {p for s, p in retrieved if is_expected(s, p)}
    cited = [(s["metadata"]["source"], s["metadata"]["original_page"]) for s in answer.sources]

    answerable = expected_src is not None
    return {
        "id": item["id"],
        "category": item["category"],
        "question": item["question"],
        "expected_answer": item["expected_answer"],
        "expected": f"{expected_src} p. {', '.join(map(str, sorted(expected_pages)))}" if answerable else "—",
        "answer": answer.text or answer.error or "",
        "insufficient": answer.insufficient,
        "llm_called": answer.llm_called,
        "error": answer.error or "",
        "best_score": round(retrieval.best_score, 3),
        "translation": retrieval.translation or "",
        # Retrieval : chunks pertinents (bon document et bonne page) et rappel des pages attendues
        "relevant_chunks": sum(1 for s, p in retrieved if is_expected(s, p)) if answerable else None,
        "k": len(retrieval.chunks),
        "page_recall": round(len(pages_found) / len(expected_pages), 2) if answerable else None,
        # Sources citées : proportion dans les pages attendues
        "cited_sources": "; ".join(s["label"] for s in answer.sources),
        "cited_precision": (round(sum(1 for s, p in cited if is_expected(s, p)) / len(cited), 2)
                            if answerable and cited else None),
        # Information insuffisante : comportement attendu ?
        "insufficient_ok": (not answer.insufficient) if answerable else answer.insufficient,
        "time_retrieval": round(t_retrieval, 2),
        "time_generation": round(answer.elapsed, 2),
        "prompt_tokens": answer.usage.get("prompt_tokens", 0),
        "completion_tokens": answer.usage.get("completion_tokens", 0),
        "chunks": [f"{c['chunk_id']} ({c['score']:.3f}) — {c['metadata'].get('section', '')}"
                   for c in retrieval.chunks],
    }


def fmt(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "✅" if value else "❌"
    return str(value)


def write_outputs(results: list[dict]) -> None:
    EVAL_DIR.mkdir(exist_ok=True)
    columns = ["id", "category", "question", "expected", "best_score", "relevant_chunks", "k",
               "page_recall", "cited_precision", "insufficient", "insufficient_ok", "llm_called",
               "time_retrieval", "time_generation", "prompt_tokens", "completion_tokens",
               "cited_sources", "answer"]
    with open(EVAL_DIR / "resultats.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore", delimiter=";")
        writer.writeheader()
        writer.writerows(results)

    answerable = [r for r in results if r["page_recall"] is not None]
    lines = [
        "# Résultats de l'évaluation (généré par `python evaluate.py`)\n",
        f"Paramètres : k = {config.TOP_K}, seuil = {config.SCORE_THRESHOLD}, "
        f"embeddings `{config.EMBEDDING_MODEL}`, LLM `{config.GROQ_MODEL}`, "
        f"température {config.LLM_TEMPERATURE}.\n",
        "## Synthèse automatique\n",
        "| ID | Catégorie | Score max | Chunks pertinents | Rappel pages | Précision sources | "
        "Info. insuffisante | Comportement attendu | Temps (s) | Tokens (envoyés / générés) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        relevant = f"{r['relevant_chunks']}/{r['k']}" if r["relevant_chunks"] is not None else "—"
        lines.append(
            f"| {r['id']} | {r['category']} | {r['best_score']} | {relevant} | {fmt(r['page_recall'])} | "
            f"{fmt(r['cited_precision'])} | {'oui' if r['insufficient'] else 'non'} | {fmt(r['insufficient_ok'])} | "
            f"{r['time_retrieval'] + r['time_generation']:.1f} | {r['prompt_tokens']} / {r['completion_tokens']} |")
    if answerable:
        mean = lambda key: sum(r[key] for r in answerable if r[key] is not None) / len(answerable)
        lines += ["",
                  f"- **Rappel moyen des pages attendues** (questions du corpus) : {mean('page_recall'):.2f}",
                  f"- **Précision moyenne des sources citées** : "
                  f"{sum(r['cited_precision'] or 0 for r in answerable) / len(answerable):.2f}",
                  f"- **Comportement « information insuffisante » correct** : "
                  f"{sum(r['insufficient_ok'] for r in results)}/{len(results)}",
                  f"- **Temps moyen par question** : "
                  f"{sum(r['time_retrieval'] + r['time_generation'] for r in results) / len(results):.1f} s"]

    lines.append("\n## Détail par question\n")
    for r in results:
        lines += [
            f"### {r['id']} — {r['question']}\n",
            f"- **Catégorie** : {r['category']} · **attendu** : {r['expected']}",
            f"- **Réponse attendue (référence)** : {r['expected_answer']}",
            f"- **Traduction** : {r['translation'] or '—'} · **score max** : {r['best_score']} · "
            f"**LLM appelé** : {'oui' if r['llm_called'] else 'non'}",
            f"- **Sources citées** : {r['cited_sources'] or '—'}",
            "", "**Réponse obtenue :**", "",
            "> " + (r["answer"] or "—").replace("\n", "\n> "),
            "", "<details><summary>Chunks récupérés</summary>", "",
            *[f"{i}. {c}" for i, c in enumerate(r["chunks"], 1)],
            "", "</details>", "",
        ]
    (EVAL_DIR / "resultats.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    items = json.loads((EVAL_DIR / "questions.json").read_text(encoding="utf-8"))
    retriever, generator = build_retriever(config), build_generator(config)
    results = []
    for item in items:
        r = evaluate_one(item, retriever, generator)
        results.append(r)
        print(f"{r['id']} score {r['best_score']:.3f} | rappel pages {fmt(r['page_recall']):4} | "
              f"précision sources {fmt(r['cited_precision']):4} | insuffisant {fmt(r['insufficient'])} "
              f"(attendu {fmt(r['insufficient_ok'])}) | {r['time_retrieval'] + r['time_generation']:.1f} s")
    write_outputs(results)
    print(f"\nRésultats écrits dans {EVAL_DIR / 'resultats.md'} et resultats.csv")


if __name__ == "__main__":
    main()
