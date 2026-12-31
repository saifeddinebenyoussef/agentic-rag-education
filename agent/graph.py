"""Graphe LangGraph de l'agent (architecture Single Agent).

    prepare → guard ──(refus : message fixe)──→ finalize
                ↓
              agent ⇄ tools
                ↓ (réponse proposée)
            reflection → agent (correction, 2 fois au plus)
                ↓ (validée, ou corrections épuisées)
            [web_check]   (agent supplémentaire, optionnel : réponse citant le web)
                ↓
            finalize

- guard      : garde-fous d'entrée (longueur, règles, injection, périmètre) ; en cas de refus,
               ni l'agent ni les outils ne sont appelés.
- agent      : gpt-oss-120b avec les 3 outils ; choisit, enchaîne et combine les recherches.
- tools      : exécute les appels d'outils (8 au plus par question), trace actions et observations.
- reflection : vérifie la réponse (verdict structuré sur 4 points) ; le point « identifiants
               valides » est contrôlé par le code, les trois autres par le LLM (température 0).
- web_check  : vérificateur web (agent/verifier.py), désactivé par défaut : lit les pages complètes
               des URL [W] citées et confirme ou corrige les affirmations correspondantes.
- finalize   : liste des sources produite par le code à partir des identifiants réellement
               cités, regroupée par type ; masquage des motifs de clé API ; mise à jour de la mémoire.

Mémoire : MemorySaver, une conversation par thread_id ; seuls les 6 derniers échanges
(questions + réponses finales + identifiants de sources) sont renvoyés au LLM.

Test : python -m tests.test_agent
"""

import re
import time
from datetime import date

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from agent.guardrails import Guard
from agent.llm import api_error_message, invoke_counted, make_chat
from agent.prompts import (CORRECTION_PROMPT, LIMIT_NOTE, REFLECTION_SYSTEM_PROMPT,
                           REFLECTION_USER_PROMPT, build_agent_prompt)
from agent.state import AgentState
from agent.tools import ALL_SOURCES, SourceRegistry, WebCache, build_tools
from agent.tools.sql_tool import format_table
from agent.tracing import UsageTracker
from agent.verifier import WebVerifier, summary_line
from src.generator import is_insufficient

MAX_TOOL_CALLS = 8
MAX_CORRECTIONS = 2
RECURSION_LIMIT = 30          # pire cas théorique : 25 étapes (marge de 5)
MEMORY_EXCHANGES = 6
AGENT_TEMPERATURE = 0.2       # comme le RAG classique (config.LLM_TEMPERATURE)
REFLECTION_TEMPERATURE = 0.0

CITATION = re.compile(r"\[\s*([DSW]\d+(?:\s*[,;]\s*[DSW]?\d+)*)\s*\]")
NATIVE_CITATION = re.compile(r"【\s*([DSW]\d+)[^】]*】")
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
          "octobre", "novembre", "décembre"]


class Verdict(BaseModel):
    """Verdict de la réflexion (les identifiants sont vérifiés par le code)."""
    citations_ok: bool = Field(description="Chaque affirmation factuelle est suivie d'un identifiant de source.")
    fidelite_ok: bool = Field(description="Tout est soutenu par les sources citées, sans ajout extérieur.")
    complete_ok: bool = Field(description="Toutes les parties de la question sont traitées ou l'absence est signalée.")
    problemes: list[str] = Field(default_factory=list, description="Problèmes précis, vide si tout est correct.")


SPACED_CITATION = re.compile(r"\[\s*([DSW]\d+)\s*\]")


def normalize_citations(text: str) -> str:
    """【D1†…】 -> [D1] et [ D1 ] -> [D1] (forme seulement, avant la réflexion)."""
    return SPACED_CITATION.sub(r"[\1]", NATIVE_CITATION.sub(r"[\1]", text))


def extract_ids(text: str) -> list[str]:
    """Identifiants cités dans l'ordre d'apparition : [D1], [D1, D3], [S1][W2]…"""
    ids = []
    for group in CITATION.findall(text):
        prefix = None
        for token in re.split(r"\s*[,;]\s*", group):
            if token[0] in "DSW":
                prefix = token[0]
            else:
                token = f"{prefix}{token}"
            if token not in ids:
                ids.append(token)
    return ids


def source_content(src) -> str:
    """Contenu exact d'une source, pour la réflexion."""
    d = src.detail
    if src.kind == "doc":
        return f"[{src.id}] {src.label} — section : {d.get('section') or '—'}\n{d['text']}"
    if src.kind == "sql":
        return (f"[{src.id}] Base SQL (données fictives) — requête : {d['query']}\n"
                f"{format_table(d['columns'], d['rows']) if d['rows'] else '(0 ligne)'}")
    return f"[{src.id}] {src.label} — {src.url}\n{d.get('snippet', '')}"


def grouped_sources(cited: list[str], registry: SourceRegistry) -> dict[str, list[dict]]:
    """Sources réellement citées, regroupées par type, dans l'ordre de première citation."""
    groups = {"doc": [], "sql": [], "web": []}
    for sid in cited:
        src = registry.get(sid)
        if src is None:
            continue
        item = {"id": src.id, "label": src.label, "url": src.url}
        if src.kind == "doc":
            item |= {"page": src.detail["page"], "section": src.detail.get("section")}
        elif src.kind == "sql":
            item |= {"query": src.detail["query"], "columns": src.detail["columns"], "rows": src.detail["rows"]}
        else:
            item |= {"moteur": src.detail.get("moteur")}
        groups[src.kind].append(item)
    return groups


def memory_note(groups: dict) -> str:
    """Identifiants de sources conservés en mémoire avec la réponse (sans le contenu brut)."""
    parts = [f"{s['id']} = {s['label']}" for s in groups["doc"]]
    parts += [f"{s['id']} = requête SQL « {s['query']} »" for s in groups["sql"]]
    parts += [f"{s['id']} = {s['url']}" for s in groups["web"]]
    return f"\n\n(Sources de cette réponse, identifiants non réutilisables : {' ; '.join(parts)})" if parts else ""


class Agent:
    """Agent RAG multi-sources. Une instance par session (registre et compteurs propres)."""

    recursion_limit = RECURSION_LIMIT
    correction_prompt = CORRECTION_PROMPT

    def __init__(self, cfg, base_retriever, checkpointer=None, bilingual: bool = True, tools: list | None = None,
                 guard: Guard | None = None, enabled=ALL_SOURCES, web_cache: WebCache | None = None,
                 web_check: bool = False, web_fetch=None):
        self.cfg = cfg
        self.registry = SourceRegistry()
        self.tracker = UsageTracker()
        self.guard = guard or Guard(cfg, self.tracker)
        self.enabled = set(enabled)
        self.tools = tools or build_tools(cfg, base_retriever, self.registry, self.tracker, bilingual,
                                          injection_filter=self.guard.filter_snippets, enabled=self.enabled,
                                          web_cache=web_cache)
        if not self.tools:
            raise ValueError("Aucune source activée : activez au moins Documents, SQL ou Web.")
        self.chat = make_chat(cfg, AGENT_TEMPERATURE)
        self._bind_tools()
        self.judge = make_chat(cfg, REFLECTION_TEMPERATURE).with_structured_output(
            Verdict, method="json_schema", include_raw=True)
        # agent supplémentaire (optionnel) : vérification des pages web citées
        self.web_verifier = WebVerifier(cfg, self.tracker, fetch=web_fetch) if web_check else None
        self.graph = self._build(checkpointer or MemorySaver())

    def _bind_tools(self) -> None:
        self.tools_by_name = {t.name: t for t in self.tools}
        self.llm = self.chat.bind_tools(self.tools)
        self.llm_no_tools = self.chat.bind_tools(self.tools, tool_choice="none")

    def replace_tool(self, tool) -> None:
        """Remplace un outil du même nom (tests : panne web simulée, erreur SQL simulée)."""
        self.tools = [tool if t.name == tool.name else t for t in self.tools]
        self._bind_tools()

    # ------------------------------------------------------------------ graphe

    def _build(self, checkpointer):
        g = StateGraph(AgentState)
        g.add_node("prepare", self._prepare)
        g.add_node("guard", self._guard)
        g.add_node("agent", self._agent)
        g.add_node("tools", self._tools)
        g.add_node("reflection", self._reflection)
        g.add_node("web_check", self._web_check)
        g.add_node("finalize", self._finalize)
        g.add_edge(START, "prepare")
        g.add_edge("prepare", "guard")
        g.add_conditional_edges("guard", lambda s: "finalize" if s.get("blocked") else "agent", ["agent", "finalize"])
        g.add_conditional_edges("agent", self._after_agent, ["tools", "reflection", "finalize"])
        g.add_edge("tools", "agent")
        g.add_conditional_edges("reflection", self._after_reflection, ["agent", "web_check", "finalize"])
        g.add_edge("web_check", "finalize")
        g.add_edge("finalize", END)
        return g.compile(checkpointer=checkpointer)

    def _prepare(self, state: AgentState) -> dict:
        question = state["question"]
        return {"messages": [HumanMessage(question)], "work": [], "tool_calls": 0, "corrections": 0,
                "draft": "", "verdicts": [], "limits": [], "truncated": False, "error": None, "blocked": None,
                "trace": [{"type": "question", "texte": question}], "answer": {}, "web_check": None}

    def _guard(self, state: AgentState) -> dict:
        """Contrôle d'entrée : le dernier échange est fourni pour juger les relances."""
        previous = state["messages"][:-1]
        history = [(previous[i].content, previous[i + 1].content) for i in range(len(previous) - 1)
                   if isinstance(previous[i], HumanMessage) and isinstance(previous[i + 1], AIMessage)]
        decision = self.guard.check_question(state["question"], history[-1:])
        event = {"type": "garde-fou", **decision.to_dict()}
        return {"blocked": None if decision.allowed else decision.to_dict(), "trace": [*state["trace"], event]}

    def _history(self, state: AgentState) -> list:
        """6 derniers échanges (avant la question en cours) : questions + réponses finales."""
        previous = state["messages"][:-1]
        return previous[-2 * MEMORY_EXCHANGES:]

    def _agent(self, state: AgentState) -> dict:
        today = date.today()
        system = SystemMessage(build_agent_prompt(
            self.enabled, f"{today.day} {MONTHS[today.month - 1]} {today.year}"))
        work, limits, trace = list(state["work"]), list(state["limits"]), list(state["trace"])
        budget_left = MAX_TOOL_CALLS - state["tool_calls"]
        llm = self.llm
        if budget_left <= 0:
            llm = self.llm_no_tools
            reason = f"{MAX_TOOL_CALLS} appels d'outils pour cette question"
            if reason not in limits:
                limits.append(reason)
                trace.append({"type": "limite", "texte": reason})
            work.append(HumanMessage(LIMIT_NOTE.format(reason=reason)))
        messages = [system, *self._history(state), state["messages"][-1], *work]

        try:
            response, info = invoke_counted(llm, messages, self.tracker, "agent", self.cfg.GROQ_MODEL)
        except Exception as e:
            trace.append({"type": "erreur", "texte": api_error_message(e)})
            return {"error": api_error_message(e), "trace": trace, "work": work, "limits": limits}
        for r in info.retries:
            trace.append({"type": "reprise", "appel": "agent", "texte": r})
        truncated = state["truncated"] or info.truncated
        if info.truncated:
            trace.append({"type": "alerte", "texte": f"réponse de l'agent coupée (max_tokens = {self.cfg.LLM_MAX_TOKENS})"})

        update = {"work": [*work, response], "limits": limits, "truncated": truncated}
        if response.tool_calls:
            trace.append({"type": "decision", "texte": "appel d'outils",
                          "outils": [f"{c['name']}({c['args'].get('requete', c['args'])!s})" for c in response.tool_calls]})
        else:
            draft = normalize_citations(response.content or "").strip()
            trace.append({"type": "reponse_proposee", "texte": draft, "correction": state["corrections"]})
            update["draft"] = draft
        update["trace"] = trace
        return update

    def _after_agent(self, state: AgentState) -> str:
        if state.get("error"):
            return "finalize"
        last = state["work"][-1]
        return "tools" if getattr(last, "tool_calls", None) else "reflection"

    def _tools(self, state: AgentState) -> dict:
        return self._execute_calls(state, self.tools_by_name)

    def _execute_calls(self, state: AgentState, allowed: dict, ceiling: int = MAX_TOOL_CALLS,
                       reason: str = f"{MAX_TOOL_CALLS} appels d'outils pour cette question") -> dict:
        """Exécute les appels d'outils du dernier message, parmi les outils `allowed`, tant que le
        nombre total d'appels de la question reste sous `ceiling`."""
        calls = state["work"][-1].tool_calls
        done, results = state["tool_calls"], []
        trace, limits = list(state["trace"]), list(state["limits"])
        for call in calls:
            trace.append({"type": "action", "outil": call["name"], "arguments": call["args"]})
            if done >= ceiling:
                text = f"NON EXÉCUTÉ : limite atteinte ({reason})."
                msg = ToolMessage(text, tool_call_id=call["id"], name=call["name"])
                if reason not in limits:
                    limits.append(reason)
                    trace.append({"type": "limite", "texte": reason})
            elif call["name"] not in allowed:
                msg = ToolMessage(f"ERREUR : outil inconnu « {call['name']} ».", tool_call_id=call["id"],
                                  name=call["name"])
            else:
                done += 1
                t0 = time.perf_counter()
                try:
                    msg = allowed[call["name"]].invoke({**call, "type": "tool_call"})
                except Exception as e:  # argument invalide, panne imprévue : l'agent est prévenu et continue
                    msg = ToolMessage(f"ERREUR OUTIL {call['name']} ({type(e).__name__}) : {e}. "
                                      "Corrige l'appel ou utilise une autre source.",
                                      tool_call_id=call["id"], name=call["name"])
                artifact = getattr(msg, "artifact", None) or {}
                for dropped in artifact.get("ecartes", []):
                    trace.append({"type": "garde-fou", "texte": f"extrait web écarté (suspicion d'injection) : "
                                  f"{dropped['url']} — détecteur {dropped['detecteur']}, score Prompt Guard "
                                  f"{dropped['score_prompt_guard']}"})
                trace.append({"type": "observation", "outil": call["name"],
                              "resume": str(msg.content).splitlines()[0][:300],
                              "sources": artifact.get("sources", []), "duree": round(time.perf_counter() - t0, 2),
                              "details": {k: v for k, v in artifact.items() if k not in ("sources", "tool")}})
            results.append(msg)
        return {"work": [*state["work"], *results], "tool_calls": done, "trace": trace, "limits": limits}

    def _reflection(self, state: AgentState) -> dict:
        draft, trace = state["draft"], list(state["trace"])
        cited = extract_ids(draft)
        valid = {s.id for s in self.registry.all()}
        invalid = [i for i in cited if i not in valid]
        verdict = {"identifiants_ok": not invalid, "citations_ok": True, "fidelite_ok": True,
                   "complete_ok": True, "problemes": [], "llm": False}
        if invalid:
            verdict["problemes"].append(f"identifiants de sources inexistants : {', '.join(invalid)}")

        if not draft:
            verdict |= {"citations_ok": False, "problemes": ["la réponse est vide"]}
        elif is_insufficient(draft) and not cited:
            # « information insuffisante » : rien à vérifier par le LLM ; mais conclure sans avoir
            # consulté aucune source n'est pas acceptable (constaté au test F09)
            if state["tool_calls"] == 0:
                verdict |= {"complete_ok": False, "problemes": [
                    "tu conclus à l'absence d'information sans avoir consulté aucune source : interroge d'abord "
                    "la ou les sources adaptées, puis réponds d'après leurs résultats"]}
        elif not cited:
            verdict |= {"citations_ok": False, "problemes": ["aucune affirmation n'est citée"]}
        elif invalid:
            # identifiants inexistants (ex. repris d'une réponse précédente) : correction demandée
            # directement, sans appel au LLM vérificateur
            verdict["problemes"].append("pour citer une information d'un échange précédent, refais la recherche "
                                        "correspondante dans cette question")
        else:
            sources = "\n\n".join(source_content(self.registry.get(i)) for i in cited if i in valid)
            prompt = [SystemMessage(REFLECTION_SYSTEM_PROMPT),
                      HumanMessage(REFLECTION_USER_PROMPT.format(question=state["question"], answer=draft,
                                                                 sources=sources or "(aucune source valide)"))]
            try:
                result, info = invoke_counted(self.judge, prompt, self.tracker, "reflexion", self.cfg.GROQ_MODEL,
                                              raw_of=lambda r: r["raw"])
                for r in info.retries:
                    trace.append({"type": "reprise", "appel": "reflexion", "texte": r})
                parsed: Verdict | None = result.get("parsed")
                if parsed is None:
                    raise ValueError(f"verdict illisible ({result.get('parsing_error')})")
                verdict |= {"citations_ok": parsed.citations_ok, "fidelite_ok": parsed.fidelite_ok,
                            "complete_ok": parsed.complete_ok, "llm": True}
                verdict["problemes"] += parsed.problemes if not all(
                    (parsed.citations_ok, parsed.fidelite_ok, parsed.complete_ok)) else []
            except Exception as e:  # la réflexion ne doit pas bloquer la réponse
                verdict["erreur"] = f"réflexion indisponible ({type(e).__name__})"
        verdict["valide"] = all(verdict[k] for k in ("identifiants_ok", "citations_ok", "fidelite_ok", "complete_ok"))

        trace.append({"type": "reflexion", **verdict})
        update = {"verdicts": [*state["verdicts"], verdict], "trace": trace}
        if not verdict["valide"] and state["corrections"] < MAX_CORRECTIONS:
            problems = "\n".join(f"- {p}" for p in verdict["problemes"]) or "- réponse non conforme"
            correction = HumanMessage(self.correction_prompt.format(
                problems=problems, valid_ids=", ".join(sorted(valid, key=lambda x: (x[0], int(x[1:])))) or "aucun"))
            update |= {"work": [*state["work"], correction], "corrections": state["corrections"] + 1}
        return update

    def _after_reflection(self, state: AgentState) -> str:
        # la réflexion a ajouté une demande de correction (HumanMessage) seulement s'il en restait
        if isinstance(state["work"][-1], HumanMessage):
            return "agent"
        return "web_check" if self.web_verifier and self._web_sources(state.get("draft", "")) else "finalize"

    def _web_sources(self, draft: str) -> list:
        return [self.registry.get(i) for i in extract_ids(draft) if i.startswith("W") and self.registry.get(i)]

    def _web_check(self, state: AgentState) -> dict:
        """Agent supplémentaire : vérifie les affirmations web sur les pages complètes."""
        trace = list(state["trace"])
        result = self.web_verifier.verify(state["question"], state["draft"], self._web_sources(state["draft"]))
        for r in result["reprises"]:
            trace.append({"type": "reprise", "appel": "verification_web", "texte": r})
        trace.append({"type": "verification_web", "texte": summary_line(result),
                      "pages": result["pages"], "affirmations": result["affirmations"]})
        update = {"web_check": result, "trace": trace}
        if result["corrigee"]:
            update["draft"] = normalize_citations(result["texte_corrige"])
            result["texte_original"] = state["draft"]
        return update

    def _finalize(self, state: AgentState) -> dict:
        blocked = state.get("blocked")
        if blocked:
            answer = {"texte": blocked["message"], "sources": {"doc": [], "sql": [], "web": []}, "cites": [],
                      "insuffisant": False, "refus": blocked["categorie"], "garde_fou": blocked,
                      "verification": None, "corrections": 0, "appels_outils": 0, "limites": [], "coupee": False,
                      "erreur": None, "masquages": 0}
            trace = [*state["trace"], {"type": "reponse_finale", "sources_citees": [], "refus": blocked["categorie"]}]
            return {"answer": answer, "trace": trace, "messages": [AIMessage(blocked["message"])]}
        if state.get("error") and not state.get("draft"):
            text, cited = state["error"], []
        else:
            text = state.get("draft") or "Le modèle n'a pas produit de réponse."
            insufficient = is_insufficient(text) and not extract_ids(text)
            cited = [] if insufficient else [i for i in extract_ids(text) if self.registry.get(i)]
        groups = grouped_sources(cited, self.registry)
        text, masked = self.guard.sanitize_output(text)
        verdicts = state.get("verdicts", [])
        answer = {
            "texte": text,
            "sources": groups,
            "cites": cited,
            "insuffisant": is_insufficient(text) and not cited,
            "verification": verdicts[-1] if verdicts else None,
            "corrections": state.get("corrections", 0),
            "appels_outils": state.get("tool_calls", 0),
            "limites": state.get("limits", []),
            "coupee": state.get("truncated", False),
            "erreur": state.get("error"),
            "refus": None,
            "masquages": masked,
            "verification_web": state.get("web_check"),
        }
        trace = list(state.get("trace", []))
        if masked:
            trace.append({"type": "garde-fou", "texte": f"{masked} motif(s) de clé API masqué(s) dans la réponse"})
        trace.append({"type": "reponse_finale", "sources_citees": cited})
        return {"answer": answer, "trace": trace, "messages": [AIMessage(text + memory_note(groups))]}

    # ------------------------------------------------------------------ utilisation

    def ask_stream(self, question: str, thread_id: str = "default"):
        """Générateur : produit chaque nouvelle étape de la trace dès qu'elle apparaît
        ({"event": …}), puis le résultat final ({"result": …})."""
        self.registry.reset()
        self.tracker.reset()
        config = {"configurable": {"thread_id": thread_id}, "recursion_limit": self.recursion_limit}
        t0, seen = time.perf_counter(), 0
        try:
            for update in self.graph.stream({"question": question.strip()}, config, stream_mode="updates"):
                for node_update in update.values():
                    trace = (node_update or {}).get("trace")
                    if trace:
                        for event in trace[seen:]:
                            yield {"event": event}
                        seen = len(trace)
            state = self.graph.get_state(config).values
        except GraphRecursionError:
            # limite d'itérations : on répond avec ce qui a été obtenu, en le signalant
            partial = dict(self.graph.get_state(config).values)
            partial["limits"] = [*partial.get("limits", []), f"limite d'itérations LangGraph ({self.recursion_limit})"]
            partial["trace"] = [*partial.get("trace", []), {"type": "limite", "texte": partial["limits"][-1]}]
            update = self._finalize(partial)
            self.graph.update_state(config, update, as_node="finalize")
            state = {**partial, **update}
            for event in state["trace"][seen:]:
                yield {"event": event}
        duration = time.perf_counter() - t0
        wait = self.tracker.wait_total()
        yield {"result": {**state["answer"], "trace": state["trace"], "usage": self.tracker.summary(),
                          "duree": round(duration, 2), "attente": wait, "calcul": round(duration - wait, 2),
                          "attentes": list(self.tracker.waits)}}

    def ask(self, question: str, thread_id: str = "default") -> dict:
        """Pose une question ; renvoie la réponse, la trace, le comptage des appels et les temps
        (durée totale, temps d'attente des reprises, temps de calcul = différence)."""
        for item in self.ask_stream(question, thread_id):
            if "result" in item:
                return item["result"]
        raise RuntimeError("le graphe n'a pas produit de résultat")


def build_agent(cfg, base_retriever=None, checkpointer=None, bilingual: bool = True, enabled=ALL_SOURCES,
                web_cache: bool = False, web_check: bool = False) -> Agent:
    """`web_cache=True` : résultats web mis en cache (cfg.WEB_CACHE_PATH), pour une évaluation reproductible."""
    if base_retriever is None:
        from src.retriever import build_retriever
        base_retriever = build_retriever(cfg)
    cache = WebCache(cfg.WEB_CACHE_PATH) if web_cache else None
    return Agent(cfg, base_retriever, checkpointer, bilingual, enabled=enabled, web_cache=cache,
                 web_check=web_check)
