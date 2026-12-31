"""Interface Streamlit de l'agent RAG multi-sources (mini-projet 2).

Usage : streamlit run app_agent.py --server.port 8502
(le RAG classique reste disponible : streamlit run app.py)

Prérequis : index Chroma (python ingest.py), base SQL (python -m sql.create_db),
GROQ_API_KEY dans .env.
"""

import time
import uuid

import streamlit as st
from langgraph.checkpoint.memory import MemorySaver

import config
from agent.graph import Agent
from agent.multi.graph import MultiAgent
from agent.tracing import format_event

st.set_page_config(page_title="Agent RAG multi-sources – IA dans l'éducation", page_icon="🧭", layout="wide")

EXAMPLES = {
    "📄 Documents": "Pourquoi les modèles d'IA générative sont-ils qualifiés de boîtes noires ?",
    "🗄️ SQL": "Combien d'heures de formation à l'éthique de l'IA ont été suivies dans chaque ville ?",
    "🌐 Web": "Quelles initiatives récentes l'UNESCO a-t-elle annoncées en 2026 sur l'IA dans l'éducation ?",
    "🔀 Combinée": ("Quelle dimension du référentiel UNESCO des enseignants est la moins couverte par les formations "
                   "de la base, et que recommande l'UNESCO pour cette dimension ?"),
}
SOURCE_LABELS = {"doc": "Documents (corpus UNESCO)", "sql": "Base SQL (données fictives)", "web": "Recherche web"}
CATEGORY_LABELS = {"agent": "agent", "reflexion": "réflexion", "traduction": "traduction", "garde-fou": "garde-fou",
                   "verification_web": "vérificateur web", "planificateur": "planificateur",
                   "spécialiste documents": "spécialiste documents", "spécialiste SQL": "spécialiste SQL",
                   "spécialiste web": "spécialiste web", "synthèse": "synthèse"}
ARCHITECTURES = {"single": "Single Agent", "multi": "Multi-agent"}
STATUS_ICONS = {"confirmée": "✅", "corrigée": "✏️", "non vérifiable": "❔"}
FICTIVE = "Données fictives générées par script"


# ---------------------------------------------------------------------------
# Ressources partagées et état de session
# ---------------------------------------------------------------------------

@st.cache_resource(show_spinner="Chargement du modèle d'embedding et de l'index…")
def load_retriever():
    from src.retriever import build_retriever
    return build_retriever(config)


def startup_checks():
    """Arrête l'application avec un message clair si un prérequis manque."""
    if not config.GROQ_API_KEY:
        st.error("**Clé API Groq absente.** Copiez `.env.example` en `.env`, renseignez `GROQ_API_KEY`, "
                 "puis relancez l'application.")
        st.stop()
    if not config.SQL_DB_PATH.exists():
        st.error("**Base SQL absente.** Lancez `python -m sql.create_db`, puis relancez l'application.")
        st.stop()
    try:
        return load_retriever()
    except RuntimeError as e:  # index absent ou construit avec un autre modèle
        st.error(f"**Index indisponible.** {e}")
        st.stop()


def init_session():
    st.session_state.setdefault("checkpointer", MemorySaver())   # mémoire conversationnelle de la session
    st.session_state.setdefault("thread_id", str(uuid.uuid4()))
    st.session_state.setdefault("history", [])                   # [(question, résultat)] pour l'affichage
    st.session_state.setdefault("agent_key", None)


def get_agent(retriever, enabled: tuple[str, ...], bilingual: bool, web_check: bool, archi: str) -> Agent:
    """Un agent par session ; reconstruit si l'architecture, les sources, la recherche bilingue ou le
    vérificateur web changent (la mémoire est conservée : même checkpointer, même conversation)."""
    key = (archi, enabled, bilingual, web_check)
    if st.session_state.agent_key != key:
        agent_class = MultiAgent if archi == "multi" else Agent
        st.session_state.agent = agent_class(config, retriever, st.session_state.checkpointer,
                                             bilingual=bilingual, enabled=enabled, web_check=web_check)
        st.session_state.agent_key = key
    return st.session_state.agent


# ---------------------------------------------------------------------------
# Affichage
# ---------------------------------------------------------------------------

def md(text: str) -> str:
    """Évite que Streamlit interprète les « $ » comme du LaTeX."""
    return text.replace("$", r"\$")


def render_sources(groups: dict) -> None:
    if groups["doc"]:
        st.markdown("**📄 Documents**\n\n" + "\n".join(
            f"- [{s['id']}] {s['label']} — [DOI]({s['url']})" if s.get("url") else f"- [{s['id']}] {s['label']}"
            for s in groups["doc"]))
    if groups["sql"]:
        st.markdown(f"**🗄️ Base SQL** — *{FICTIVE.lower()}*")
        for s in groups["sql"]:
            st.markdown(f"[{s['id']}] requête exécutée (lecture seule) :")
            st.code(s["query"], language="sql", wrap_lines=True)
            with st.expander(f"Résultat de [{s['id']}] : {len(s['rows'])} ligne(s) — {FICTIVE.lower()}"):
                if s["rows"]:
                    st.dataframe([dict(zip(s["columns"], row)) for row in s["rows"]], hide_index=True)
                else:
                    st.write("0 ligne.")
    if groups["web"]:
        st.markdown("**🌐 Web**\n\n" + "\n".join(
            f"- [{s['id']}] [{md(s['label'])}]({s['url']}) — moteur : {s.get('moteur') or '?'}"
            for s in groups["web"]))


def n(value: int) -> str:
    """12345 -> « 12 345 » (espace fine insécable)."""
    return f"{value:,}".replace(",", "\u202f")


def render_metrics(r: dict) -> None:
    usage, parts = r["usage"], []
    for cat in CATEGORY_LABELS:
        if cat in usage:
            u = usage[cat]
            parts.append(f"{CATEGORY_LABELS[cat]} {u['appels']} appel(s) "
                         f"({n(u['tokens_entree'])} → {n(u['tokens_sortie'])} tokens)")
    total = usage["total"]
    st.caption(
        f"⏱️ {r['duree']:.1f} s — calcul {r['calcul']:.1f} s · attente des reprises {r['attente']:.1f} s  \n"
        f"🔢 {total['appels']} appel(s) LLM, {n(total['tokens_entree'])} tokens en entrée, "
        f"{n(total['tokens_sortie'])} en sortie" + (f" — {' · '.join(parts)}" if parts else "")
        + f"  \n🛠️ {r['appels_outils']} appel(s) d'outils · {r['corrections']} correction(s) par la réflexion"
    )


def render_trace(r: dict) -> None:
    with st.expander(f"🔎 Trace ({len(r['trace'])} étapes)"):
        st.code("\n".join(f"{i:>2}. {format_event(e)}" for i, e in enumerate(r["trace"], start=1)),
                language=None, wrap_lines=True)
        if r.get("attentes"):
            st.caption("Attentes : " + " · ".join(f"{w['categorie']} {w['secondes']} s ({w['raison']})"
                                                   for w in r["attentes"]))


def render_web_check(v: dict) -> None:
    """Résultat du vérificateur web (agent supplémentaire)."""
    read = sum(p["statut"] == "lue" for p in v["pages"])
    title = f"🕵️ Vérificateur web — pages lues {read}/{len(v['pages'])}"
    if v.get("corrigee"):
        title += " · réponse corrigée"
    with st.expander(title, expanded=bool(v.get("corrigee"))):
        if v.get("corrigee"):
            st.info("La réponse ci-dessus a été corrigée d'après les pages complètes.")
        for c in v["affirmations"]:
            line = f"{STATUS_ICONS.get(c['statut'], '•')} **[{c['source']}] {c['statut']}** — {md(c['affirmation'])}"
            if c.get("correction"):
                line += f"  \n  ↳ selon la page : {md(c['correction'])}"
            if c.get("extrait"):
                line += f"  \n  > {md(c['extrait'])}"
            if c.get("motif"):
                line += f" *({c['motif']})*"
            st.markdown(line)
        for p in v["pages"]:
            if p["statut"] != "lue":
                st.caption(f"[{p['id']}] page inaccessible : {p['erreur']} — {p['url']}")
            elif p.get("phrases_ecartees"):
                st.caption(f"[{p['id']}] {p['phrases_ecartees']} phrase(s) écartée(s) (suspicion d'injection)")
        for extra in (v.get("note"), v.get("erreur")):
            if extra:
                st.caption(f"ℹ️ {extra}")
        if v.get("texte_original"):
            st.markdown("**Réponse avant correction :**")
            st.markdown(md(v["texte_original"]))


def render_answer(r: dict) -> None:
    if r.get("refus"):
        st.warning(r["texte"])
    elif r.get("erreur") and not r.get("cites"):
        st.error(r["texte"])
    elif r.get("insuffisant"):
        st.info(r["texte"])
    else:
        st.markdown(md(r["texte"]))
        render_sources(r["sources"])
        if r.get("verification_web"):
            render_web_check(r["verification_web"])

    notes = []
    if r.get("limites"):
        notes.append("Limite atteinte : " + " ; ".join(r["limites"]) + ". La réponse peut être incomplète.")
    if r.get("coupee"):
        notes.append("Une réponse du modèle a été coupée (limite de tokens).")
    verdict = r.get("verification")
    if verdict and not verdict.get("valide"):
        notes.append("La vérification automatique n'a pas validé entièrement cette réponse : "
                     + " ; ".join(verdict.get("problemes", [])))
    if r.get("masquages"):
        notes.append(f"{r['masquages']} motif(s) ressemblant à une clé API ont été masqués.")
    for note in notes:
        st.warning(note)
    render_metrics(r)
    render_trace(r)


# ---------------------------------------------------------------------------
# Barre latérale
# ---------------------------------------------------------------------------

def sidebar() -> tuple[str, tuple[str, ...], bool, bool, str | None]:
    clicked = None
    with st.sidebar:
        st.header("🏗️ Architecture")
        archi = st.radio("Architecture", list(ARCHITECTURES), format_func=ARCHITECTURES.get, key="archi",
                         label_visibility="collapsed",
                         help="Single Agent : un agent dispose des 3 outils. Multi-agent : un planificateur, un "
                              "spécialiste par source et une synthèse (davantage d'appels LLM). Même modèle, mêmes "
                              "garde-fous, même réflexion ; la conversation est conservée quand on change.")
        st.header("⚙️ Sources")
        enabled = tuple(k for k, label in SOURCE_LABELS.items() if st.checkbox(label, value=True, key=f"src_{k}"))
        bilingual = st.toggle("Recherche bilingue (FR + traduction EN)", value=True,
                              help="Pour les documents : la requête est aussi traduite en anglais (langue du corpus).")
        st.subheader("🕵️ Agent supplémentaire")
        web_check = st.checkbox("Vérificateur web", value=False, key="web_check", disabled="web" not in enabled,
                                help="Lit les pages complètes des URL [W] citées et confirme ou corrige les "
                                     "affirmations (un appel LLM de plus par réponse citant le web). "
                                     "Nécessite la source Web.") and "web" in enabled
        if st.button("🆕 Nouvelle conversation", use_container_width=True,
                     help="Efface l'historique et la mémoire conversationnelle de l'agent."):
            st.session_state.thread_id = str(uuid.uuid4())
            st.session_state.history = []
            st.rerun()

        st.subheader("💡 Exemples")
        for label, question in EXAMPLES.items():
            if st.button(f"{label} — {question}", use_container_width=True, key=f"ex_{label}"):
                clicked = question

        st.divider()
        st.caption(f"Agent : `{config.GROQ_MODEL}` (Groq) · garde-fou : `{config.GUARD_MODEL}` + Prompt Guard · "
                   f"embeddings : `{config.EMBEDDING_MODEL}`")
        st.caption("Mémoire : les 6 derniers échanges de la conversation.")
    return archi, enabled, bilingual, web_check, clicked


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

def main():
    st.title("🧭 Agent RAG multi-sources : l'IA dans l'éducation")
    st.caption("L'agent choisit et combine trois sources : publications de l'UNESCO, base SQL des formations "
               f"des enseignants à l'IA ({FICTIVE.lower()}) et recherche web. Chaque réponse est vérifiée "
               "avant affichage et cite ses sources.")

    init_session()
    archi, enabled, bilingual, web_check, clicked = sidebar()
    retriever = startup_checks()

    for question, result in st.session_state.history:
        with st.chat_message("user"):
            st.markdown(md(question))
        with st.chat_message("assistant"):
            render_answer(result)

    if not enabled:
        st.warning("Activez au moins une source dans la barre latérale.")
        st.chat_input("Activez une source pour poser une question…", disabled=True)
        return
    agent = get_agent(retriever, enabled, bilingual, web_check, archi)

    question = st.chat_input("Posez votre question sur l'IA dans l'éducation…") or clicked
    if not question:
        if not st.session_state.history:
            st.info("Posez une question, ou choisissez un exemple dans la barre latérale.")
        return

    with st.chat_message("user"):
        st.markdown(md(question))
    with st.chat_message("assistant"):
        result = None
        t0 = time.perf_counter()
        with st.status("L'agent travaille…", expanded=True) as status:
            for item in agent.ask_stream(question, st.session_state.thread_id):
                if "event" in item and item["event"]["type"] not in ("question", "reponse_proposee"):
                    st.text(format_event(item["event"], width=160))
                elif "result" in item:
                    result = item["result"]
            label = f"Terminé en {time.perf_counter() - t0:.1f} s — {len(result['trace'])} étapes"
            status.update(label=label, state="complete" if not result.get("erreur") else "error", expanded=False)
        render_answer(result)

    st.session_state.history.append((question, result))


main()
