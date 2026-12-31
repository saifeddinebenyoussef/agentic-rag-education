"""Graphe LangGraph de l'architecture 2 (multi-agent).

    prepare → guard ──(refus)──────────────────────────────→ finalize
                ↓
             planner → specialist ⇄ specialist_tools      (un spécialiste après l'autre)
                           ↓ (toutes les tâches terminées)
                       synthesis → reflection → [web_check] → finalize
                           ↑___________|  (correction, 2 fois au plus)

- planner    : découpe la question en 1 à 3 tâches (source + sous-question), sortie structurée.
- specialist : Documents, SQL ou Web ; un seul outil, 3 appels au plus ; rend des constats cités,
               transmis aux spécialistes suivants puis à la synthèse.
- synthesis  : rédige la réponse à partir des constats, sans outil ; corrige si la réflexion le demande.

MultiAgent hérite de Agent (architecture 1) : garde-fous, outils, réflexion, vérificateur web,
finalisation, mémoire, comptage et limites globales (8 appels d'outils, 2 corrections) sont
exactement le même code, avec le même modèle et les mêmes températures.

Test (sans LLM) : python -m tests.test_multi_agent
"""

from datetime import date
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from agent.graph import (MAX_TOOL_CALLS, MONTHS, REFLECTION_TEMPERATURE, Agent, extract_ids,
                         normalize_citations)
from agent.llm import api_error_message, invoke_counted, is_daily_quota_error, make_chat
from agent.multi.prompts import (MULTI_CORRECTION_PROMPT, ROLES, SPECIALIST_TASK, SYNTHESIS_TASK,
                                 planner_prompt, specialist_prompt, synthesis_prompt)
from agent.prompts import LIMIT_NOTE
from agent.state import AgentState
from agent.tools import WebCache

MAX_TASKS = 3                  # une tâche par source au plus
MAX_SPECIALIST_CALLS = 3       # appels d'outil par spécialiste (la limite globale de 8 reste valable)
MULTI_RECURSION_LIMIT = 40     # pire cas théorique : 31 étapes (plus de nœuds que l'architecture 1)
TOOL_KINDS = {"search_documents": "doc", "sql_query": "sql", "web_search": "web"}
CATEGORIES = {"doc": "spécialiste documents", "sql": "spécialiste SQL", "web": "spécialiste web"}


class Task(BaseModel):
    source: Literal["doc", "sql", "web"] = Field(description="Source du spécialiste chargé de la tâche.")
    sous_question: str = Field(description="Sous-question autonome, en français.")


class Plan(BaseModel):
    taches: list[Task] = Field(description="1 à 3 tâches, dans l'ordre d'exécution, une par source au plus.")


class MultiState(AgentState, total=False):
    plan: list[dict]        # [{source, sous_question}]
    task_index: int         # tâche en cours
    spec_calls: int         # appels d'outil du spécialiste en cours
    notes: list[dict]       # constats rendus : {source, sous_question, constat}


class MultiAgent(Agent):
    """Même interface que Agent (ask, ask_stream, replace_tool…)."""

    recursion_limit = MULTI_RECURSION_LIMIT
    correction_prompt = MULTI_CORRECTION_PROMPT

    def __init__(self, cfg, *args, **kwargs):
        super().__init__(cfg, *args, **kwargs)
        self.planner = make_chat(cfg, REFLECTION_TEMPERATURE).with_structured_output(
            Plan, method="json_schema", include_raw=True)
        self.synthesizer = self.chat

    def _bind_tools(self) -> None:
        self.tools_by_name = {t.name: t for t in self.tools}
        by_kind = {TOOL_KINDS[t.name]: t for t in self.tools}
        self.specialists = {k: self.chat.bind_tools([t]) for k, t in by_kind.items()}
        self.specialists_no_tools = {k: self.chat.bind_tools([t], tool_choice="none") for k, t in by_kind.items()}

    # ------------------------------------------------------------------ graphe

    def _build(self, checkpointer):
        g = StateGraph(MultiState)
        g.add_node("prepare", self._prepare)
        g.add_node("guard", self._guard)
        g.add_node("planner", self._planner)
        g.add_node("specialist", self._specialist)
        g.add_node("specialist_tools", self._specialist_tools)
        g.add_node("synthesis", self._synthesis)
        g.add_node("reflection", self._reflection)
        g.add_node("web_check", self._web_check)
        g.add_node("finalize", self._finalize)
        g.add_edge(START, "prepare")
        g.add_edge("prepare", "guard")
        g.add_conditional_edges("guard", lambda s: "finalize" if s.get("blocked") else "planner",
                                ["planner", "finalize"])
        g.add_conditional_edges("planner", lambda s: "finalize" if s.get("error") else "specialist",
                                ["specialist", "finalize"])
        g.add_conditional_edges("specialist", self._after_specialist,
                                ["specialist_tools", "specialist", "synthesis", "finalize"])
        g.add_edge("specialist_tools", "specialist")
        g.add_conditional_edges("synthesis", lambda s: "finalize" if s.get("error") else "reflection",
                                ["reflection", "finalize"])
        g.add_conditional_edges("reflection", self._after_reflection,
                                {"agent": "synthesis", "web_check": "web_check", "finalize": "finalize"})
        g.add_edge("web_check", "finalize")
        g.add_edge("finalize", END)
        return g.compile(checkpointer=checkpointer)

    def _prepare(self, state: MultiState) -> dict:
        return {**super()._prepare(state), "plan": [], "task_index": 0, "spec_calls": 0, "notes": []}

    @staticmethod
    def _today() -> str:
        today = date.today()
        return f"{today.day} {MONTHS[today.month - 1]} {today.year}"

    def _call(self, llm, messages: list, category: str, trace: list, raw_of=lambda r: r):
        """Appel LLM compté ; les reprises et une éventuelle coupure sont ajoutées à la trace."""
        result, info = invoke_counted(llm, messages, self.tracker, category, self.cfg.GROQ_MODEL, raw_of=raw_of)
        trace += [{"type": "reprise", "appel": category, "texte": r} for r in info.retries]
        if info.truncated:
            trace.append({"type": "alerte", "texte": f"réponse coupée : {category} (max_tokens = {self.cfg.LLM_MAX_TOKENS})"})
        return result, info.truncated

    # ------------------------------------------------------------------ planificateur

    def _planner(self, state: MultiState) -> dict:
        trace, order, problem = list(state["trace"]), [k for k in ("doc", "sql", "web") if k in self.enabled], None
        messages = [SystemMessage(planner_prompt(self.enabled, self._today(), MAX_TASKS)),
                    *self._history(state), state["messages"][-1]]
        tasks: list[dict] = []
        try:
            result, _ = self._call(self.planner, messages, "planificateur", trace, raw_of=lambda r: r["raw"])
            plan = result.get("parsed")
            if plan is None:
                problem = "plan illisible"
            else:
                for t in plan.taches:
                    known = next((x for x in tasks if x["source"] == t.source), None)
                    if t.source not in self.enabled or not t.sous_question.strip():
                        trace.append({"type": "alerte", "texte": f"tâche ignorée (source {t.source} désactivée ou vide)"})
                    elif known:      # deux tâches pour la même source : regroupées, rien n'est perdu
                        known["sous_question"] += " " + t.sous_question.strip()
                    else:
                        tasks.append({"source": t.source, "sous_question": t.sous_question.strip()})
                problem = None if tasks else "plan sans tâche utilisable"
        except Exception as e:
            if is_daily_quota_error(e):
                trace.append({"type": "erreur", "texte": api_error_message(e)})
                return {"error": api_error_message(e), "trace": trace}
            problem = f"planificateur indisponible ({type(e).__name__})"
        if problem:      # repli : toutes les sources actives, avec la question entière
            tasks = [{"source": k, "sous_question": state["question"]} for k in order]
            trace.append({"type": "alerte", "texte": f"{problem} : toutes les sources actives sont consultées"})
        trace.append({"type": "plan", "taches": tasks, "texte": " | ".join(
            f"{i}. {ROLES[t['source']]} : {t['sous_question']}" for i, t in enumerate(tasks, start=1))})
        return {"plan": tasks, "trace": trace}

    # ------------------------------------------------------------------ spécialistes

    @staticmethod
    def _notes_text(notes: list[dict]) -> str:
        return "\n\n".join(f"### {ROLES[n['source']]} — {n['sous_question']}\n{n['constat']}" for n in notes)

    def _specialist(self, state: MultiState) -> dict:
        task, trace, limits = state["plan"][state["task_index"]], list(state["trace"]), list(state["limits"])
        kind, work, notes = task["source"], list(state["work"]), state["notes"]
        budget = min(MAX_SPECIALIST_CALLS - state["spec_calls"], MAX_TOOL_CALLS - state["tool_calls"])
        truncated = state["truncated"]

        def done(finding: str) -> dict:
            trace.append({"type": "constat", "source": kind, "texte": f"{ROLES[kind]} : {len(finding)} caractères, "
                          f"sources {', '.join(extract_ids(finding)) or 'aucune'}"})
            return {"notes": [*notes, {**task, "constat": finding}], "task_index": state["task_index"] + 1,
                    "work": [], "spec_calls": 0, "trace": trace, "limits": limits, "truncated": truncated}

        if not work and budget <= 0:
            reason = f"{MAX_TOOL_CALLS} appels d'outils pour cette question"
            if reason not in limits:
                limits.append(reason)
                trace.append({"type": "limite", "texte": reason})
            return done("Source non consultée : limite d'appels d'outils atteinte.")

        llm = self.specialists[kind]
        if budget <= 0:
            llm, reason = self.specialists_no_tools[kind], self._limit_reason(state, kind)
            if reason not in limits:
                limits.append(reason)
                trace.append({"type": "limite", "texte": reason})
            work.append(HumanMessage(LIMIT_NOTE.format(reason=reason)))
        previous = f"\nConstats déjà obtenus par les autres spécialistes :\n{self._notes_text(notes)}\n" if notes else ""
        messages = [SystemMessage(specialist_prompt(kind, self._today())),
                    HumanMessage(SPECIALIST_TASK.format(question=state["question"], previous=previous,
                                                        task=task["sous_question"])), *work]
        try:
            response, cut = self._call(llm, messages, CATEGORIES[kind], trace)
        except Exception as e:
            trace.append({"type": "erreur", "texte": f"{CATEGORIES[kind]} : {api_error_message(e)}"})
            if is_daily_quota_error(e):
                return {"error": api_error_message(e), "trace": trace}
            return done("Source non consultée : spécialiste indisponible (erreur technique).")
        truncated = truncated or cut
        if response.tool_calls and budget > 0:
            trace.append({"type": "decision", "texte": "appel d'outils",
                          "outils": [f"{c['name']}({c['args'].get('requete', c['args'])!s})" for c in response.tool_calls]})
            return {"work": [*work, response], "trace": trace, "limits": limits, "truncated": truncated}
        return done(normalize_citations(response.content or "").strip() or "Aucun constat rendu.")

    @staticmethod
    def _limit_reason(state: MultiState, kind: str) -> str:
        if state["tool_calls"] >= MAX_TOOL_CALLS:
            return f"{MAX_TOOL_CALLS} appels d'outils pour cette question"
        return f"{MAX_SPECIALIST_CALLS} appels d'outil pour le {CATEGORIES[kind]}"

    def _specialist_tools(self, state: MultiState) -> dict:
        kind = state["plan"][state["task_index"]]["source"]
        allowed = {name: t for name, t in self.tools_by_name.items() if TOOL_KINDS[name] == kind}
        remaining = MAX_SPECIALIST_CALLS - state["spec_calls"]
        ceiling = min(MAX_TOOL_CALLS, state["tool_calls"] + remaining)
        reason = self._limit_reason({**state, "tool_calls": ceiling}, kind)
        update = self._execute_calls(state, allowed, ceiling, reason)
        # un tour compte au moins pour 1, même si l'outil demandé n'existe pas (pas de boucle sans fin)
        update["spec_calls"] = state["spec_calls"] + max(1, update["tool_calls"] - state["tool_calls"])
        return update

    def _after_specialist(self, state: MultiState) -> str:
        if state.get("error"):
            return "finalize"
        if state["work"]:
            return "specialist_tools"
        return "specialist" if state["task_index"] < len(state["plan"]) else "synthesis"

    # ------------------------------------------------------------------ synthèse

    def _synthesis(self, state: MultiState) -> dict:
        """Première rédaction, puis corrections demandées par la réflexion (dans `work`)."""
        trace, work = list(state["trace"]), list(state["work"])
        messages = [SystemMessage(synthesis_prompt(self.enabled, self._today())), *self._history(state),
                    HumanMessage(SYNTHESIS_TASK.format(question=state["question"],
                                                       notes=self._notes_text(state["notes"]))), *work]
        try:
            response, cut = self._call(self.synthesizer, messages, "synthèse", trace)
        except Exception as e:
            trace.append({"type": "erreur", "texte": api_error_message(e)})
            return {"error": api_error_message(e), "trace": trace}
        draft = normalize_citations(response.content or "").strip()
        trace.append({"type": "reponse_proposee", "texte": draft, "correction": state["corrections"]})
        return {"draft": draft, "work": [*work, response], "trace": trace, "truncated": state["truncated"] or cut}


def build_multi_agent(cfg, base_retriever=None, checkpointer=None, bilingual: bool = True,
                      enabled=("doc", "sql", "web"), web_cache: bool = False, web_check: bool = False) -> MultiAgent:
    """Même signature et mêmes réglages que agent.graph.build_agent."""
    if base_retriever is None:
        from src.retriever import build_retriever
        base_retriever = build_retriever(cfg)
    cache = WebCache(cfg.WEB_CACHE_PATH) if web_cache else None
    return MultiAgent(cfg, base_retriever, checkpointer, bilingual, enabled=enabled, web_cache=cache,
                      web_check=web_check)
