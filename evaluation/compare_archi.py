"""Comparaison architecture 1 (Single Agent) / architecture 2 (multi-agent), sur C1 à C6.

Seul le multi-agent est exécuté. Les résultats de l'agent unique sont repris de
evaluation/comparaison_resultats.json (système « agent » de `python -m evaluation.compare`,
à lancer avant) : rien n'est relancé ni modifié de ce côté. Même modèle, mêmes réglages, mêmes
garde-fous, mêmes limites, même cache web (evaluation/web_cache.json).

Une question n'est exécutée que si le résultat de l'agent unique existe : le quota n'est pas
dépensé pour une mesure sans point de comparaison. Résultats enregistrés après chaque question ;
arrêt propre si le quota journalier est atteint, ou si une réflexion n'a pas pu avoir lieu
(limite de débit) : la question est alors reprise au lancement suivant.

Usage :
  python -m evaluation.compare_archi               # questions non encore faites, puis rapport
  python -m evaluation.compare_archi C4 C6         # questions choisies (relancées)
  python -m evaluation.compare_archi --etat        # ce qui serait exécuté, sans rien lancer
  python -m evaluation.compare_archi --rapport     # régénère rapport, CSV et figures sans appel LLM
  python -m evaluation.compare_archi --pause 30    # pause entre questions (défaut 20 s, non comptée)
Sorties : evaluation/comparaison_architectures.md / .csv, comparaison_archi_resultats.json,
          evaluation/figures/archi_*.png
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
from evaluation import compare as base  # noqa: E402
from evaluation.relecture import review  # noqa: E402

RESULTS_FILE = base.EVAL_DIR / "comparaison_archi_resultats.json"
REPORT_FILE = base.EVAL_DIR / "comparaison_architectures.md"
CSV_FILE = base.EVAL_DIR / "comparaison_architectures.csv"
SYSTEMS = {"agent": "Single Agent", "multi": "Multi-agent"}
COLORS = {"agent": base.COLORS["agent"], "multi": "#6a4ce2"}
QUOTA_HINT = "Relancez la même commande après la réinitialisation du quota : seules les questions restantes seront exécutées."


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def single_results() -> dict:
    """{C1: exécution} de l'agent unique (3 sources), terminées et sans erreur."""
    return {v["id"]: v for v in load(base.RESULTS_FILE).values()
            if v["systeme"] == "agent" and v.get("termine") and not v["resultat"].get("erreur")}


def incomplete(r: dict) -> str | None:
    """Raison pour laquelle l'exécution ne compte pas (à refaire), sinon None."""
    if r.get("erreur"):
        return r["erreur"]
    if any(e["type"] == "erreur" for e in r["trace"]):
        return "un spécialiste n'a pas pu répondre"
    if any(e["type"] == "reflexion" and e.get("erreur") for e in r["trace"]):
        return "la réflexion n'a pas pu avoir lieu"
    return None


def run(todo: list[dict], results: dict, pause: float, agent=None) -> None:
    if agent is None:
        from agent.multi.graph import build_multi_agent
        agent = build_multi_agent(config, web_cache=True)
    for n, q in enumerate(todo):
        if n and pause:
            time.sleep(pause)
        r = agent.ask(q["question"], thread_id=f"archi-{q['id']}-{datetime.now():%H%M%S}")
        ok, why = base.behaviour_ok(q, r)
        problem = incomplete(r)
        results[q["id"]] = {"systeme": "multi", "id": q["id"], "resultat": r, "comportement_ok": ok, "comportement": why,
                            "page_attendue_citee": base.expected_doc_cited(q, r), "termine": problem is None,
                            "modele": config.GROQ_MODEL, "date": datetime.now().isoformat(timespec="seconds")}
        RESULTS_FILE.write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        u = base.main_usage(r)
        print(f"  multi {q['id']} {'OK ' if ok else 'ÉCART'} {r['duree']:>5.1f} s (attente {r['attente']:.1f} s) | "
              f"appels {u['appels']} | tokens {u['tokens_entree']}/{u['tokens_sortie']} | {why}", flush=True)
        if problem:
            print(f"\nArrêt : {problem}\n{QUOTA_HINT}")
            break


# ---------------------------------------------------------------------------
# Sorties
# ---------------------------------------------------------------------------

def plan_text(r: dict) -> str:
    return next((e["texte"] for e in r["trace"] if e["type"] == "plan"), "—")


def web_origin(r: dict) -> str:
    seen = [e["details"].get("cache") for e in r["trace"]
            if e["type"] == "observation" and e["outil"] == "web_search"]
    return "—" if not seen else f"{sum(bool(x) for x in seen)}/{len(seen)}"


def rows_for(questions: list[dict], single: dict, multi: dict) -> list[dict]:
    rows = []
    for q in questions:
        for system, runs in (("agent", single), ("multi", multi)):
            v = runs.get(q["id"])
            if not v or not v.get("termine"):
                continue
            r, u = v["resultat"], base.main_usage(v["resultat"])
            rows.append({"question": q["id"], "type": q["type"], "systeme": SYSTEMS[system], "code": system,
                         "comportement_ok": v["comportement_ok"], "comportement": v["comportement"],
                         "page_attendue_citee": "" if v["page_attendue_citee"] is None else v["page_attendue_citee"],
                         "sources_citees": base.cited_label(r), "appels_outils": r["appels_outils"],
                         "web_en_cache": web_origin(r), "corrections": r["corrections"], "appels_llm": u["appels"],
                         "tokens_entree": u["tokens_entree"], "tokens_sortie": u["tokens_sortie"],
                         "calcul_s": r["calcul"], "attente_s": r["attente"], **review(f"{system}:{q['id']}")})
    return rows


def write_figures(questions: list[dict], rows: list[dict]) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    base.FIG_DIR.mkdir(exist_ok=True)
    ids = [q["id"] for q in questions]
    by_key = {(r["code"], r["question"]): r for r in rows}
    out = []
    for key, title, ylabel, name, fmt in (
            ("appels_llm", "Appels LLM par question (hors garde-fou)", "Appels LLM", "archi_appels.png", "{:.0f}"),
            ("tokens_entree", "Tokens d'entrée par question (hors garde-fou)", "Tokens d'entrée", "archi_tokens.png", "{:.0f}"),
            ("calcul_s", "Temps de calcul par question (hors attentes de reprise)", "Secondes", "archi_temps.png", "{:.1f}")):
        fig, ax = plt.subplots(figsize=(9, 4.2), dpi=150)
        for i, s in enumerate(SYSTEMS):
            xs = [j + (i - 0.5) * 0.36 for j, qid in enumerate(ids) if (s, qid) in by_key]
            ys = [by_key[(s, qid)][key] for qid in ids if (s, qid) in by_key]
            bars = ax.bar(xs, ys, 0.36, color=COLORS[s], edgecolor="#ffffff", linewidth=2, label=SYSTEMS[s], zorder=3)
            ax.bar_label(bars, labels=[fmt.format(y) for y in ys], fontsize=8, color=base.INK, padding=2)
        ax.set_xticks(range(len(ids)), [f"{q['id']}\n{q.get('libelle', q['type'])}" for q in questions],
                      color=base.INK, fontsize=9)
        ax.set_ylabel(ylabel, color=base.INK_2, fontsize=9)
        ax.set_title(title, color=base.INK, fontsize=11, loc="left", pad=28)
        ax.legend(ncol=2, frameon=False, fontsize=9, loc="lower left", bbox_to_anchor=(0, 1.0), labelcolor=base.INK)
        ax.margins(y=0.12)
        ax.grid(axis="y", color=base.GRID, linewidth=0.8, zorder=0)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(base.INK_2)
        ax.tick_params(axis="y", colors=base.INK_2, labelsize=8, length=0)
        ax.tick_params(axis="x", length=0)
        fig.text(0.01, 0.01, "Une exécution par question. Base SQL : données fictives générées par script.",
                 color=base.INK_2, fontsize=7.5)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        fig.savefig(base.FIG_DIR / name, facecolor="#ffffff")
        plt.close(fig)
        out.append(name)
    return out


def write_outputs(questions: list[dict], single: dict, multi: dict) -> None:
    rows = rows_for(questions, single, multi)
    common = [q["id"] for q in questions if len([r for r in rows if r["question"] == q["id"]]) == 2]
    compared = [r for r in rows if r["question"] in common]      # totaux et figures : questions communes seulement
    if rows:
        with CSV_FILE.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";")
            w.writeheader()
            w.writerows(rows)
    figures = write_figures([q for q in questions if q["id"] in common], compared) if compared else []

    summary = ["| Système | Questions | Comportement attendu | Appels LLM | Tokens entrée | Tokens sortie | Outils | "
               "Corrections | Calcul (s) | Attente (s) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for s, label in SYSTEMS.items():
        sel = [r for r in compared if r["code"] == s]
        if sel:
            t = {k: sum(r[k] for r in sel) for k in ("appels_llm", "tokens_entree", "tokens_sortie", "appels_outils",
                                                     "corrections", "calcul_s", "attente_s")}
            summary.append(f"| {label} | {len(sel)} | {sum(r['comportement_ok'] for r in sel)}/{len(sel)} | {t['appels_llm']} | "
                           f"{t['tokens_entree']} | {t['tokens_sortie']} | {t['appels_outils']} | {t['corrections']} | "
                           f"{t['calcul_s']:.1f} | {t['attente_s']:.1f} |")

    table = ["| Question | Système | Comportement attendu | Page attendue citée | Sources citées | Outils | Web en cache | "
             "Corrections | Appels LLM | Tokens (entrée / sortie) | Temps (calcul / attente) | Exactitude | Hallucination |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        table.append(f"| {r['question']} | {r['systeme']} | {base.mark(r['comportement_ok'])} {base.cell(r['comportement'])} | "
                     f"{base.mark(r['page_attendue_citee'])} | {r['sources_citees']} | {r['appels_outils']} | {r['web_en_cache']} | "
                     f"{r['corrections']} | {r['appels_llm']} | {r['tokens_entree']} / {r['tokens_sortie']} | "
                     f"{r['calcul_s']:.1f} s / {r['attente_s']:.1f} s | "
                     f"{base.cell(r['exactitude'])} | {base.cell(r['hallucination'])} |")

    roles, details = {}, []
    for q in questions:
        details.append(f"### {q['id']} — {q['type']}\n\n**{q['question']}**\n\nRéponse attendue : {q['reponse_attendue']}\n")
        for system, runs in (("agent", single), ("multi", multi)):
            v = runs.get(q["id"])
            if not v or not v.get("termine"):
                continue
            r = v["resultat"]
            if q["id"] in common:
                for cat, u in r["usage"].items():
                    if cat not in (*base.EXCLUDED, "total"):
                        line = roles.setdefault((system, cat), {"appels": 0, "tokens_entree": 0, "tokens_sortie": 0})
                        for k in line:
                            line[k] += u[k]
            details.append(f"**{SYSTEMS[system]}** — {v['comportement']} (exécution du {v['date']})\n")
            if system == "multi":
                details.append(f"Plan : {plan_text(r)}\n")
            details.append("> " + "\n> ".join((r["texte"] or "").splitlines() or [""]) + "\n")
    role_table = ["| Système | Rôle | Appels LLM | Tokens entrée | Tokens sortie |", "|---|---|---|---|---|"]
    role_table += [f"| {SYSTEMS[s]} | {cat} | {u['appels']} | {u['tokens_entree']} | {u['tokens_sortie']} |"
                   for (s, cat), u in sorted(roles.items(), key=lambda x: list(SYSTEMS).index(x[0][0]))]

    nl = "\n"
    REPORT_FILE.write_text(f"""# Architecture 1 (Single Agent) contre architecture 2 (multi-agent)

Généré par `python -m evaluation.compare_archi` le {datetime.now():%d/%m/%Y à %H:%M}.
Modèle `{config.GROQ_MODEL}`, mêmes réglages, garde-fous, outils, limites et cache web pour les deux architectures.
Single Agent : résultats repris de `evaluation.compare`. **Base SQL : données fictives générées par script.**

**{len(common)} question(s) comparée(s) sur {len(questions)}**{' : ' + ', '.join(common) if common else ''}. Appels et tokens : hors garde-fou, traduction incluse.
« Web en cache » : recherches web servies par le cache ; une requête formulée autrement par l'autre architecture n'y est pas.
Deux jugements distincts : « Comportement attendu » est un contrôle automatique (réponse sourcée, absence signalée…) ;
« Exactitude » et « Hallucination » viennent d'une relecture humaine (`evaluation/relecture.json`).
{base.replaced_note()}
## Synthèse (questions communes)

{nl.join(summary)}

## Coût par rôle (questions communes)

{nl.join(role_table)}

## Résultats par question

{nl.join(table)}

## Figures

{nl.join(f'![{Path(f).stem}](figures/{f})' for f in figures) or '*(aucune question comparée)*'}

## Détail des réponses

{nl.join(details)}
""", encoding="utf-8")


def main(argv: list[str]) -> None:
    questions = json.loads(base.QUESTIONS_FILE.read_text(encoding="utf-8"))
    pause, ids, it = 20.0, [], iter(argv)
    for a in it:
        if a == "--pause":
            pause = float(next(it))
        elif re.fullmatch(r"C\d+", a, re.I) and a.upper() in {q["id"] for q in questions}:
            ids.append(a.upper())
        elif a not in ("--etat", "--rapport"):
            raise SystemExit(f"argument inconnu : {a}")
    single, multi = single_results(), load(RESULTS_FILE)
    todo = [] if "--rapport" in argv else [
        q for q in questions if (q["id"] in ids if ids else not multi.get(q["id"], {}).get("termine"))]
    ready = [q for q in todo if q["id"] in single]
    waiting = [q["id"] for q in todo if q["id"] not in single]
    if waiting:
        print(f"Sans résultat de l'agent unique : {', '.join(waiting)}. Lancez d'abord : python -m evaluation.compare")
    print(f"À exécuter (multi-agent) : {', '.join(q['id'] for q in ready) or 'rien'}")
    if "--etat" in argv:
        return
    if ready:
        run(ready, multi, pause)
    write_outputs(questions, single, multi)
    print(f"\nRapport : {REPORT_FILE}")


if __name__ == "__main__":
    main(sys.argv[1:])
