"""Traçabilité : appels LLM et tokens, comptés par catégorie.

Catégories utilisées dans le projet :
- "agent"      : appels du LLM principal (choix des outils, réponse) ;
- "reflexion"  : vérification / correction de la réponse ;
- "garde-fou"  : contrôle d'entrée (exclu des mesures de comparaison) ;
- "traduction" : traduction FR -> EN de la recherche documentaire
                 (comptée de la même façon pour le RAG classique et l'agent).

Le temps d'attente (pauses des reprises après une limite de débit ou un blocage web)
est enregistré à part (record_wait / sleep), pour séparer temps de calcul et temps d'attente.

format_event() met en forme une étape de la trace (tests et interface).

CountingGroq enveloppe un client Groq existant sans modifier le code du RAG
classique : src/retriever.py appelle client.chat.completions.create(...) comme
d'habitude, et chaque réponse est enregistrée dans le UsageTracker.
"""

import threading
import time
from dataclasses import dataclass, field


@dataclass
class LLMCall:
    category: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    elapsed: float


@dataclass
class UsageTracker:
    calls: list[LLMCall] = field(default_factory=list)
    waits: list[dict] = field(default_factory=list)      # {categorie, secondes, raison}

    def __post_init__(self):
        self._lock = threading.Lock()

    def record(self, category: str, model: str, prompt_tokens: int, completion_tokens: int,
               elapsed: float = 0.0) -> None:
        with self._lock:
            self.calls.append(LLMCall(category, model, prompt_tokens or 0, completion_tokens or 0, elapsed))

    def reset(self) -> None:
        with self._lock:
            self.calls.clear()
            self.waits.clear()

    def record_wait(self, category: str, seconds: float, reason: str = "") -> None:
        with self._lock:
            self.waits.append({"categorie": category, "secondes": round(seconds, 2), "raison": reason})

    def sleep(self, category: str, seconds: float, reason: str = "") -> None:
        """time.sleep, avec enregistrement de l'attente."""
        time.sleep(seconds)
        self.record_wait(category, seconds, reason)

    def wait_total(self, exclude: tuple[str, ...] = ()) -> float:
        return round(sum(w["secondes"] for w in self.waits if w["categorie"] not in exclude), 2)

    def summary(self, exclude: tuple[str, ...] = ()) -> dict[str, dict]:
        """{catégorie: {appels, tokens_entree, tokens_sortie}} + une ligne "total" (hors `exclude`)."""
        out: dict[str, dict] = {}
        for c in self.calls:
            s = out.setdefault(c.category, {"appels": 0, "tokens_entree": 0, "tokens_sortie": 0})
            s["appels"] += 1
            s["tokens_entree"] += c.prompt_tokens
            s["tokens_sortie"] += c.completion_tokens
        total = {"appels": 0, "tokens_entree": 0, "tokens_sortie": 0}
        for cat, s in out.items():
            if cat not in exclude:
                for key in total:
                    total[key] += s[key]
        out["total"] = total
        return out


class _CountingCompletions:
    def __init__(self, completions, tracker: UsageTracker, category: str):
        self._completions, self._tracker, self._category = completions, tracker, category

    def create(self, **kwargs):
        if kwargs.get("stream"):
            raise ValueError("CountingGroq ne gère pas le streaming (non utilisé par le retriever).")
        t0 = time.perf_counter()
        response = self._completions.create(**kwargs)
        usage = getattr(response, "usage", None)
        self._tracker.record(self._category, kwargs.get("model", "?"),
                             getattr(usage, "prompt_tokens", 0), getattr(usage, "completion_tokens", 0),
                             time.perf_counter() - t0)
        return response


class _CountingChat:
    def __init__(self, chat, tracker, category):
        self.completions = _CountingCompletions(chat.completions, tracker, category)


class CountingGroq:
    """Client Groq dont chaque appel chat.completions.create est compté dans `tracker`."""

    def __init__(self, client, tracker: UsageTracker, category: str):
        self.chat = _CountingChat(client.chat, tracker, category)


# ---------------------------------------------------------------------------
# Mise en forme de la trace
# ---------------------------------------------------------------------------

def _short(value, n: int) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= n else text[:n] + "…"


def format_event(e: dict, width: int = 220) -> str:
    """Une ligne (ou quelques lignes) lisible pour une étape de la trace."""
    kind = e["type"]
    if kind == "question":
        return f"QUESTION       {_short(e['texte'], width)}"
    if kind == "garde-fou":
        if "categorie" in e:
            text = f"GARDE-FOU      {e['categorie']} ({e['detecteur']}, Prompt Guard {e.get('score_prompt_guard')})"
            return text + (f" : {e['raison']}" if e.get("raison") else "")
        return f"GARDE-FOU      {e['texte']}"
    if kind == "decision":
        return f"DÉCISION       {_short(', '.join(e['outils']), width)}"
    if kind == "action":
        return f"ACTION         {e['outil']} ← {_short(e['arguments'].get('requete', e['arguments']), width)}"
    if kind == "observation":
        d, extra = e.get("details", {}), ""
        if "requete_executee" in d:
            extra = f" | exécutée : {_short(d['requete_executee'], 160)}"
        if d.get("meilleur_score") is not None:
            extra = f" | meilleur score {d['meilleur_score']}" + (f" | traduction : {d['traduction']}" if d.get("traduction") else "")
        if d.get("tentatives"):
            extra = f" | {'; '.join(d['tentatives'])}"
        return (f"OBSERVATION    {e['outil']} ({e['duree']} s) → {_short(e['resume'], 140)} | sources "
                f"{', '.join(e['sources']) or 'aucune'}{extra}")
    if kind == "reponse_proposee":
        return f"RÉPONSE PROPOSÉE (correction n°{e['correction']}) : {len(e['texte'])} caractères"
    if kind == "reflexion":
        checks = " ".join(f"{k.replace('_ok', '')}={'✓' if e[k] else '✗'}"
                          for k in ("identifiants_ok", "citations_ok", "fidelite_ok", "complete_ok"))
        text = f"RÉFLEXION      {'VALIDE' if e['valide'] else 'À CORRIGER'} ({'LLM' if e['llm'] else 'code seul'}) {checks}"
        text += "".join(f"\n                 - {p}" for p in e["problemes"])
        return text + (f"\n                 ! {e['erreur']}" if e.get("erreur") else "")
    if kind == "verification_web":
        text = f"VÉRIF. WEB     {e['texte']}"
        for c in e.get("affirmations", []):
            fix = f" → {_short(c['correction'], 120)}" if c.get("correction") else ""
            text += f"\n                 - [{c['source']}] {c['statut']} : {_short(c['affirmation'], 110)}{fix}"
        return text
    if kind == "reponse_finale":
        refus = f" (refus : {e['refus']})" if e.get("refus") else ""
        return f"RÉPONSE FINALE sources citées : {', '.join(e['sources_citees']) or 'aucune'}{refus}"
    return f"{kind.upper():<14} {e.get('texte', '')}"
