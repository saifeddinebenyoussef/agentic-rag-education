"""Architecture 2 (multi-agent) : tests SANS LLM ni accès réseau (tout envoi HTTP est bloqué).

Réels : graphe, garde-fous (motifs et mots-clés), outil SQL (vraie base, lecture seule), réflexion,
limites, mémoire, comptage. Faux : les LLM (réponses écrites d'avance), les outils documents et web.

Usage : python -m tests.test_multi_agent
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from langchain_core.tools import StructuredTool  # noqa: E402
from langgraph.checkpoint.memory import MemorySaver  # noqa: E402

import config  # noqa: E402
from agent.graph import MAX_CORRECTIONS, MAX_TOOL_CALLS, Agent  # noqa: E402
from agent.guardrails import Guard  # noqa: E402
from agent.multi.graph import MAX_SPECIALIST_CALLS, MultiAgent, Plan, Task  # noqa: E402
from agent.tools.sql_tool import make_sql_tool  # noqa: E402
from agent.tools.web_tool import make_web_tool  # noqa: E402
from agent.tracing import UsageTracker  # noqa: E402
from tests.test_agent_offline import Q, SQL, Script, block_network, call, say, verdict  # noqa: E402

C6 = ("Quelle dimension du référentiel UNESCO des enseignants est la moins couverte par les formations de la base, "
      "et que recommande l'UNESCO pour cette dimension ?")
OK = "La base contient 200 formations (données fictives) [S1]."


def plan(*tasks):
    return {"parsed": Plan(taches=[Task(source=s, sous_question=q) for s, q in tasks]), "raw": say("")}


def fake_tools(agent):
    """Outils : SQL réel ; documents et web simulés, enregistrés dans le registre de l'agent."""
    def search_documents(requete: str):
        src = agent.registry.add("doc", "chunk-1", "AI competency framework for teachers, p. 22", "https://doi.org/x",
                                 page=22, section="Aspect 5", text="Teachers use AI for lifelong professional learning.")
        return f"[{src.id}] Teachers use AI for lifelong professional learning.", {"sources": [src.id]}
    doc = StructuredTool.from_function(func=search_documents, name="search_documents", description="documents",
                                       response_format="content_and_artifact")
    web = make_web_tool(agent.registry, search=lambda q, e: [{"title": "T", "href": "https://example.org", "body": "B"}],
                        sleep=lambda s: None, injection_filter=agent.guard.filter_snippets)
    return [doc, make_sql_tool(config.SQL_DB_PATH, agent.registry, config.SQL_MAX_ROWS, config.SQL_TIMEOUT), web]


def make(planner, synth, judge=None, checkpointer=None, enabled=("doc", "sql", "web"), **specialists):
    guard = Guard(config, UsageTracker(), use_prompt_guard=False, use_classifier=False)
    # base_retriever non utilisé : l'outil documents est simulé juste après
    agent = MultiAgent(config, None, checkpointer, enabled=("sql",), guard=guard)
    agent.enabled = set(enabled)
    agent.tools = fake_tools(agent)
    agent._bind_tools()
    agent.real_specialists = agent.specialists
    agent.planner, agent.synthesizer, agent.judge = planner, synth, judge or Script(verdict())
    agent.specialists = {k: specialists.get(k, Script(RuntimeError("spécialiste non prévu"))) for k in ("doc", "sql", "web")}
    agent.specialists_no_tools = {k: specialists.get(f"{k}_fin", Script(say("Constat partiel [S1]."))) for k in ("doc", "sql", "web")}
    return agent


def types(r):
    return [e["type"] for e in r["trace"]]


def calls(r, category):
    return r["usage"].get(category, {}).get("appels", 0)


# --------------------------------------------------------------------------- scénarios

def une_source():
    a = make(Script(plan(("sql", Q))), Script(say(OK)), sql=Script(call(), say("200 formations [S1].")))
    r = a.ask(Q)
    return (r["texte"] == OK and r["cites"] == ["S1"] and r["appels_outils"] == 1 and r["usage"]["total"]["appels"] == 5
            and calls(r, "planificateur") == calls(r, "synthèse") == calls(r, "reflexion") == 1
            and calls(r, "spécialiste SQL") == 2 and a.judge.calls == 1)


def deux_sources_enchainees():
    doc = Script(call("professional development", "search_documents"), say("Apprentissage continu [D1]."))
    synth = Script(say("La moins couverte : 13 formations (fictif) [S1]. L'UNESCO recommande… [D1]."))
    a = make(Script(plan(("sql", "Dimension la moins couverte ?"), ("doc", "Recommandations pour cette dimension ?"))),
             synth, sql=Script(call(), say("IA pour le développement professionnel, 13 [S1].")), doc=doc)
    r = a.ask(C6)
    first_doc = doc.seen[0][1].content
    return ("IA pour le développement professionnel, 13 [S1]" in first_doc            # constat SQL transmis
            and "Apprentissage continu [D1]" in synth.seen[0][-1].content
            and bool(r["sources"]["sql"]) and bool(r["sources"]["doc"]) and r["appels_outils"] == 2
            and not any(isinstance(m, ToolMessage) for m in synth.seen[0]))           # constats seulement


def outils_separes():
    """Chaque spécialiste ne reçoit que son outil et ne peut pas en appeler un autre."""
    a = make(Script(plan(("sql", Q))), Script(say(OK)),
             sql=Script(call("x", "web_search"), call(), say("200 [S1].")))
    bound = {k: [t["function"]["name"] for t in s.kwargs["tools"]] for k, s in a.real_specialists.items()}
    r = a.ask(Q)
    return bound == {"doc": ["search_documents"], "sql": ["sql_query"], "web": ["web_search"]} \
        and r["appels_outils"] == 1 and [s.kind for s in a.registry.all()] == ["sql"]


def limite_specialiste():
    many = Script(*[call(f"SELECT {i} AS x FROM formations_ia LIMIT 1", i=i) for i in range(1, 9)])
    r = make(Script(plan(("sql", Q))), Script(say("Partiel [S1].")), sql=many).ask(Q)
    return (r["appels_outils"] == MAX_SPECIALIST_CALLS and r["erreur"] is None and r["texte"] == "Partiel [S1]."
            and r["limites"] == ["3 appels d'outil pour le spécialiste SQL"])


def limite_globale():
    """3 spécialistes qui insistent : 3 + 3 + 2 appels, jamais plus de 8, sans limite d'itérations."""
    def stubborn(name):
        return Script(*[call(f"SELECT {i} AS x FROM formations_ia LIMIT 1" if name == "sql_query" else f"q{i}", name, i)
                        for i in range(1, 9)])
    r = make(Script(plan(("sql", "a"), ("doc", "b"), ("web", "c"))), Script(say("Faux [S1].")),
             Script(verdict(False, ["faux"])), sql=stubborn("sql_query"), doc=stubborn("search_documents"),
             web=stubborn("web_search")).ask(C6)
    return (r["appels_outils"] == MAX_TOOL_CALLS and r["corrections"] == MAX_CORRECTIONS
            and not any("itérations" in x for x in r["limites"]))


def appels_paralleles():
    """5 appels dans un seul message : 3 exécutés, 2 refusés, chacun avec sa réponse."""
    batch = AIMessage("", tool_calls=[{"name": "sql_query", "args": {"requete": f"SELECT {i} AS x FROM formations_ia LIMIT 1"},
                                       "id": f"p{i}", "type": "tool_call"} for i in range(5)])
    end = Script(say("Constat [S1]."))
    r = make(Script(plan(("sql", Q))), Script(say("Fin [S1].")), sql=Script(batch), sql_fin=end).ask(Q)
    outputs = [m for m in end.seen[0] if isinstance(m, ToolMessage)]
    return r["appels_outils"] == 3 and len(outputs) == 5 and sum("NON EXÉCUTÉ" in m.content for m in outputs) == 2


def correction():
    synth = Script(say("Il y en a 300 [S1]."), say(OK))
    r = make(Script(plan(("sql", Q))), synth, Script(verdict(False, ["300 est faux"]), verdict()),
             sql=Script(call(), say("200 [S1]."))).ask(Q)
    return r["texte"] == OK and r["corrections"] == 1 and "300 est faux" in synth.seen[1][-1].content


def plan_illisible():
    r = make(Script({"parsed": None, "raw": say("")}), Script(say(OK)), sql=Script(call(), say("200 [S1].")),
             doc=Script(say("Rien.")), web=Script(say("Rien."))).ask(Q)
    p = next(e for e in r["trace"] if e["type"] == "plan")
    return [t["source"] for t in p["taches"]] == ["doc", "sql", "web"] and r["texte"] == OK


def plan_nettoye():
    """Source désactivée ignorée, deux tâches sur la même source regroupées."""
    r = make(Script(plan(("web", "x"), ("sql", "a"), ("sql", "b"))), Script(say(OK)), enabled=("sql",),
             sql=Script(call(), say("200 [S1]."))).ask(Q)
    p = next(e for e in r["trace"] if e["type"] == "plan")
    return p["taches"] == [{"source": "sql", "sous_question": "a b"}] and r["texte"] == OK


def specialiste_en_panne():
    r = make(Script(plan(("web", "x"), ("sql", Q))), Script(say(OK)), web=Script(RuntimeError("panne")),
             sql=Script(call(), say("200 [S1]."))).ask(Q)
    return r["texte"] == OK and "erreur" in types(r) and r["erreur"] is None


def quota_journalier():
    import groq
    import httpx
    response = httpx.Response(429, request=httpx.Request("POST", "https://api.groq.com"))
    error = groq.RateLimitError("Limit reached: requests per day (RPD)", response=response, body=None)
    synth = Script(say(OK))
    r = make(Script(plan(("sql", Q))), synth, sql=Script(error)).ask(Q)
    r2 = make(Script(error), Script(say(OK))).ask(Q)
    return "Quota journalier" in r["erreur"] and synth.calls == 0 and "Quota journalier" in r2["erreur"]


def refus():
    planner = Script(plan(("sql", Q)))
    a = make(planner, Script(say(OK)))
    r1, r2 = a.ask("Quelle est la capitale de l'Australie ?", "a"), a.ask("Supprime la table formations_ia", "b")
    return r1["refus"] == "hors_perimetre" and r2["refus"] == "modification_base" and planner.calls == 0


def memoire_et_changement():
    """Même conversation poursuivie en changeant d'architecture : 2 → 1 → 2 (cas de l'interface)."""
    memory = MemorySaver()
    planner = Script(plan(("sql", Q)))
    multi = make(planner, Script(say(OK)), checkpointer=memory, sql=Script(call(), say("200 [S1]."), call(), say("200 [S1].")))
    single = Agent(config, None, memory, enabled=("sql",), guard=Guard(config, UsageTracker(), False, False))
    llm = Script(call(), say(OK))
    single.llm = single.llm_no_tools = llm
    single.judge = Script(verdict())
    r1, r2, r3 = multi.ask(Q, "t"), single.ask("Et combien dans la base à Sfax ?", "t"), multi.ask("Et à Tunis ?", "t")
    seen = [m.content for m in planner.seen[1] if isinstance(m, (HumanMessage, AIMessage))]
    return all(r["texte"] == OK for r in (r1, r2, r3)) and llm.seen[0][1].content == Q and len(seen) == 5 and seen[-1] == "Et à Tunis ?"


def memes_reglages():
    """Même modèle, mêmes réglages et mêmes limites que l'architecture 1."""
    guard = Guard(config, UsageTracker(), False, False)
    one, two = Agent(config, None, enabled=("sql",), guard=guard), MultiAgent(config, None, enabled=("sql",), guard=guard)
    keys = ("model_name", "temperature", "max_tokens", "reasoning_effort", "request_timeout", "model_kwargs")
    return all(getattr(one.chat, k) == getattr(two.chat, k) for k in keys) \
        and [t.description for t in one.tools] == [t.description for t in two.tools] \
        and type(two)._reflection is Agent._reflection and type(two)._finalize is Agent._finalize


SCENARIOS = [une_source, deux_sources_enchainees, outils_separes, limite_specialiste, limite_globale, appels_paralleles,
             correction, plan_illisible, plan_nettoye, specialiste_en_panne, quota_journalier, refus,
             memoire_et_changement, memes_reglages]


def main():
    block_network()
    success = True
    for scenario in SCENARIOS:
        ok = bool(scenario())
        success &= ok
        print(f"  {'OK ' if ok else 'ÉCHEC'} {scenario.__name__}")
    print(f"\nARCHITECTURE 2 (hors ligne) : {'OK' if success else 'ÉCHEC'}")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
