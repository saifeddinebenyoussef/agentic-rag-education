"""Test RÉEL du vérificateur web (agent supplémentaire) : appels LLM Groq et pages web réelles.

À lancer après les tests fonctionnels et la comparaison, avec le quota restant :
environ 4 à 5 requêtes gpt-oss-120b par question (agent, réflexion, vérificateur) et 1 à 3
requêtes gpt-oss-20b (garde-fou, traduction). Cache web activé : la question C5 réutilise
les résultats de recherche enregistrés pendant la comparaison.

Pour chaque question : réponse finale, verdict par affirmation (confirmée / corrigée / non
vérifiable), pages lues ou inaccessibles, réponse d'origine si elle a été corrigée, coût du
vérificateur (catégorie « verification_web ») à côté du reste.

Usage :
  python -m tests.test_web_verifier_live          # 2 questions
  python -m tests.test_web_verifier_live --une    # 1 question (C5)
Sorties : evaluation/verificateur_web.md, evaluation/verificateur_web_resultats.json
"""

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402

QUESTIONS = [
    "Qu'a annoncé l'UNESCO lors de la Digital Learning Week 2026 au sujet de l'IA dans l'éducation ?",   # = C5
    "Quelles initiatives récentes l'UNESCO a-t-elle annoncées en 2026 sur l'IA dans l'éducation ?",
]
OUT_JSON = config.BASE_DIR / "evaluation" / "verificateur_web_resultats.json"
OUT_MD = config.BASE_DIR / "evaluation" / "verificateur_web.md"
SEP = "=" * 100


def main(argv: list[str]) -> None:
    from agent.graph import build_agent
    from agent.tracing import format_event
    from src.retriever import build_retriever

    questions = QUESTIONS[:1] if "--une" in argv else QUESTIONS
    agent = build_agent(config, build_retriever(config), web_cache=True, web_check=True)
    results, lines = [], [f"# Vérificateur web : test réel\n\nGénéré le {datetime.now():%d/%m/%Y à %H:%M} "
                            f"(`{config.GROQ_MODEL}`, cache web activé).\n"]
    for i, q in enumerate(questions, start=1):
        print(f"\n{SEP}\nQ{i} : {q}\n{SEP}")
        r = agent.ask(q, thread_id=f"verif-{i}-{datetime.now():%H%M%S}")
        for e in r["trace"]:
            if e["type"] not in ("question", "reponse_proposee"):
                print(format_event(e, width=160))
        v = r.get("verification_web")
        usage = r["usage"]
        cost = usage.get("verification_web", {"appels": 0, "tokens_entree": 0, "tokens_sortie": 0})
        print(f"\nRéponse finale :\n{r['texte']}\n")
        print(f"Vérificateur : {cost['appels']} appel(s), {cost['tokens_entree']} → {cost['tokens_sortie']} tokens | "
              f"total de la question : {usage['total']['appels']} appel(s) | {r['duree']:.1f} s")
        results.append({"question": q, "resultat": r})
        OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")

        lines.append(f"## Q{i}. {q}\n")
        lines.append("> " + "\n> ".join(r["texte"].splitlines() or [""]) + "\n")
        if not v:
            why = r.get("erreur") or ("aucune source web citée" if not r["sources"]["web"] else "vérificateur non exécuté")
            lines.append(f"Vérificateur non exécuté : {why}.\n")
        else:
            lines.append("| Source | Statut | Affirmation | Correction | Extrait de la page |\n|---|---|---|---|---|")
            for c in v["affirmations"]:
                lines.append(f"| {c['source']} | {c['statut']} | {c['affirmation']} | {c.get('correction') or ''} | "
                             f"{c.get('extrait') or c.get('motif') or ''} |".replace("\n", " "))
            lines.append("")
            lines += [f"- [{p['id']}] {p['statut']} — {p['url']}" + (f" ({p['erreur']})" if p.get("erreur") else
                      f" ({p['caracteres']} caractères)") for p in v["pages"]]
            if v.get("texte_original"):
                lines.append("\nRéponse avant correction :\n\n> " + "\n> ".join(v["texte_original"].splitlines()))
            for extra in (v.get("note"), v.get("erreur")):
                if extra:
                    lines.append(f"\n*{extra}*")
        lines.append(f"\nCoût du vérificateur : {cost['appels']} appel(s), {cost['tokens_entree']} / "
                     f"{cost['tokens_sortie']} tokens ; question entière : {usage['total']['appels']} appel(s), "
                     f"{r['duree']:.1f} s.\n")
        OUT_MD.write_text("\n".join(lines), encoding="utf-8")
        if "Quota journalier" in (r.get("erreur") or ""):
            print("\nQuota journalier Groq atteint : arrêt.")
            break
    print(f"\nRapport : {OUT_MD}")


if __name__ == "__main__":
    main(sys.argv[1:])
