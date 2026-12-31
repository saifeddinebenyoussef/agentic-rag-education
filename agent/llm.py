"""Modèles Groq de l'agent (LangChain) : construction, reprises et comptage.

- même modèle que le RAG classique (config.GROQ_MODEL), reasoning_effort « low »,
  1 024 tokens maximum, 60 s de délai ;
- agent : température 0,2 (comme le RAG classique) ; réflexion : température 0 ;
- en cas de limite de débit ou d'indisponibilité passagère : 3 reprises avec des
  pauses croissantes (au moins la durée « retry-after » indiquée par Groq) ;
- chaque appel réussi est compté dans le UsageTracker avec sa catégorie ;
- une réponse coupée par la limite de tokens (finish_reason « length ») est signalée.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

import groq
from langchain_core.messages import AIMessage
from langchain_groq import ChatGroq

from agent.tracing import UsageTracker

RETRY_PAUSES = (5, 15, 30)   # secondes avant la 1re, 2e et 3e reprise
RETRYABLE = (groq.RateLimitError, groq.APIConnectionError, groq.APITimeoutError, groq.InternalServerError)
MAX_TOOL_FORMAT_RETRIES = 2  # appel d'outil mal formé par le modèle (JSON invalide) : on relance, sans pause


def is_daily_quota_error(e: Exception) -> bool:
    """Quota journalier Groq épuisé (requêtes ou tokens par jour) : inutile de réessayer."""
    text = str(e).lower()
    return isinstance(e, groq.RateLimitError) and ("per day" in text or "(rpd)" in text or "(tpd)" in text)


def _is_tool_format_error(e: Exception) -> bool:
    body = getattr(e, "body", None)
    error = body.get("error", body) if isinstance(body, dict) else {}
    return isinstance(e, groq.BadRequestError) and isinstance(error, dict) and error.get("code") == "tool_use_failed"


def make_chat(cfg, temperature: float) -> ChatGroq:
    return ChatGroq(
        model=cfg.GROQ_MODEL,
        temperature=temperature,
        max_tokens=cfg.LLM_MAX_TOKENS,
        reasoning_effort=cfg.LLM_REASONING_EFFORT,
        timeout=cfg.LLM_TIMEOUT,
        max_retries=0,                               # les reprises sont gérées ici (pauses tracées)
        model_kwargs={"include_reasoning": False},   # raisonnement interne non renvoyé (comme le RAG classique)
        api_key=cfg.GROQ_API_KEY,
    )


@dataclass
class CallInfo:
    retries: list[str]
    truncated: bool
    elapsed: float


def _retry_after(e: Exception) -> float:
    try:
        return float(e.response.headers.get("retry-after", 0))
    except Exception:
        return 0.0


def invoke_counted(runnable, messages, tracker: UsageTracker, category: str, model: str,
                   raw_of: Callable = lambda r: r, sleep: Callable[[float], None] = time.sleep):
    """Appelle `runnable` avec reprises ; compte les tokens du message brut (raw_of(résultat)).
    Renvoie (résultat, CallInfo). Les erreurs non récupérables sont propagées."""
    retries, t0 = [], time.perf_counter()
    attempt, format_errors = 0, 0
    while True:
        try:
            result = runnable.invoke(messages)
            break
        except RETRYABLE as e:
            if attempt == len(RETRY_PAUSES) or is_daily_quota_error(e):
                raise
            pause = max(RETRY_PAUSES[attempt], min(_retry_after(e), 60))
            attempt += 1
            retries.append(f"{type(e).__name__} : reprise {attempt}/{len(RETRY_PAUSES)} après {pause:.0f} s")
            sleep(pause)
            tracker.record_wait(category, pause, type(e).__name__)
        except groq.BadRequestError as e:
            if not _is_tool_format_error(e) or format_errors == MAX_TOOL_FORMAT_RETRIES:
                raise
            format_errors += 1
            retries.append(f"appel d'outil mal formé par le modèle (JSON invalide) : relance "
                           f"{format_errors}/{MAX_TOOL_FORMAT_RETRIES}")
    raw: AIMessage = raw_of(result)
    usage = getattr(raw, "usage_metadata", None) or {}
    tracker.record(category, model, usage.get("input_tokens", 0), usage.get("output_tokens", 0),
                   time.perf_counter() - t0)
    truncated = (getattr(raw, "response_metadata", {}) or {}).get("finish_reason") == "length"
    return result, CallInfo(retries, truncated, time.perf_counter() - t0)


def api_error_message(e: Exception) -> str:
    """Message clair pour l'utilisateur (aucun détail sensible)."""
    if isinstance(e, groq.AuthenticationError):
        return "Clé API Groq invalide ou absente : vérifiez GROQ_API_KEY dans le fichier .env."
    if is_daily_quota_error(e):
        return ("Quota journalier de l'API Groq atteint (offre gratuite) : réessayez après sa réinitialisation, "
                "ou utilisez une clé avec un quota plus élevé.")
    if isinstance(e, groq.RateLimitError):
        return "Quota de l'API Groq atteint malgré 3 reprises : réessayez dans quelques instants."
    if isinstance(e, (groq.APITimeoutError, groq.APIConnectionError)):
        return "Impossible de joindre l'API Groq (réseau ou délai dépassé) : réessayez."
    if _is_tool_format_error(e):
        return "Le modèle a produit plusieurs appels d'outil mal formés : reformulez la question ou réessayez."
    return f"Erreur de l'API Groq ({type(e).__name__}) : réessayez."
