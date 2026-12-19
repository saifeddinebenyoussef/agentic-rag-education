"""Étape 1 - Loading : chargement des fichiers PDF du corpus.

Charge uniquement les PDF du dossier data/ et associe à chacun ses métadonnées
de référence (data/sources.json), dont la correspondance des pages
extrait -> document original.

Vérification : python -m src.loader
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

SOURCES_FILE = "sources.json"


@dataclass
class LoadedDocument:
    """Un PDF chargé et ses métadonnées de référence."""

    file_name: str
    path: Path
    pdf: pymupdf.Document
    metadata: dict = field(default_factory=dict)

    @property
    def page_count(self) -> int:
        return self.pdf.page_count

    def original_page(self, extract_page: int) -> int:
        """Convertit un numéro de page de l'extrait (à partir de 1) en page du document original."""
        for rng in self.metadata.get("page_mapping", []):
            if rng["extract_start"] <= extract_page <= rng["extract_end"]:
                return rng["original_start"] + extract_page - rng["extract_start"]
        raise ValueError(f"{self.file_name} : page {extract_page} absente de page_mapping")


def load_sources(data_dir: Path) -> dict:
    """Lit data/sources.json (métadonnées de référence de chaque PDF)."""
    with open(data_dir / SOURCES_FILE, encoding="utf-8") as f:
        return json.load(f)


def load_documents(data_dir: Path) -> list[LoadedDocument]:
    """Charge tous les PDF de data_dir, triés par nom, avec leurs métadonnées.

    Lève une erreur si un PDF n'a pas d'entrée dans sources.json, si son
    page_mapping ne couvre pas exactement toutes ses pages, ou si un PDF ne
    contient aucun texte extractible (PDF scanné nécessitant l'OCR).
    """
    data_dir = Path(data_dir)
    sources = load_sources(data_dir)
    pdf_paths = sorted(data_dir.glob("*.pdf"))
    if not pdf_paths:
        raise FileNotFoundError(f"Aucun PDF trouvé dans {data_dir}")

    documents = []
    for path in pdf_paths:
        if path.name not in sources:
            raise KeyError(f"{path.name} n'a pas d'entrée dans {SOURCES_FILE}")
        doc = LoadedDocument(path.name, path, pymupdf.open(path), sources[path.name])
        _check_page_mapping(doc)
        _check_extractable_text(doc)
        documents.append(doc)
    return documents


def _check_page_mapping(doc: LoadedDocument) -> None:
    """Vérifie que page_mapping couvre exactement les pages 1..page_count."""
    covered = []
    for rng in doc.metadata.get("page_mapping", []):
        covered.extend(range(rng["extract_start"], rng["extract_end"] + 1))
    if sorted(covered) != list(range(1, doc.page_count + 1)):
        raise ValueError(
            f"{doc.file_name} : page_mapping couvre {len(covered)} page(s), "
            f"le PDF en contient {doc.page_count}"
        )


def _check_extractable_text(doc: LoadedDocument) -> None:
    """Vérifie que le PDF contient du texte extractible (pas uniquement scanné)."""
    if not any(page.get_text().strip() for page in doc.pdf):
        raise ValueError(f"{doc.file_name} : aucun texte extractible (OCR nécessaire)")


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from config import DATA_DIR

    docs = load_documents(DATA_DIR)
    total = 0
    print(f"{len(docs)} document(s) chargé(s) depuis {DATA_DIR}\n")
    for d in docs:
        first, last = d.original_page(1), d.original_page(d.page_count)
        print(f"- {d.file_name}")
        print(f"    {d.metadata['organization']} ({d.metadata['year']}) - {d.metadata['title']}")
        print(f"    {d.page_count} pages (pages originales {first} à {last}, discontinues possibles)")
        total += d.page_count
    print(f"\nTotal : {total} pages")
