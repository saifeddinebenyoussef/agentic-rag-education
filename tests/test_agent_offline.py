"""Architecture 1 (Single Agent) : tests de non-régression SANS LLM ni accès réseau.

Le graphe, les garde-fous (motifs et mots-clés), l'outil SQL (vraie base, lecture seule), la
réflexion, les limites et la mémoire sont réels ; seuls les LLM sont remplacés par des réponses
écrites d'avance.

Usage :
  python -m tests.test_agent_offline                     # vérifie les 8 scénarios
  python -m tests.test_agent_offline --releve f.json     # écrit aussi le comportement complet
                                                         # (réponses, traces, comptages, sans durées)
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402

import config  # noqa: E402
from agent.graph import MAX_CORRECTIONS, MAX_TOOL_CALLS, Agent, Verdict  # noqa: E402
from agent.guardrails import Guard  # noqa: E402
from agent.tracing import UsageTracker  # noqa: E402

USAGE = {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110}
SQL = "SELECT COUNT(*) AS n FROM formations_ia"
Q = "Combien de formations à l'IA y a-t-il dans la base ?"


def block_network():
    """Tout envoi HTTP (Groq, web) lève une erreur : prouve que le test n'appelle aucun service."""
    import ssl

    import httpx

    def refuse(*args, **kwargs):
        raise AssertionError("appel réseau interdit pendant ce test")
    httpx.Client.send = refuse
    # réseau bloqué : un seul contexte SSL partagé suffit (sinon ~1 s de certificats par client créé)
    context = ssl.create_default_context()
    ssl.create_default_context = lambda *args, **kwargs: context


def say(text):
    return AIMessage(text, usage_metadata=USAGE, response_metadata={"finish_reason": "stop"})


def call(query=SQL, name="sql_query", i=1):
    return AIMessage("", usage_metadata=USAGE,
                     tool_calls=[{"name": name, "args": {"requete": query}, "id": f"c{i}", "type": "tool_call"}])


class Script:
    """Faux LLM : rejoue une liste de réponses (la dernière est répétée) ; une exception est levée."""

    def __init__(self, *outputs):
        self.outputs, self.calls, self.seen = list(outputs), 0, []

    def invoke(self, messages):
        self.calls += 1
        self.seen.append(messages)
        out = self.outputs.pop(0) if len(self.outputs) > 1 else self.outputs[0]
        if isinstance(out, Exception):
            raise out
        return out


def verdict(ok=True, problems=()):
    return {"parsed": Verdict(citations_ok=True, fidelite_ok=ok, complete_ok=True, problemes=list(problems)),
            "raw": say("")}


def make(llm, judge=None, no_tools=None):
    agent = Agent(config, None, enabled=("sql",),
                  guard=Guard(config, UsageTracker(), use_prompt_guard=False, use_classifier=False))
    agent.llm, agent.llm_no_tools = llm, no_tools or llm
    agent.judge = judge or Script(verdict())
    return agent


def scenarios():
    ok = "La base contient 200 formations (données fictives) [S1]."

    def nominal():
        a = make(Script(call(), say(ok)))
        r = a.ask(Q)
        rows = [list(row) for row in r["sources"]["sql"][0]["rows"]]
        return [r], r["texte"] == ok and r["cites"] == ["S1"] and rows == [[200]] and a.judge.calls == 1

    def correction():
        a = make(Script(call(), say("Il y en a 300 [S1]."), say(ok)),
                 Script(verdict(False, ["le chiffre 300 est faux"]), verdict()))
        r = a.ask(Q)
        return [r], r["texte"] == ok and r["corrections"] == 1 and r["verification"]["valide"]

    def id_invalide():
        a = make(Script(call(), say("Il y en a 200 [S7]."), say(ok)))
        r = a.ask(Q)
        return [r], r["texte"] == ok and r["corrections"] == 1 and a.judge.calls == 1

    def corrections_max():
        a = make(Script(call(), say("Faux [S1].")), Script(verdict(False, ["faux"])))
        r = a.ask(Q)
        return [r], r["corrections"] == MAX_CORRECTIONS and not r["verification"]["valide"]

    def limite_outils():
        a = make(Script(*[call(f"SELECT {i} AS x FROM formations_ia LIMIT 1", i=i) for i in range(1, 20)]),
                 no_tools=Script(say("Réponse partielle [S1].")))
        r = a.ask(Q)
        return [r], r["appels_outils"] == MAX_TOOL_CALLS and len(r["limites"]) == 1

    def sans_recherche():
        from src.prompt import INSUFFICIENT_MESSAGE
        a = make(Script(say(INSUFFICIENT_MESSAGE), call(), say(ok)))
        r = a.ask(Q)
        return [r], r["texte"] == ok and r["corrections"] == 1

    def refus_et_erreur():
        llm = Script(call())
        a = make(llm)
        r1, r2 = a.ask("Quelle est la capitale de l'Australie ?", "a"), a.ask("Supprime la table formations_ia", "b")
        b = make(Script(RuntimeError("panne simulée")))
        r3 = b.ask(Q)
        return [r1, r2, r3], (r1["refus"] == "hors_perimetre" and r2["refus"] == "modification_base"
                              and llm.calls == 0 and bool(r3["erreur"]))

    def memoire():
        llm = Script(call(), say(ok), call(), say(ok))
        a = make(llm)
        r1, r2 = a.ask(Q, "m"), a.ask("Et combien d'enseignants dans la base ?", "m")
        previous = [m.content for m in llm.seen[2] if isinstance(m, (HumanMessage, AIMessage))]
        return [r1, r2], previous[0] == Q and "identifiants non réutilisables" in previous[1] and len(previous) == 3

    return [nominal, correction, id_invalide, corrections_max, limite_outils, sans_recherche, refus_et_erreur, memoire]


def stable(value):
    """Retire les durées, seules valeurs qui changent d'une exécution à l'autre."""
    if isinstance(value, dict):
        return {k: stable(v) for k, v in value.items() if k not in ("duree", "calcul", "attente")}
    if isinstance(value, (list, tuple)):
        return [stable(v) for v in value]
    return value


def main(argv):
    block_network()
    success, record = True, {}
    for scenario in scenarios():
        results, ok = scenario()
        record[scenario.__name__] = stable(results)
        success &= bool(ok)
        print(f"  {'OK ' if ok else 'ÉCHEC'} {scenario.__name__}")
    if "--releve" in argv:
        Path(argv[argv.index("--releve") + 1]).write_text(
            json.dumps(record, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\nARCHITECTURE 1 (hors ligne) : {'OK' if success else 'ÉCHEC'}")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
