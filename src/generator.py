"""Étape 8 - Answer Generation : génération de la réponse via Groq.

- Si aucun chunk n'atteint le seuil de pertinence, le LLM n'est pas appelé :
  la réponse est directement la phrase « information insuffisante ».
- Sinon, le prompt de l'étape 7 est envoyé au LLM (réponse complète ou en streaming).
- Les citations [n] de la réponse sont analysées pour n'afficher que les
  sources réellement utilisées (dédoublonnées par document et par page).
- Les erreurs de l'API (quota, réseau, clé) donnent un message clair.

Vérification : python -m src.generator ["question" ...]
"""

import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import groq
from groq import Groq

from src.prompt import INSUFFICIENT_MESSAGE, build_messages, format_source
from src.retriever import RetrievalResult

CITATION = re.compile(r"\[(\d+(?:\s*[,;–-]\s*\d+)*)\]")
# Format de citation natif de certains modèles (gpt-oss) : 【5†L1-L3】 ou 【1】 -> ramené à [5], [1]
NATIVE_CITATION = re.compile(r"【\s*(\d+)\s*(?:†[^】]*)?】")


def normalize_citations(text: str) -> str:
    return NATIVE_CITATION.sub(r"[\1]", text)


@dataclass
class Answer:
    question: str
    text: str
    sources: list[dict] = field(default_factory=list)  # {label, numbers, metadata}
    cited: list[int] = field(default_factory=list)      # numéros d'extraits cités (1..k)
    insufficient: bool = False
    llm_called: bool = False
    error: str | None = None
    usage: dict = field(default_factory=dict)
    elapsed: float = 0.0
    retrieval: RetrievalResult | None = None


def extract_citations(text: str, n_chunks: int) -> list[int]:
    """Numéros [n] cités dans la réponse ([1], [1, 3], [1][2], [2-4]), dans l'ordre d'apparition."""
    cited = []
    for group in CITATION.findall(text):
        numbers = [int(x) for x in re.findall(r"\d+", group)]
        if re.search(r"[–-]", group) and len(numbers) == 2:
            numbers = list(range(numbers[0], numbers[1] + 1))
        for n in numbers:
            if 1 <= n <= n_chunks and n not in cited:
                cited.append(n)
    return cited


def cited_sources(cited: list[int], chunks: list[dict]) -> list[dict]:
    """Sources citées, dédoublonnées par (document, page) ; ordre de première citation."""
    sources: dict[tuple, dict] = {}
    for n in cited:
        meta = chunks[n - 1]["metadata"]
        key = (meta["source"], meta["original_page"])
        if key not in sources:
            sources[key] = {"label": format_source(meta), "numbers": [], "metadata": meta}
        sources[key]["numbers"].append(n)
    return list(sources.values())


def is_insufficient(text: str) -> bool:
    normalize = lambda s: re.sub(r"[\s«»\"“”'’]+", " ", s).strip().lower().rstrip(" .")
    return normalize(INSUFFICIENT_MESSAGE) in normalize(text)


class MissingKeyError(Exception):
    """GROQ_API_KEY absente du fichier .env."""


def api_error_message(e: Exception) -> str:
    """Message clair pour l'utilisateur (aucun détail sensible)."""
    if isinstance(e, (MissingKeyError, groq.AuthenticationError)):
        return "Clé API Groq invalide ou absente : vérifiez GROQ_API_KEY dans le fichier .env."
    if isinstance(e, groq.RateLimitError):
        return "Quota de l'API Groq atteint : réessayez dans quelques instants."
    if isinstance(e, (groq.APITimeoutError, groq.APIConnectionError)):
        return "Impossible de joindre l'API Groq (réseau ou délai dépassé) : réessayez."
    return f"Erreur de l'API Groq ({type(e).__name__}) : réessayez."


class Generator:
    def __init__(self, client: Groq | None, model: str, temperature: float,
                 max_tokens: int, reasoning_effort: str):
        self.client = client
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort

    def _request(self, messages: list[dict], stream: bool):
        if self.client is None:
            raise MissingKeyError
        return self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_completion_tokens=self.max_tokens,
            reasoning_effort=self.reasoning_effort,
            include_reasoning=False,
            stream=stream,
        )

    def _no_call_answer(self, retrieval: RetrievalResult) -> Answer | None:
        """Réponse directe (sans LLM) quand le contexte est insuffisant."""
        if retrieval.sufficient:
            return None
        return Answer(retrieval.question, INSUFFICIENT_MESSAGE, insufficient=True, retrieval=retrieval)

    def finalize(self, text: str, retrieval: RetrievalResult, *, usage: dict | None = None,
                 elapsed: float = 0.0, error: str | None = None) -> Answer:
        """Construit l'objet Answer à partir du texte produit par le LLM."""
        text = normalize_citations(text.strip())
        insufficient = error is None and is_insufficient(text)
        cited = [] if insufficient or error else extract_citations(text, len(retrieval.chunks))
        return Answer(
            question=retrieval.question, text=text if not error else "",
            sources=cited_sources(cited, retrieval.chunks), cited=cited,
            insufficient=insufficient, llm_called=True, error=error,
            usage=usage or {}, elapsed=elapsed, retrieval=retrieval,
        )

    def generate(self, retrieval: RetrievalResult) -> Answer:
        """Réponse complète (non streamée)."""
        direct = self._no_call_answer(retrieval)
        if direct:
            return direct
        t0 = time.perf_counter()
        try:
            r = self._request(build_messages(retrieval.question, retrieval.chunks), stream=False)
        except Exception as e:
            return self.finalize("", retrieval, error=api_error_message(e), elapsed=time.perf_counter() - t0)
        usage = {"prompt_tokens": r.usage.prompt_tokens, "completion_tokens": r.usage.completion_tokens}
        return self.finalize(r.choices[0].message.content or "", retrieval,
                             usage=usage, elapsed=time.perf_counter() - t0)

    def generate_stream(self, retrieval: RetrievalResult,
                        on_done: Callable[[Answer], None] | None = None) -> Iterator[str]:
        """Version streaming : produit le texte au fur et à mesure.
        À la fin, l'objet Answer complet est transmis à `on_done` (utilisé par
        l'interface, sûr si plusieurs sessions partagent le générateur) et
        conservé dans self.last_answer (pratique pour les tests)."""
        for piece in self._stream(retrieval):
            yield piece
        if on_done:
            on_done(self.last_answer)

    def _stream(self, retrieval: RetrievalResult) -> Iterator[str]:
        self.last_answer = self._no_call_answer(retrieval)
        if self.last_answer:
            yield self.last_answer.text
            return
        t0, parts, usage = time.perf_counter(), [], {}
        try:
            for chunk in self._request(build_messages(retrieval.question, retrieval.chunks), stream=True):
                if chunk.choices and chunk.choices[0].delta.content:
                    parts.append(chunk.choices[0].delta.content)
                    yield parts[-1]
                x = getattr(chunk, "x_groq", None)
                if x is not None and getattr(x, "usage", None):
                    usage = {"prompt_tokens": x.usage.prompt_tokens,
                             "completion_tokens": x.usage.completion_tokens}
        except Exception as e:
            self.last_answer = self.finalize("", retrieval, error=api_error_message(e),
                                             elapsed=time.perf_counter() - t0)
            return
        self.last_answer = self.finalize("".join(parts), retrieval, usage=usage,
                                         elapsed=time.perf_counter() - t0)


def build_generator(cfg) -> Generator:
    client = Groq(api_key=cfg.GROQ_API_KEY, timeout=cfg.LLM_TIMEOUT) if cfg.GROQ_API_KEY else None
    return Generator(client, cfg.GROQ_MODEL, cfg.LLM_TEMPERATURE, cfg.LLM_MAX_TOKENS, cfg.LLM_REASONING_EFFORT)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import config
    from src.retriever import build_retriever

    retriever, generator = build_retriever(config), build_generator(config)
    questions = sys.argv[1:] or [
        "Quels sont les niveaux de progression du cadre de compétences pour les élèves ?",
        "Pourquoi les modèles d'IA générative sont-ils qualifiés de boîtes noires ?",
        "Combien de paramètres possède GPT-3 ?",
        "Comment utiliser ChatGPT pour corriger des copies d'examen ?",
        "Quel est le budget de l'UNESCO consacré à l'IA en 2025 ?",
        "Quelle est la recette de la pizza margherita ?",
    ]
    for i, q in enumerate(questions):
        retrieval = retriever.retrieve(q, config.TOP_K)
        # la première question passe par le streaming, les autres par l'appel complet
        if i == 0:
            print(f"\n{'=' * 100}\nQ : {q}  [streaming]\n")
            for piece in generator.generate_stream(retrieval):
                print(piece, end="", flush=True)
            print()
            a = generator.last_answer
        else:
            a = generator.generate(retrieval)
            print(f"\n{'=' * 100}\nQ : {q}\n\n{a.text or ''}")
        status = "ERREUR : " + a.error if a.error else ("INSUFFISANT" if a.insufficient else "réponse")
        print(f"\n-> {status} | score max {retrieval.best_score:.3f} | LLM appelé : {a.llm_called} | "
              f"{a.elapsed:.1f} s | tokens {a.usage}")
        for s in a.sources:
            print(f"   Source {s['numbers']} : {s['label']}")
