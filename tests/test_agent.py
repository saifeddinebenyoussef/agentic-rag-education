"""Test de l'agent (étape 3) : une question par source, puis une question combinée.

Usage :
  python -m tests.test_agent              # les 4 questions
  python -m tests.test_agent doc sql      # une sélection : doc | sql | web | combinee

Affiche, pour chaque question : la trace (décisions, actions, observations, réflexion),
la réponse, les sources citées regroupées par type et le comptage des appels LLM.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from agent.graph import build_agent  # noqa: E402
from agent.tracing import format_event  # noqa: E402

QUESTIONS = {
    "doc": ("Pourquoi les modèles d'IA générative sont-ils qualifiés de boîtes noires ?", {"doc"}),
    "sql": ("Combien d'heures de formation à l'éthique de l'IA ont été suivies dans chaque ville ? "
            "Quelle ville arrive en tête ?", {"sql"}),
    "web": ("Quelles initiatives récentes l'UNESCO a-t-elle annoncées en 2026 sur l'IA dans l'éducation ?", {"web"}),
    "combinee": ("Quelle dimension du référentiel UNESCO de compétences des enseignants est la moins couverte "
                 "par les formations de la base, et que recommande l'UNESCO pour cette dimension ?", {"sql", "doc"}),
}


def print_trace(trace: list[dict]) -> None:
    for i, e in enumerate(trace, start=1):
        if e["type"] != "question":
            print(f"  {i:>2}. {format_event(e)}")


def print_sources(groups: dict) -> None:
    for s in groups["doc"]:
        print(f"  [{s['id']}] {s['label']} — {s['url']}")
    for s in groups["sql"]:
        print(f"  [{s['id']}] {s['label']} — requête : {s['query']}")
    for s in groups["web"]:
        print(f"  [{s['id']}] {s['label']} — {s['url']} (moteur : {s['moteur']})")


def print_usage(usage: dict) -> None:
    print(f"  {'catégorie':<12} {'appels':>6} {'entrée':>8} {'sortie':>8}")
    for cat, u in usage.items():
        print(f"  {cat:<12} {u['appels']:>6} {u['tokens_entree']:>8} {u['tokens_sortie']:>8}")


def main(selected: list[str]) -> None:
    agent = build_agent(config)
    results = {}
    for name in selected:
        question, expected = QUESTIONS[name]
        r = agent.ask(question, thread_id=f"test-{name}")
        results[name] = r
        print(f"\n{'=' * 100}\n[{name}] {question}\n{'=' * 100}\nTRACE")
        print_trace(r["trace"])
        print(f"\nRÉPONSE ({r['duree']} s dont calcul {r['calcul']} s et attente {r['attente']} s, "
              f"{r['appels_outils']} appel(s) d'outils, {r['corrections']} correction(s))\n")
        print(r["texte"])
        print("\nSOURCES CITÉES")
        print_sources(r["sources"])
        print("\nCOMPTAGE DES APPELS LLM")
        print_usage(r["usage"])
        flags = [f"limites : {r['limites']}"] if r["limites"] else []
        flags += ["RÉPONSE COUPÉE (max_tokens)"] if r["coupee"] else []
        flags += [f"ERREUR : {r['erreur']}"] if r["erreur"] else []
        print("\nINDICATEURS :", "; ".join(flags) if flags else "aucune limite atteinte, aucune réponse coupée, aucune erreur")

        used = {k for k, v in r["sources"].items() if v}
        print(f"Sources attendues : {sorted(expected)} ; citées : {sorted(used)}"
              f" → {'OK' if expected <= used else 'À REGARDER'}")

    out = Path(__file__).resolve().parent / "test_agent_last_run.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"\nRésultats complets : {out}")


if __name__ == "__main__":
    main(sys.argv[1:] or list(QUESTIONS))
