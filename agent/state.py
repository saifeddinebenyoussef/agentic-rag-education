"""État LangGraph de l'agent.

Deux niveaux de mémoire :
- `messages` : la mémoire conversationnelle, conservée d'une question à l'autre par
  le checkpointer (MemorySaver, une conversation par session / thread_id). Elle ne
  contient que les questions et les réponses finales (avec leurs identifiants de
  sources), jamais les sorties brutes des outils.
- `work` : les messages de travail de la question en cours (appels d'outils,
  observations, critiques de la réflexion). Remis à zéro à chaque question.
"""

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]   # mémoire : questions + réponses finales
    question: str
    work: list[AnyMessage]          # tour en cours (remplacé à chaque nœud, pas cumulé)
    tool_calls: int                 # appels d'outils exécutés pour cette question
    corrections: int                # corrections demandées par la réflexion
    draft: str                      # dernière réponse proposée par l'agent
    verdicts: list[dict]            # verdicts successifs de la réflexion
    limits: list[str]               # limites atteintes (outils, itérations…)
    truncated: bool                 # une réponse du LLM a été coupée (max_tokens)
    error: str | None               # erreur bloquante (API indisponible…)
    blocked: dict | None            # refus du garde-fou d'entrée (catégorie, détecteur, message)
    trace: list[dict]               # actions, observations, décisions (traçabilité)
    answer: dict                    # réponse finale (texte, sources citées, indicateurs)
    web_check: dict | None          # résultat du vérificateur web (agent supplémentaire, optionnel)
