"""Interface Streamlit de l'assistant RAG (étape 9).

Usage : streamlit run app.py
(prérequis : index construit avec « python ingest.py » et GROQ_API_KEY dans .env)
"""

import time

import streamlit as st

import config
from src.generator import Answer, build_generator
from src.loader import load_sources
from src.prompt import INSUFFICIENT_MESSAGE

st.set_page_config(page_title="Assistant RAG – IA dans l'éducation", page_icon="🎓", layout="wide")

EXAMPLES = [
    "Quels sont les niveaux de progression du cadre de compétences pour les élèves ?",
    "Pourquoi les modèles d'IA générative sont-ils qualifiés de boîtes noires ?",
    "Quelles compétences en IA sont attendues des enseignants ?",
]


# ---------------------------------------------------------------------------
# Chargement des ressources (une seule fois, partagé entre les sessions)
# ---------------------------------------------------------------------------

@st.cache_resource(show_spinner="Chargement du modèle d'embedding et de l'index…")
def load_pipeline():
    from src.retriever import build_retriever
    return build_retriever(config), build_generator(config)


def startup_checks():
    """Arrête l'application avec un message clair si un prérequis manque."""
    if not config.GROQ_API_KEY:
        st.error("**Clé API Groq absente.** Copiez `.env.example` en `.env`, renseignez `GROQ_API_KEY`, "
                 "puis relancez l'application.")
        st.stop()
    try:
        return load_pipeline()
    except RuntimeError as e:  # index absent ou construit avec un autre modèle
        st.error(f"**Index indisponible.** {e}")
        st.stop()


# ---------------------------------------------------------------------------
# Affichage
# ---------------------------------------------------------------------------

def md(text: str) -> str:
    """Évite que Streamlit interprète les « $ » comme du LaTeX."""
    return text.replace("$", r"\$")


def render_sources(answer: Answer) -> None:
    if not answer.sources:
        return
    lines = []
    for s in answer.sources:
        refs = ", ".join(f"[{n}]" for n in s["numbers"])
        meta = s["metadata"]
        lines.append(f"- {refs} {s['label']} — [DOI {meta['doi']}]({meta['url']})")
    st.markdown("**Sources**\n\n" + "\n".join(lines))


def render_diagnostic(answer: Answer, retrieval_time: float) -> None:
    r = answer.retrieval
    with st.expander("🔎 Diagnostic : chunks récupérés", expanded=False):
        status = "suffisant" if r.sufficient else "insuffisant → LLM non appelé"
        st.markdown(
            f"- **Question** : {md(r.question)}\n"
            f"- **Traduction (recherche bilingue)** : {md(r.translation) if r.translation else '—'}\n"
            f"- **Meilleur score** : {r.best_score:.3f} (seuil {r.threshold}) → {status}\n"
            f"- **LLM appelé** : {'oui' if answer.llm_called else 'non'} ({config.GROQ_MODEL})"
            f" · **tokens** : {answer.usage.get('prompt_tokens', 0)} envoyés / "
            f"{answer.usage.get('completion_tokens', 0)} générés\n"
            f"- **Temps** : recherche {retrieval_time:.1f} s · génération {answer.elapsed:.1f} s"
        )
        for w in r.warnings:
            st.warning(w)
        for i, c in enumerate(r.chunks, start=1):
            meta = c["metadata"]
            cited = " · ✅ **cité**" if i in answer.cited else ""
            st.markdown(
                f"**[{i}]** score **{c['score']:.3f}** · `{c['chunk_id']}` · trouvé par "
                f"{' + '.join(c.get('matched_by', ['fr'])).upper()}{cited}  \n"
                f"{meta['title']} — p. {meta['original_page']} du PDF original "
                f"(page {meta['extract_page']} de l'extrait, numéro imprimé {meta['printed_page'] or '—'})  \n"
                f"*Section : {md(meta.get('section') or '—')}*"
            )
            st.code(c["text"], language=None, wrap_lines=True)


def render_answer(answer: Answer, retrieval_time: float, diagnostic: bool) -> None:
    if answer.error:
        st.error(answer.error)
    elif answer.insufficient:
        reason = ("aucun passage du corpus n'est assez proche de la question"
                  if not answer.llm_called else "les passages trouvés ne permettent pas de répondre")
        st.warning(f"{INSUFFICIENT_MESSAGE}\n\n*Meilleur score : {answer.retrieval.best_score:.3f} "
                   f"(seuil {config.SCORE_THRESHOLD}) — {reason}.*")
    else:
        st.markdown(md(answer.text))
        render_sources(answer)
    if diagnostic:
        render_diagnostic(answer, retrieval_time)


# ---------------------------------------------------------------------------
# Barre latérale
# ---------------------------------------------------------------------------

def sidebar():
    with st.sidebar:
        st.header("⚙️ Paramètres")
        k = st.slider("Nombre de chunks récupérés (k)", config.TOP_K_MIN, config.TOP_K_MAX, config.TOP_K)
        bilingual = st.toggle("Recherche bilingue (FR + traduction EN)", value=True,
                              help="La question est aussi traduite en anglais (langue du corpus) avant la recherche.")
        diagnostic = st.toggle("Mode diagnostic", value=False,
                               help="Affiche, sous chaque réponse, les chunks récupérés et leurs scores.")
        if st.button("🗑️ Effacer l'historique", use_container_width=True):
            st.session_state.history = []
            st.rerun()

        st.divider()
        st.subheader("📚 Corpus")
        for src in load_sources(config.DATA_DIR).values():
            st.markdown(f"- *{src['title']}* ({src['organization']}, {src['year']}) — "
                        f"[DOI]({src['url']})")
        st.caption(f"Licence {next(iter(load_sources(config.DATA_DIR).values()))['license']}. "
                   "Les pages citées sont celles du PDF original.")
        st.caption(f"Embeddings : `{config.EMBEDDING_MODEL}` · LLM : `{config.GROQ_MODEL}` (Groq)")
    return k, bilingual, diagnostic


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

def main():
    st.title("🎓 Assistant documentaire : l'IA dans l'éducation")
    st.caption("Réponses fondées uniquement sur 3 publications de l'UNESCO, avec leurs sources. "
               "Posez vos questions en français.")

    k, bilingual, diagnostic = sidebar()
    retriever, generator = startup_checks()
    st.session_state.setdefault("history", [])

    # Historique de la session
    for turn in st.session_state.history:
        with st.chat_message("user"):
            st.markdown(md(turn["question"]))
        with st.chat_message("assistant"):
            render_answer(turn["answer"], turn["retrieval_time"], diagnostic)

    # Exemples tant que l'historique est vide
    clicked = None
    if not st.session_state.history:
        st.info("Exemples de questions :")
        cols = st.columns(len(EXAMPLES))
        for col, example in zip(cols, EXAMPLES):
            if col.button(example, use_container_width=True):
                clicked = example

    question = st.chat_input("Posez votre question sur l'IA dans l'éducation…") or clicked
    if not question:
        return

    with st.chat_message("user"):
        st.markdown(md(question))
    with st.chat_message("assistant"):
        with st.spinner("Recherche des passages pertinents…"):
            t0 = time.perf_counter()
            retrieval = retriever.retrieve(question, k, bilingual=bilingual)
            retrieval_time = time.perf_counter() - t0

        result: dict = {}
        live = st.empty()
        with live.container():
            st.write_stream(generator.generate_stream(retrieval, on_done=lambda a: result.update(answer=a)))
        live.empty()  # remplacé par l'affichage final (texte, sources, diagnostic)
        answer = result["answer"]
        render_answer(answer, retrieval_time, diagnostic)

    st.session_state.history.append(
        {"question": question, "answer": answer, "retrieval_time": retrieval_time})


main()
