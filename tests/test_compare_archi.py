"""evaluation.compare_archi : reprise, arrêt sur quota, réutilisation de l'agent unique. SANS LLM.

Faux agent et faux résultats, écrits dans un dossier temporaire : aucun fichier du projet n'est modifié.
Usage : python -m tests.test_compare_archi [dossier de sortie à conserver]
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation import compare_archi as ca  # noqa: E402
from tests.test_agent_offline import block_network  # noqa: E402


def fake_result(n_calls, error=None, reflection_error=None):
    usage = {"agent": {"appels": n_calls, "tokens_entree": 1500 * n_calls, "tokens_sortie": 200},
             "garde-fou": {"appels": 2, "tokens_entree": 700, "tokens_sortie": 20}}
    usage["total"] = {k: sum(u[k] for u in usage.values()) for k in usage["agent"]}
    return {"texte": "Réponse FACTICE [S1].", "sources": {"doc": [], "sql": [{"id": "S1", "label": "sql"}], "web": []},
            "insuffisant": False, "refus": None, "erreur": error, "limites": [], "coupee": False, "appels_outils": 1,
            "corrections": 0, "usage": usage, "duree": 3.0 * n_calls, "attente": 0.0, "calcul": 3.0 * n_calls,
            "trace": [{"type": "plan", "texte": "1. SQL : factice"}, {"type": "reflexion", "erreur": reflection_error}]}


class FakeAgent:
    def __init__(self, *results):
        self.results, self.questions = list(results), []

    def ask(self, question, thread_id):
        self.questions.append(question)
        return self.results.pop(0)


def main(argv):
    block_network()
    keep = Path(argv[0]) if argv else Path(tempfile.mkdtemp(prefix="compare_archi_"))
    keep.mkdir(parents=True, exist_ok=True)
    questions = json.loads(ca.base.QUESTIONS_FILE.read_text(encoding="utf-8"))
    ca.base.RESULTS_FILE = keep / "comparaison_resultats.json"
    ca.RESULTS_FILE, ca.REPORT_FILE, ca.CSV_FILE = keep / "archi.json", keep / "archi.md", keep / "archi.csv"
    ca.base.FIG_DIR = keep / "figures"
    ca.RESULTS_FILE.unlink(missing_ok=True)

    # agent unique : C1 à C5 faits, C6 interrompu par le quota ; une ligne « rag » à ignorer
    single = {f"agent:{q['id']}": {"systeme": "agent", "id": q["id"], "resultat": fake_result(4), "comportement_ok": True,
                                   "comportement": "factice", "page_attendue_citee": None, "termine": q["id"] != "C6",
                                   "date": "2026-01-01"} for q in questions}
    single["rag:C6"] = {**single["agent:C6"], "systeme": "rag", "termine": True}
    ca.base.RESULTS_FILE.write_text(json.dumps(single), encoding="utf-8")
    before = ca.base.RESULTS_FILE.read_bytes()
    original_run, checks = ca.run, []

    def launch(agent, args=()):
        ca.run = lambda todo, results, pause: original_run(todo, results, 0, agent)
        ca.main(list(args))
        return ca.load(ca.RESULTS_FILE)

    first = FakeAgent(fake_result(6), fake_result(6), fake_result(2, error="Quota journalier de l'API Groq atteint"))
    r = launch(first)
    checks.append(("arrêt sur quota à la 3e question, 2 terminées",
                   len(first.questions) == 3 and [r[k]["termine"] for k in ("C1", "C2", "C3")] == [True, True, False]))
    second = FakeAgent(fake_result(6), fake_result(6, reflection_error="réflexion indisponible (RateLimitError)"))
    r = launch(second)
    checks.append(("reprise à C3 ; C4 sans réflexion : non comptée, arrêt",
                   second.questions == [q["question"] for q in questions[2:4]] and r["C3"]["termine"] and not r["C4"]["termine"]))
    third = FakeAgent(fake_result(7), fake_result(8))
    r = launch(third)
    checks.append(("reprise à C4 et C5 ; C6 attend l'agent unique",
                   third.questions == [q["question"] for q in questions[3:5]] and "C6" not in r))
    none = FakeAgent()
    launch(none, ["--rapport"])
    checks.append(("--rapport n'exécute rien", none.questions == []))
    report = ca.REPORT_FILE.read_text(encoding="utf-8")
    checks.append(("rapport : 5 questions comparées, totaux corrects",
                   "5 question(s) comparée(s) sur 6" in report and "| Single Agent | 5 | 5/5 | 20 |" in report
                   and "| Multi-agent | 5 |" in report))
    checks.append(("résultats de l'agent unique non modifiés", ca.base.RESULTS_FILE.read_bytes() == before))
    checks.append(("3 figures", len(list(ca.base.FIG_DIR.glob("archi_*.png"))) == 3))
    print()
    for label, ok in checks:
        print(f"  {'OK ' if ok else 'ÉCHEC'} {label}")
    success = all(ok for _, ok in checks)
    print(f"\nCOMPARE_ARCHI (hors ligne) : {'OK' if success else 'ÉCHEC'}")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
