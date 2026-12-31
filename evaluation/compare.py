"""Comparaison RAG classique / agent (cahier des charges, section 6).

6 questions communes (evaluation/comparaison_questions.json) : documents (factuelle, synthèse,
absence d'information), SQL, web, combinée SQL + documents. Trois systèmes :
- rag         : RAG classique (src/, inchangé), sur les 6 questions ;
- agent_docs  : agent limité à l'outil Documents, sur C1-C3 (mêmes sources que le RAG classique) ;
- agent       : agent complet (documents + SQL + web, cache web activé), sur les 6 questions.

Mêmes réglages des deux côtés : modèle config.GROQ_MODEL, température 0,2, 1024 tokens,
reasoning_effort low, k = 8, recherche bilingue, seuil 0,78, 3 reprises (5 / 15 / 30 s) sur
limite de débit. Pour le RAG classique, le générateur de src/ est utilisé tel quel ; seule la
boucle de reprise est ajoutée ici (client Groq sans reprise interne) pour mesurer les attentes
comme pour l'agent. Mesures : durée (calcul / attente), appels LLM et tokens hors garde-fou,
sources citées, page attendue citée, comportement attendu (réponse ou absence signalée).
Colonnes « Exactitude » et « Hallucination » : relecture humaine, saisie dans evaluation/relecture.json.

Les résultats sont enregistrés après chaque exécution (reprise possible) ; le script s'arrête
proprement si le quota journalier Groq est atteint. Une pause (non comptée) sépare les
exécutions pour rester sous la limite de tokens par minute de l'offre gratuite.

Usage :
  python -m evaluation.compare                      # exécutions non encore faites, puis rapport
  python -m evaluation.compare rag C4               # systèmes et/ou questions choisis (relancés)
  python -m evaluation.compare --pause 30           # pause entre exécutions (défaut 20 s)
  python -m evaluation.compare --rapport            # régénère rapport, CSV et figures sans appel LLM
  python -m evaluation.compare --reset              # oublie les résultats enregistrés
Sorties : evaluation/comparaison.md, evaluation/comparaison.csv, evaluation/comparaison_resultats.json,
          evaluation/figures/comparaison_*.png
"""

import csv
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from evaluation.relecture import review  # noqa: E402

EVAL_DIR = config.BASE_DIR / "evaluation"
QUESTIONS_FILE = EVAL_DIR / "comparaison_questions.json"
RESULTS_FILE = EVAL_DIR / "comparaison_resultats.json"
REPLACED_FILE = EVAL_DIR / "comparaison_C1_avant_correction.json"   # exécutions remplacées, conservées
REPORT_FILE = EVAL_DIR / "comparaison.md"
CSV_FILE = EVAL_DIR / "comparaison.csv"
FIG_DIR = EVAL_DIR / "figures"

SYSTEMS = {
    "rag": "RAG classique",
    "agent_docs": "Agent (documents seuls)",
    "agent": "Agent (3 sources)",
}
EXCLUDED = ("garde-fou", "verification_web")   # exclus des mesures (garde-fou ; agent supplémentaire, désactivé ici)
QUOTA_MARK = "Quota journalier"
DOC_TITLES = {"guidance": "guidance for generative ai", "teachers": "framework for teachers",
              "students": "framework for students"}
KIND_LABEL = {"doc": "documents", "sql": "SQL", "web": "web"}
ABSENCE = re.compile(
    r"aucun|aucune|ne (figure|contient|mentionne|dispose|permet|trouve|précise|donne)|n['’](apparaît|existe|ai trouvé|a été trouvé|y a pas)"
    r"|pas d['’]information|pas de (donnée|résultat|trace|chiffre|mention)|introuvable|insuffisant"
    r"|ne sont pas disponibles|non disponible|pas disponible", re.I)


def runs_for(questions: list[dict]) -> list[tuple[str, dict]]:
    """Exécutions prévues, question par question (les 3 systèmes à la suite)."""
    out = []
    for q in questions:
        for system in SYSTEMS:
            if system != "agent_docs" or q["docs_seules"]:
                out.append((system, q))
    return out


# ---------------------------------------------------------------------------
# RAG classique (src/ inchangé), avec mesure des appels et des attentes
# ---------------------------------------------------------------------------

class ClassicRunner:
    def __init__(self, base_retriever):
        from groq import Groq

        from agent.tracing import CountingGroq, UsageTracker
        from src.generator import Generator
        from src.retriever import Retriever

        self.tracker = UsageTracker()
        groq_client = base_retriever.groq_client
        # même retriever (modèle, collection, seuil) ; traduction comptée comme dans l'outil Documents
        self.retriever = Retriever(base_retriever.embedder, base_retriever.collection,
                                   CountingGroq(groq_client, self.tracker, "traduction") if groq_client else None,
                                   base_retriever.translation_model, base_retriever.threshold)
        # générateur du RAG classique, mêmes réglages ; reprises gérées ci-dessous (attentes mesurées)
        client = Groq(api_key=config.GROQ_API_KEY, timeout=config.LLM_TIMEOUT, max_retries=0)
        self.generator = Generator(client, config.GROQ_MODEL, config.LLM_TEMPERATURE,
                                   config.LLM_MAX_TOKENS, config.LLM_REASONING_EFFORT)

    def _generate(self, retrieval):
        from agent.llm import RETRY_PAUSES, RETRYABLE, _retry_after, api_error_message, is_daily_quota_error
        from src.prompt import build_messages

        gen = self.generator
        direct = gen._no_call_answer(retrieval)
        if direct:
            return direct, False
        messages, attempt, t0 = build_messages(retrieval.question, retrieval.chunks), 0, time.perf_counter()
        while True:
            try:
                r = gen._request(messages, stream=False)
                break
            except RETRYABLE as e:
                if attempt == len(RETRY_PAUSES) or is_daily_quota_error(e):
                    return gen.finalize("", retrieval, error=api_error_message(e),
                                        elapsed=time.perf_counter() - t0), False
                pause = max(RETRY_PAUSES[attempt], min(_retry_after(e), 60))
                attempt += 1
                self.tracker.sleep("generation", pause, type(e).__name__)
            except Exception as e:
                return gen.finalize("", retrieval, error=api_error_message(e),
                                    elapsed=time.perf_counter() - t0), False
        usage = {"prompt_tokens": r.usage.prompt_tokens, "completion_tokens": r.usage.completion_tokens}
        self.tracker.record("generation", config.GROQ_MODEL, usage["prompt_tokens"], usage["completion_tokens"],
                            time.perf_counter() - t0)
        truncated = r.choices[0].finish_reason == "length"
        return gen.finalize(r.choices[0].message.content or "", retrieval, usage=usage,
                            elapsed=time.perf_counter() - t0), truncated

    def ask(self, question: str) -> dict:
        self.tracker.reset()
        t0 = time.perf_counter()
        retrieval = self.retriever.retrieve(question, config.TOP_K)
        answer, truncated = self._generate(retrieval)
        duration, wait = time.perf_counter() - t0, self.tracker.wait_total()
        docs = [{"id": f"[{', '.join(map(str, s['numbers']))}]", "label": s["label"],
                 "page": s["metadata"]["original_page"], "url": s["metadata"].get("url")} for s in answer.sources]
        return {"texte": answer.text or answer.error or "", "sources": {"doc": docs, "sql": [], "web": []},
                "insuffisant": answer.insufficient, "refus": None, "erreur": answer.error, "limites": [],
                "coupee": truncated, "appels_outils": 0, "corrections": 0, "llm_appele": answer.llm_called,
                "meilleur_score": round(retrieval.best_score, 3), "warnings": retrieval.warnings,
                "usage": self.tracker.summary(), "duree": round(duration, 2), "attente": wait,
                "calcul": round(duration - wait, 2), "trace": []}


# ---------------------------------------------------------------------------
# Critères automatiques
# ---------------------------------------------------------------------------

def main_usage(r: dict) -> dict:
    keep = [u for k, u in r["usage"].items() if k not in (*EXCLUDED, "total")]
    return {key: sum(u[key] for u in keep) for key in ("appels", "tokens_entree", "tokens_sortie")}


def expected_doc_cited(q: dict, r: dict):
    """True/False si un document (et une page) attendu est cité ; None si sans objet."""
    if not q["expected_source"]:
        return None
    title = DOC_TITLES[q["expected_source"]]
    pages = set(q["expected_pages"])
    return any(title in s["label"].lower() and (not pages or s.get("page") in pages) for s in r["sources"]["doc"])


def behaviour_ok(q: dict, r: dict) -> tuple[bool, str]:
    if r.get("erreur"):
        return False, f"erreur : {r['erreur']}"
    if r.get("refus"):
        return False, f"refus ({r['refus']})"
    if q["attendu"] == "absence":
        ok = bool(r["insuffisant"] or ABSENCE.search(r["texte"]))
        return ok, "absence signalée" if ok else "absence non signalée"
    if r["insuffisant"]:
        return False, "« information insuffisante »"
    cited = {k for k, v in r["sources"].items() if v}
    missing = set(q["sources_attendues"]) - cited
    if missing:
        return False, f"réponse, sans source {', '.join(KIND_LABEL[k] for k in sorted(missing))}"
    return True, "réponse sourcée"


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------

def load_results() -> dict:
    return json.loads(RESULTS_FILE.read_text(encoding="utf-8")) if RESULTS_FILE.exists() else {}


def save_results(results: dict) -> None:
    RESULTS_FILE.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def parse_args(argv: list[str]) -> dict:
    args = {"systems": [], "ids": [], "pause": 20.0, "rapport": "--rapport" in argv, "reset": "--reset" in argv}
    it = iter(argv)
    for a in it:
        if a == "--pause":
            args["pause"] = float(next(it))
        elif a in SYSTEMS:
            args["systems"].append(a)
        elif re.fullmatch(r"C\d+", a, re.I):
            args["ids"].append(a.upper())
        elif not a.startswith("--"):
            raise SystemExit(f"argument inconnu : {a} (systèmes : {', '.join(SYSTEMS)} ; questions : C1…C6)")
    return args


def main(argv: list[str]) -> None:
    args = parse_args(argv)
    questions = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    if args["reset"]:
        RESULTS_FILE.unlink(missing_ok=True)
        print("Résultats enregistrés effacés.")
    results = load_results()

    if not args["rapport"]:
        chosen = bool(args["systems"] or args["ids"])
        todo = [(s, q) for s, q in runs_for(questions)
                if (not args["systems"] or s in args["systems"]) and (not args["ids"] or q["id"] in args["ids"])
                and (chosen or not results.get(f"{s}:{q['id']}", {}).get("termine"))]
        if todo:
            from agent.graph import build_agent
            from src.retriever import build_retriever

            base = build_retriever(config)
            runners = {}
            names = ", ".join(f"{s}:{q['id']}" for s, q in todo)
            print(f"{len(todo)} exécution(s) : {names}")
            for n, (system, q) in enumerate(todo):
                if n and args["pause"]:
                    time.sleep(args["pause"])      # limite de tokens par minute (non compté)
                if system not in runners:
                    runners[system] = (ClassicRunner(base) if system == "rag" else
                                       build_agent(config, base, enabled=("doc",) if system == "agent_docs"
                                                   else ("doc", "sql", "web"), web_cache=True))
                runner = runners[system]
                r = (runner.ask(q["question"]) if system == "rag"
                     else runner.ask(q["question"], thread_id=f"cmp-{system}-{q['id']}-{datetime.now():%H%M%S}"))
                ok, why = behaviour_ok(q, r)
                quota = QUOTA_MARK in (r.get("erreur") or "")
                results[f"{system}:{q['id']}"] = {"systeme": system, "id": q["id"], "resultat": r, "comportement_ok": ok,
                                                  "comportement": why, "page_attendue_citee": expected_doc_cited(q, r),
                                                  "termine": not quota, "date": datetime.now().isoformat(timespec="seconds")}
                save_results(results)
                u = main_usage(r)
                print(f"  {system:<10} {q['id']} {'OK ' if ok else 'ÉCART'} {r['duree']:>5.1f} s "
                      f"(attente {r['attente']:.1f} s) | appels {u['appels']} | tokens {u['tokens_entree']}/{u['tokens_sortie']}"
                      f" | {why}")
                if quota:
                    print("\nQuota journalier Groq atteint : arrêt. Relancez la même commande après la réinitialisation.")
                    break
        else:
            print("Toutes les exécutions sont faites (--reset pour tout relancer, ou indiquez systèmes / questions).")
    write_outputs(questions, results)
    print(f"\nRapport : {REPORT_FILE}\nCSV : {CSV_FILE}\nFigures : {FIG_DIR}")


# ---------------------------------------------------------------------------
# Sorties : Markdown, CSV, figures
# ---------------------------------------------------------------------------

def cell(text) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def cited_label(r: dict) -> str:
    return ", ".join(f"{KIND_LABEL[k]} ({len(v)})" for k, v in r["sources"].items() if v) or "—"


def flat_rows(questions: list[dict], results: dict) -> list[dict]:
    rows = []
    for system, q in runs_for(questions):
        res = results.get(f"{system}:{q['id']}")
        if not res or not res.get("termine"):
            continue
        r, u = res["resultat"], main_usage(res["resultat"])
        page = res["page_attendue_citee"]
        rows.append({"question": q["id"], "type": q["type"], "systeme": SYSTEMS[system], "code_systeme": system,
                     "comportement_ok": res["comportement_ok"], "comportement": res["comportement"],
                     "page_attendue_citee": "" if page is None else page, "sources_citees": cited_label(r),
                     "appels_outils": r["appels_outils"], "corrections": r["corrections"],
                     "appels_llm": u["appels"], "tokens_entree": u["tokens_entree"], "tokens_sortie": u["tokens_sortie"],
                     "duree_s": r["duree"], "calcul_s": r["calcul"], "attente_s": r["attente"],
                     "coupee": r["coupee"], **review(f"{system}:{q['id']}")})
    return rows


def write_outputs(questions: list[dict], results: dict) -> None:
    rows = flat_rows(questions, results)
    if rows:
        with CSV_FILE.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";")
            w.writeheader()
            w.writerows(rows)
    figures = write_figures(questions, rows) if rows else []
    write_report(questions, results, rows, figures)


def mark(value) -> str:
    return "—" if value in ("", None) else ("✅" if value else "❌")


def totals(rows: list[dict], system: str, ids: set[str]) -> dict:
    sel = [r for r in rows if r["code_systeme"] == system and r["question"] in ids]
    return {"n": len(sel), "ok": sum(r["comportement_ok"] for r in sel),
            **{k: round(sum(r[k] for r in sel), 1) for k in ("appels_llm", "tokens_entree", "tokens_sortie",
                                                               "calcul_s", "attente_s")}}


def replaced_note() -> str:
    """Signale les exécutions relancées après une correction (résultats d'origine conservés)."""
    if not REPLACED_FILE.exists():
        return ""
    data = json.loads(REPLACED_FILE.read_text(encoding="utf-8"))
    old = " ; ".join(f"{SYSTEMS[v['systeme']]} {v['id']} : {v['comportement']}" for v in data["executions"].values())
    return (f"\n> **Exécutions relancées.** {data['note']} Résultats d'origine ({old}) conservés dans "
            f"`evaluation/{REPLACED_FILE.name}`.\n")


def write_report(questions: list[dict], results: dict, rows: list[dict], figures: list[str]) -> None:
    planned = len(runs_for(questions))
    table = ["| Question | Type | Système | Comportement attendu | Page attendue citée | Sources citées | Outils | "
             "Corrections | Appels LLM | Tokens (entrée / sortie) | Temps (calcul / attente) | Exactitude | Hallucination |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        table.append(f"| {r['question']} | {cell(r['type'])} | {r['systeme']} | {mark(r['comportement_ok'])} "
                     f"{cell(r['comportement'])} | {mark(r['page_attendue_citee'])} | {r['sources_citees']} | "
                     f"{r['appels_outils']} | {r['corrections']} | {r['appels_llm']} | {r['tokens_entree']} / "
                     f"{r['tokens_sortie']} | {r['calcul_s']:.1f} s / {r['attente_s']:.1f} s | "
                     f"{cell(r['exactitude'])} | {cell(r['hallucination'])} |")

    doc_ids = {q["id"] for q in questions if q["docs_seules"]}
    all_ids = {q["id"] for q in questions}
    summary = ["| Périmètre | Système | Exécutions | Comportement attendu | Appels LLM | Tokens entrée | "
               "Tokens sortie | Calcul (s) | Attente (s) |", "|---|---|---|---|---|---|---|---|---|"]
    for label, ids, systems in (("C1-C3 (documents seuls)", doc_ids, SYSTEMS),
                                ("C1-C6 (6 questions)", all_ids, ("rag", "agent"))):
        for s in systems:
            t = totals(rows, s, ids)
            if t["n"]:
                summary.append(f"| {label} | {SYSTEMS[s]} | {t['n']} | {t['ok']}/{t['n']} | {t['appels_llm']:.0f} | "
                               f"{t['tokens_entree']:.0f} | {t['tokens_sortie']:.0f} | {t['calcul_s']:.1f} | {t['attente_s']:.1f} |")

    details = []
    for q in questions:
        details.append(f"### {q['id']} — {q['type']}\n\n**{q['question']}**\n\nRéponse attendue : {q['reponse_attendue']}\n")
        for system in SYSTEMS:
            res = results.get(f"{system}:{q['id']}")
            if not res or not res.get("termine"):
                continue
            r = res["resultat"]
            details.append(f"**{SYSTEMS[system]}** — {res['comportement']}\n")
            details.append("> " + "\n> ".join((r["texte"] or "").splitlines() or [""]) + "\n")
            srcs = [f"- {s['id']} {s['label']}" for s in r["sources"]["doc"]]
            srcs += [f"- [{s['id']}] base SQL (données fictives) : `{s['query']}`" for s in r["sources"]["sql"]]
            srcs += [f"- [{s['id']}] {s['label']} — {s['url']} (moteur : {s.get('moteur')})" for s in r["sources"]["web"]]
            if srcs:
                details.append("Sources citées :\n" + "\n".join(srcs) + "\n")

    figs = "\n".join(f"![{Path(f).stem}](figures/{Path(f).name})" for f in figures)
    text = f"""# Comparaison RAG classique / agent

Généré par `python -m evaluation.compare` le {datetime.now():%d/%m/%Y à %H:%M}.
Modèle `{config.GROQ_MODEL}` pour les deux systèmes (température {config.LLM_TEMPERATURE}, {config.LLM_MAX_TOKENS} tokens,
reasoning_effort {config.LLM_REASONING_EFFORT}), k = {config.TOP_K}, recherche bilingue, seuil {config.SCORE_THRESHOLD}.
Agent : réflexion à température 0, cache web activé. **Base SQL : données fictives générées par script.**

**{len(rows)} exécution(s) sur {planned} prévues.** Appels LLM et tokens : hors garde-fou (traduction incluse
des deux côtés). Temps : calcul / attente des reprises (limites de débit) ; la pause entre deux exécutions n'est pas comptée.
Deux jugements distincts : « Comportement attendu » est un contrôle automatique (réponse sourcée, absence signalée…) ;
« Exactitude » et « Hallucination » viennent d'une relecture humaine (`evaluation/relecture.json`).
{replaced_note()}
## Synthèse

{chr(10).join(summary)}

## Résultats par question

{chr(10).join(table)}

## Figures

{figs or '*(aucune exécution)*'}

## Détail des réponses

{chr(10).join(details)}
"""
    REPORT_FILE.write_text(text, encoding="utf-8")


# Palette catégorielle par défaut (slots 1-3, validés), surface claire ; une couleur fixe par système.
COLORS = {"rag": "#257de0", "agent_docs": "#f47230", "agent": "#00b894"}
INK, INK_2, GRID = "#191919", "#666666", "#e6e6e6"


def write_figures(questions: list[dict], rows: list[dict]) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIG_DIR.mkdir(exist_ok=True)
    ids = [q["id"] for q in questions]
    measures = (("appels_llm", "Appels LLM par question (hors garde-fou)", "Appels LLM", "comparaison_appels.png"),
                ("tokens_entree", "Tokens d'entrée par question (hors garde-fou)", "Tokens d'entrée",
                 "comparaison_tokens.png"),
                ("calcul_s", "Temps de calcul par question (hors attentes de reprise)", "Secondes",
                 "comparaison_temps.png"))
    by_key = {(r["code_systeme"], r["question"]): r for r in rows}
    systems = [s for s in SYSTEMS if any(r["code_systeme"] == s for r in rows)]
    out = []
    for key, title, ylabel, name in measures:
        fig, ax = plt.subplots(figsize=(9, 4.2), dpi=150)
        fig.patch.set_facecolor("#ffffff")
        width = 0.8 / max(len(systems), 1)
        for i, s in enumerate(systems):
            xs = [j + (i - (len(systems) - 1) / 2) * width for j, qid in enumerate(ids) if (s, qid) in by_key]
            ys = [by_key[(s, qid)][key] for qid in ids if (s, qid) in by_key]
            ax.bar(xs, ys, width, color=COLORS[s], edgecolor="#ffffff", linewidth=2, label=SYSTEMS[s], zorder=3)
        types = {q["id"]: q.get("libelle", q["type"]) for q in questions}
        ax.set_xticks(range(len(ids)), [f"{qid}\n{types[qid]}" for qid in ids], color=INK, fontsize=9)
        ax.set_ylabel(ylabel, color=INK_2, fontsize=9)
        ax.set_title(title, color=INK, fontsize=11, loc="left", pad=28)
        ax.legend(ncol=len(systems), frameon=False, fontsize=9, loc="lower left", bbox_to_anchor=(0, 1.0),
                  labelcolor=INK)
        ax.margins(y=0.08)
        ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(INK_2)
        ax.tick_params(axis="y", colors=INK_2, labelsize=8, length=0)
        ax.tick_params(axis="x", length=0)
        fig.text(0.01, 0.01, "Agent (documents seuls) : C1-C3 uniquement. Base SQL : données fictives générées par script.",
                 color=INK_2, fontsize=7.5)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        path = FIG_DIR / name
        fig.savefig(path, facecolor="#ffffff")
        plt.close(fig)
        out.append(str(path))
    return out


if __name__ == "__main__":
    main(sys.argv[1:])
