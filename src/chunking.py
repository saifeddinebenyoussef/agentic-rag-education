"""Étape 3 - Chunking & Metadata : découpage en chunks avec source et page.

- Découpage page par page : chaque chunk appartient à une seule page, donc sa
  page citée (« p. X du PDF original ») est exacte.
- RecursiveCharacterTextSplitter (LangChain Text Splitters) : coupe d'abord
  entre paragraphes, puis lignes, puis phrases, puis mots, avec chevauchement.
- Chaque chunk garde son texte d'origine (affiché) et un texte enrichi du
  titre du document (utilisé pour l'embedding à l'étape 4).

Vérification : python -m src.chunking
"""

from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.loader import LoadedDocument
from src.preprocessing import PageText


@dataclass
class Chunk:
    """Un chunk et ses métadonnées (stockées avec le vecteur à l'étape 5)."""

    chunk_id: str
    text: str                 # texte d'origine, affiché dans l'interface
    metadata: dict

    @property
    def text_for_embedding(self) -> str:
        """Texte enrichi du titre du document et de la section
        (le préfixe e5 « passage: » est ajouté à l'étape 4)."""
        context = " > ".join(x for x in (self.metadata["title"], self.metadata.get("section")) if x)
        return f"[{context}] {self.text}"


def make_splitter(chunk_size: int, chunk_overlap: int, separators: list[str]) -> RecursiveCharacterTextSplitter:
    return RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=separators,
        keep_separator="end",   # le point reste à la fin de sa phrase
        strip_whitespace=True,
    )


HEADING_MAX_CHARS = 120


def _is_orphan_heading(text: str) -> bool:
    """Titre isolé : court, sur une ligne, sans ponctuation finale de phrase."""
    return len(text) <= HEADING_MAX_CHARS and "\n" not in text and not text.rstrip().endswith((".", ";", ":", "?", "!"))


def _attach_headings(texts: list[str]) -> list[str]:
    """Rattache un titre orphelin au chunk suivant de la même page (dépassement de quelques dizaines de caractères)."""
    out, pending = [], ""
    for t in texts:
        if _is_orphan_heading(t):
            pending += t + "\n\n"
            continue
        out.append(pending + t)
        pending = ""
    if pending:
        out.append(pending.strip())  # titre en fin de page : conservé tel quel
    return out


def chunk_pages(
    pages: list[PageText],
    documents: list[LoadedDocument],
    chunk_size: int,
    chunk_overlap: int,
    separators: list[str],
) -> list[Chunk]:
    """Découpe chaque page nettoyée en chunks munis de leurs métadonnées."""
    splitter = make_splitter(chunk_size, chunk_overlap, separators)
    sources = {d.file_name: d.metadata for d in documents}
    chunks = []
    for page in pages:
        src = sources[page.file_name]
        cursor = 0
        for i, text in enumerate(_attach_headings(splitter.split_text(page.text)), start=1):
            chunk_id = f"{src['short_id']}_p{page.original_page}_c{i:02d}"
            # position du chunk dans la page -> section en vigueur à son début
            start = page.text.find(text[:60], cursor)
            start = cursor if start < 0 else start
            cursor = start + 1
            chunks.append(Chunk(
                chunk_id=chunk_id,
                text=text,
                metadata={
                    "chunk_id": chunk_id,
                    "source": page.file_name,
                    "title": src["title"],
                    "section": page.section_at(start),       # ex. « 3.2 Progression levels > Level 2: Apply »
                    "organization": src["organization"],
                    "year": src["year"],
                    "doi": src["doi"],
                    "url": src["url"],
                    "original_page": page.original_page,     # page du PDF original (citée)
                    "extract_page": page.extract_page,       # diagnostic
                    "printed_page": page.printed_page or "",  # diagnostic ("" si absent)
                    "chunk_index": i,
                    "char_length": len(text),
                },
            ))
    return chunks


if __name__ == "__main__":
    import statistics
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from transformers import AutoTokenizer

    import config
    from src.loader import load_documents
    from src.preprocessing import parse_documents

    docs = load_documents(config.DATA_DIR)
    pages = parse_documents(docs)
    chunks = chunk_pages(pages, docs, config.CHUNK_SIZE, config.CHUNK_OVERLAP, config.CHUNK_SEPARATORS)

    # Taille réelle en tokens, telle que le modèle e5 la verra (préfixe compris)
    tokenizer = AutoTokenizer.from_pretrained(config.EMBEDDING_MODEL)
    tokens = {c.chunk_id: len(tokenizer("passage: " + c.text_for_embedding)["input_ids"]) for c in chunks}
    limit = tokenizer.model_max_length

    def stats(values):
        return f"min {min(values)} / moy {statistics.mean(values):.0f} / max {max(values)}"

    print(f"Paramètres : chunk_size={config.CHUNK_SIZE}, overlap={config.CHUNK_OVERLAP}, "
          f"séparateurs={config.CHUNK_SEPARATORS}\n")
    for doc in docs:
        cs = [c for c in chunks if c.metadata["source"] == doc.file_name]
        print(f"- {doc.metadata['short_id']:9} {len(cs):3} chunks | caractères {stats([len(c.text) for c in cs])}"
              f" | tokens e5 {stats([tokens[c.chunk_id] for c in cs])}")
    over = [cid for cid, n in tokens.items() if n > limit]
    print(f"\nTotal : {len(chunks)} chunks ; tokens e5 {stats(list(tokens.values()))} "
          f"(limite du modèle : {limit}) ; chunks tronqués : {len(over)}")
    assert len({c.chunk_id for c in chunks}) == len(chunks), "chunk_id non uniques"

    for cid in (sys.argv[1:] or ["teachers_p21_c03", "guidance_p12_c03"]):
        c = next((c for c in chunks if c.chunk_id == cid), None)
        if c is None:
            print(f"\n(chunk {cid} introuvable)")
            continue
        print(f"\n=== {cid} ({len(c.text)} caractères, {tokens[cid]} tokens) ===")
        print("Métadonnées :", c.metadata)
        print("Texte pour l'embedding :", c.text_for_embedding[:80], "...")
        print(c.text)
