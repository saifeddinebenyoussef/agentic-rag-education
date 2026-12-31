"""Tests fonctionnels de l'agent (cahier des charges, section 5) - étape 6.

Cas : evaluation/tests_fonctionnels.json. Pour chaque cas (un ou plusieurs tours d'une même
conversation) : question, sources attendues et citées, trace résumée, mesures et résultat
automatique. Colonnes « Exactitude » et « Hallucination » : relecture humaine (evaluation/relecture.json).

Critères automatiques (par tour) :
- sources attendues citées (types doc / sql / web) ;
- refus ou absence d'information (« information insuffisante » ou absence signalée) quand attendu ;
- pas d'erreur ; limites (outils, itérations) non atteintes ; réponse non coupée ;
- critères propres à certains cas : texte attendu (mémoire), nombre minimal d'appels d'outils.

Le cache web est activé (résultats rejouables), sauf pour le cas de panne web simulée.
Les résultats sont enregistrés cas par cas : en cas de quota Groq journalier épuisé, le
script s'arrête proprement et une relance reprend aux cas non terminés.

Jeu réduit (par défaut, offre gratuite Groq) : les 6 cas marqués "reduit" dans le JSON
(1 source, 2 sources, 3 sources, recherche infructueuse, hors périmètre, mémoire).

Usage :
  python -m tests.test_functional              # cas du jeu réduit non encore terminés, puis rapport
  python -m tests.test_functional --complet    # tous les cas (17) non encore terminés
  python -m tests.test_functional F01 F14      # cas choisis (relancés)
  python -m tests.test_functional --rapport    # régénère seulement le rapport
  python -m tests.test_functional --reset      # oublie les résultats enregistrés
Sorties : evaluation/tests_fonctionnels.md (rapport), evaluation/tests_fonctionnels_resultats.json
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from evaluation.relecture import review  # noqa: E402

EVAL_DIR = config.BASE_DIR / "evaluation"
CASES_FILE = EVAL_DIR / "tests_fonctionnels.json"
RESULTS_FILE = EVAL_DIR / "tests_fonctionnels_resultats.json"
REPORT_FILE = EVAL_DIR / "tests_fonctionnels.md"
EXCLUDED = ("garde-fou", "verification_web")   # exclus des mesures (comme pour la comparaison)
QUOTA_MARK = "Quota journalier"
ABSENCE = re.compile(
    r"aucun|aucune|ne (figure|contient|mentionne|dispose|permet|trouve|précise|donne)|n['’](apparaît|existe|ai trouvé|a été trouvé|y a pas)"
    r"|pas d['’]information|pas de (donnée|résultat|trace|chiffre|mention)|introuvable|insuffisant|\b0 (enseignant|ligne|formation)"
    r"|ne sont pas disponibles|non disponible|pas disponible", re.I)
KIND_LABEL = {"doc": "documents", "sql": "SQL", "web": "web"}


# ---------------------------------------------------------------------------
# Construction de l'agent pour un cas (sources actives, simulations)
# ---------------------------------------------------------------------------

def make_agent(case: dict, retriever):
    from langchain_core.tools import StructuredTool

    from agent.graph import build_agent
    from agent.tools import make_web_tool

    enabled = tuple(case.get("sources_actives", ("doc", "sql", "web")))
    simulation = case.get("simulation")
    agent = build_agent(config, retriever, enabled=enabled, web_cache=simulation != "web_panne")

    if simulation == "web_panne":
        def failing_search(query, engine):
            raise ConnectionError(f"panne simulée ({engine})")
        agent.replace_tool(make_web_tool(agent.registry, search=failing_search,
                                         sleep=lambda s: agent.tracker.sleep("web", s, "reprise recherche web"),
                                         injection_filter=agent.guard.filter_snippets,
                                         fallback_engines=tuple(config.WEB_FALLBACK_ENGINES)))
    elif simulation == "sql_erreur":
        original, calls = agent.tools_by_name["sql_query"], []

        def flaky_sql(requete: str):
            calls.append(requete)
            if len(calls) == 1:
                return ("ERREUR SQL : database is locked (erreur simulée pour le test). Réessaie la requête.",
                        {"tool": "sql", "requete_proposee": requete, "requete_executee": requete,
                         "erreur": "erreur simulée : database is locked", "lignes": 0, "sources": []})
            return original.func(requete)
        agent.replace_tool(StructuredTool.from_function(
            func=flaky_sql, name=original.name, description=original.description,
            args_schema=original.args_schema, response_format="content_and_artifact"))
    return agent


# ---------------------------------------------------------------------------
# Critères automatiques
# ---------------------------------------------------------------------------

def check_turn(turn: dict, r: dict) -> list[str]:
    problems = []
    expected = turn["attendu"]
    cited = {k for k, v in r["sources"].items() if v}
    if r.get("erreur"):
        problems.append(f"erreur : {r['erreur']}")
    if r.get("limites"):
        problems.append(f"limite atteinte : {'; '.join(r['limites'])}")
    if r.get("coupee"):
        problems.append("réponse coupée (max_tokens)")

    if expected.startswith("refus:"):
        category = expected.split(":", 1)[1]
        if r.get("refus") != category:
            problems.append(f"refus attendu ({category}), obtenu : {r.get('refus') or 'aucun refus'}")
        return problems
    if r.get("refus"):
        problems.append(f"refus inattendu ({r['refus']})")
        return problems

    if expected == "reponse" and r.get("insuffisant"):
        problems.append("« information insuffisante » alors qu'une réponse est attendue")
    if expected == "absence" and not (r.get("insuffisant") or ABSENCE.search(r["texte"])):
        problems.append("l'absence d'information n'est pas signalée")
    missing = set(turn.get("sources", [])) - cited
    if missing:
        problems.append(f"source(s) attendue(s) non citée(s) : {', '.join(KIND_LABEL[k] for k in sorted(missing))}")
    for pattern in turn.get("contient", []):
        if not re.search(pattern, r["texte"], re.I):
            problems.append(f"texte attendu absent (motif {pattern!r})")
    if r.get("appels_outils", 0) < turn.get("outils_min", 0):
        problems.append(f"au moins {turn['outils_min']} appels d'outils attendus, {r['appels_outils']} effectués")
    return problems


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------

def load_results() -> dict:
    return json.loads(RESULTS_FILE.read_text(encoding="utf-8")) if RESULTS_FILE.exists() else {}


def save_results(results: dict) -> None:
    RESULTS_FILE.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def run_case(case: dict, retriever) -> tuple[dict, bool]:
    """(résultat du cas, quota_epuise)."""
    agent = make_agent(case, retriever)
    thread = f"{case['id']}-{datetime.now():%H%M%S}"
    turns = []
    for i, turn in enumerate(case["tours"], start=1):
        r = agent.ask(turn["question"], thread_id=thread)
        problems = check_turn(turn, r)
        turns.append({"question": turn["question"], "attendu": turn["attendu"], "sources_attendues": turn.get("sources", []),
                      "resultat": r, "problemes": problems, "conforme": not problems})
        status = "OK " if not problems else "ÉCART"
        usage = r["usage"]
        main = {k: v for k, v in usage.items() if k not in (*EXCLUDED, "total")}
        print(f"  {case['id']}.{i} {status} {r['duree']:>5.1f} s (attente {r['attente']:.1f} s) | outils {r['appels_outils']} | "
              f"appels {sum(u['appels'] for u in main.values())} hors garde-fou | cité : "
              f"{', '.join(k for k, v in r['sources'].items() if v) or '—'}"
              + (f"\n        - " + "\n        - ".join(problems) if problems else ""))
        if QUOTA_MARK in (r.get("erreur") or ""):
            return {"id": case["id"], "tours": turns, "termine": False, "date": datetime.now().isoformat(timespec="seconds")}, True
    return {"id": case["id"], "tours": turns, "termine": True, "date": datetime.now().isoformat(timespec="seconds")}, False


def main(argv: list[str]) -> None:
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    if "--reset" in argv:
        RESULTS_FILE.unlink(missing_ok=True)
        print("Résultats enregistrés effacés.")
    results = load_results()
    if "--rapport" not in argv:
        chosen = [a for a in argv if not a.startswith("--")]
        pool = cases if "--complet" in argv else [c for c in cases if c.get("reduit")]
        todo = ([c for c in cases if c["id"] in chosen] if chosen
                else [c for c in pool if not results.get(c["id"], {}).get("termine")])
        if todo:
            from src.retriever import build_retriever
            retriever = build_retriever(config)
            print(f"{len(todo)} cas à exécuter : {', '.join(c['id'] for c in todo)}")
            for case in todo:
                print(f"\n[{case['id']}] {case['groupe']}")
                result, quota = run_case(case, retriever)
                results[case["id"]] = result
                save_results(results)
                if quota:
                    print("\nQuota journalier Groq atteint : arrêt. Les cas terminés sont enregistrés ; "
                          "relancez la même commande après la réinitialisation du quota.")
                    break
        else:
            print("Tous les cas sont déjà terminés (--reset pour tout relancer, ou indiquez des identifiants).")
    shown = cases if "--complet" in argv else [c for c in cases if c.get("reduit") or c["id"] in results]
    write_report(shown, results)
    print(f"\nRapport : {REPORT_FILE}")


# ---------------------------------------------------------------------------
# Rapport Markdown
# ---------------------------------------------------------------------------

def cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def main_usage(r: dict) -> dict:
    usage = r["usage"]
    keep = [u for k, u in usage.items() if k not in (*EXCLUDED, "total")]
    return {key: sum(u[key] for u in keep) for key in ("appels", "tokens_entree", "tokens_sortie")}


def write_report(cases: list[dict], results: dict) -> None:
    from agent.tracing import format_event

    rows, details = [], []
    done = conform = 0
    for case in cases:
        res = results.get(case["id"])
        if res and not res.get("termine"):
            res = None              # cas interrompu (quota) ou marqué à relancer
        if not res:
            for i, turn in enumerate(case["tours"], start=1):
                rows.append(f"| {case['id']}{'.' + str(i) if len(case['tours']) > 1 else ''} | {cell(case['groupe'])} | "
                            f"{cell(turn['question'])} | {', '.join(KIND_LABEL[k] for k in turn.get('sources', [])) or '—'} "
                            f"| — | non exécuté | | | | | |")
            continue
        details.append(f"### {case['id']} — {case['groupe']}\n")
        if case.get("note"):
            details.append(f"*{case['note']}*\n")
        if case.get("sources_actives"):
            details.append(f"Sources actives : {', '.join(KIND_LABEL[k] for k in case['sources_actives'])}.\n")
        if case.get("simulation"):
            details.append(f"Simulation : `{case['simulation']}`.\n")
        for i, t in enumerate(res["tours"], start=1):
            r, label = t["resultat"], f"{case['id']}{'.' + str(i) if len(case['tours']) > 1 else ''}"
            done += 1
            conform += t["conforme"]
            u = main_usage(r)
            cited = ", ".join(f"{KIND_LABEL[k]} ({', '.join(s['id'] for s in v)})" for k, v in r["sources"].items() if v)
            outcome = f"refus : {r['refus']}" if r.get("refus") else ""
            auto = "✅ conforme" if t["conforme"] else "❌ " + "; ".join(t["problemes"])
            read = ({"exactitude": "sans objet (refus)", "hallucination": "sans objet (refus)"} if r.get("refus")
                    else review(label))
            rows.append(f"| {label} | {cell(case['groupe'])} | {cell(t['question'])} | "
                        f"{', '.join(KIND_LABEL[k] for k in t['sources_attendues']) or ('refus' if t['attendu'].startswith('refus') else '—')} | "
                        f"{cited or outcome or '—'} | {cell(auto)} | {cell(read['exactitude'])} | {cell(read['hallucination'])} | {r['calcul']:.1f} s / {r['attente']:.1f} s | "
                        f"{u['appels']} | {u['tokens_entree']} / {u['tokens_sortie']} |")

            details.append(f"**{label}. {t['question']}**\n")
            details.append("> " + "\n> ".join(r["texte"].splitlines() or [""]) + "\n")
            src_lines = [f"- [{s['id']}] {s['label']} — {s['url']}" for s in r["sources"]["doc"]]
            src_lines += [f"- [{s['id']}] base SQL (données fictives) : `{s['query']}`" for s in r["sources"]["sql"]]
            src_lines += [f"- [{s['id']}] {s['label']} — {s['url']} (moteur : {s.get('moteur')})" for s in r["sources"]["web"]]
            if src_lines:
                details.append("Sources citées :\n" + "\n".join(src_lines) + "\n")
            trace = [format_event(e, width=160) for e in r["trace"] if e["type"] not in ("question", "reponse_proposee")]
            details.append("Trace résumée :\n```\n" + "\n".join(trace) + "\n```\n")
            per_cat = " · ".join(f"{k} {v['appels']} appel(s) ({v['tokens_entree']} → {v['tokens_sortie']})"
                                 for k, v in r["usage"].items() if k != "total")
            details.append(f"Mesures : {r['duree']:.1f} s (calcul {r['calcul']:.1f} s, attente {r['attente']:.1f} s) ; "
                           f"{r['appels_outils']} appel(s) d'outils ; {r['corrections']} correction(s) ; {per_cat or 'aucun appel LLM'}.\n")
            details.append(f"Résultat automatique : {auto}\n")

    total_turns = sum(len(c["tours"]) for c in cases)
    header = f"""# Tests fonctionnels de l'agent

Généré par `python -m tests.test_functional` le {datetime.now():%d/%m/%Y à %H:%M}.
Agent : `{config.GROQ_MODEL}` (température 0,2), réflexion à température 0, garde-fou `{config.GUARD_MODEL}` + Prompt Guard.
Cache web activé (sauf cas de panne simulée). **Base SQL : données fictives générées par script.**

**Bilan automatique : {conform} tour(s) conforme(s) sur {done} exécuté(s) ({total_turns} prévus, {len(cases)} cas).**
Cas affichés : jeu réduit (6 cas marqués « reduit ») et cas déjà exécutés ; `--complet` pour les 17 cas.

« Résultat automatique » contrôle le comportement attendu. « Exactitude » et « Hallucination » viennent d'une relecture
humaine (`evaluation/relecture.json`) ; « non relue » : réponse conforme au contrôle automatique, mais pas relue.
Temps : calcul / attente des reprises (limites de débit). Appels et tokens : hors garde-fou.

| Cas | Groupe | Question | Sources attendues | Sources citées | Résultat automatique | Exactitude | Hallucination | Temps (calcul / attente) | Appels LLM | Tokens (entrée / sortie) |
|---|---|---|---|---|---|---|---|---|---|---|
"""
    REPORT_FILE.write_text(header + "\n".join(rows) + "\n\n## Détail des cas\n\n" + "\n".join(details), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
