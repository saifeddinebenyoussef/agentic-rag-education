"""Outil Documents : recherche dans le corpus UNESCO avec le retriever du RAG classique.

Mêmes réglages que le RAG classique (config.py) : k = 8, recherche bilingue
FR + EN, seuil de pertinence 0,78. Le retriever n'est pas modifié : on en crée
une copie légère (même modèle d'embedding, même collection Chroma) dont le
client Groq compte les appels de traduction dans la catégorie "traduction".

Sortie pour l'agent : passages numérotés [D1]…[Dk] avec document, page et section,
ou « AUCUN PASSAGE PERTINENT » sous le seuil (l'agent peut alors reformuler).

Test : python -m tests.test_tools doc
"""

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from agent.tools.sources import SourceRegistry
from agent.tracing import CountingGroq, UsageTracker
from src.prompt import format_source
from src.retriever import Retriever

DESCRIPTION = (
    "Recherche dans le corpus documentaire : 3 publications de l'UNESCO (en anglais) sur l'IA dans "
    "l'éducation : « Guidance for generative AI in education and research » (2023), « AI competency "
    "framework for students » (2024) et « AI competency framework for teachers » (2024). "
    "À utiliser pour les définitions, recommandations, principes, cadres de compétences "
    "(dimensions, niveaux Acquire/Deepen/Create) et risques de l'IA générative. "
    "Renvoie des passages numérotés [D1], [D2]… à citer dans la réponse. "
    "Si le résultat est « AUCUN PASSAGE PERTINENT », reformule la requête (autres mots-clés, plus "
    "précise ou en anglais) ou utilise une autre source."
)


class DocInput(BaseModel):
    requete: str = Field(description="Requête de recherche en français ou en anglais, précise et autonome "
                                     "(sans « il », « ça » : reprendre les termes de la question).")


def make_doc_tool(base_retriever: Retriever, registry: SourceRegistry, tracker: UsageTracker,
                  k: int, bilingual: bool = True) -> StructuredTool:
    groq_client = base_retriever.groq_client
    retriever = Retriever(
        base_retriever.embedder, base_retriever.collection,
        CountingGroq(groq_client, tracker, "traduction") if groq_client is not None else None,
        base_retriever.translation_model, base_retriever.threshold,
    )

    def search_documents(requete: str) -> tuple[str, dict]:
        r = retriever.retrieve(requete, k, bilingual=bilingual)
        artifact = {"tool": "documents", "requete": requete, "traduction": r.translation,
                    "meilleur_score": round(r.best_score, 3), "seuil": r.threshold,
                    "warnings": r.warnings, "sources": []}
        notes = "".join(f"Note : {w}\n" for w in r.warnings)
        if not r.sufficient:
            return (f"{notes}AUCUN PASSAGE PERTINENT pour « {requete} » (meilleur score {r.best_score:.3f}, "
                    f"seuil {r.threshold}). Reformule la requête ou utilise une autre source.", artifact)

        blocks = []
        for c in r.chunks:
            meta = c["metadata"]
            src = registry.add("doc", c["chunk_id"], format_source(meta), meta.get("url"),
                               chunk_id=c["chunk_id"], score=round(c["score"], 3),
                               page=meta["original_page"], section=meta.get("section"),
                               document=meta["source"], text=c["text"])
            artifact["sources"].append(src.id)
            header = f"[{src.id}] {src.label} (score {c['score']:.3f})"
            if meta.get("section"):
                header += f"\nSection : {meta['section']}"
            blocks.append(f"{header}\n{c['text']}")
        intro = f"{notes}{len(blocks)} passages trouvés pour « {requete} »"
        intro += f" (traduction utilisée : « {r.translation} »)" if r.translation else ""
        return intro + " :\n\n" + "\n\n".join(blocks), artifact

    return StructuredTool.from_function(
        func=search_documents, name="search_documents", description=DESCRIPTION,
        args_schema=DocInput, response_format="content_and_artifact",
    )
