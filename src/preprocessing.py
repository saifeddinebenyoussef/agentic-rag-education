"""Étape 2 - Parsing & Preprocessing : extraction et nettoyage du texte.

Extraction page par page avec PyMuPDF, par blocs (même découpage que
page.get_text("blocks")), mais lus via get_text("dict") pour accéder aux
spans et donc à la police : c'est ce qui permet de reconnaître les appels de
note (chiffres en exposant) sans toucher aux vrais nombres (GPT-4, 2023...).

Traitements, dans l'ordre :
1. Suppression des en-têtes (titres courants, bande du haut de page) et des
   numéros de page isolés en bas de page (conservés en métadonnée).
2. Suppression des appels de note : spans en exposant ne contenant que des chiffres.
3. Tableaux détectés par page.find_tables() : rendus ligne par ligne
   (« cellule | cellule | ... ») au lieu de blocs éparpillés.
4. Ordre de lecture tenant compte des deux colonnes : colonne gauche puis
   colonne droite, entre les blocs pleine largeur (titres, encadrés).
5. Nettoyage du texte : lignes recollées, puces normalisées (« - »),
   caractères parasites retirés, espaces normalisés, césures traitées de
   façon prudente (le trait d'union est conservé sauf preuve du contraire).
6. Suppression des éléments non informatifs : texte espacé lettre par
   lettre (« S H O R T S U M M A R Y ») et citation de la Constitution de
   l'UNESCO (« Since wars begin... »).
7. Paragraphes coupés (fin sans ponctuation + suite en minuscule) recollés.

Vérification : python -m src.preprocessing
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

import pymupdf

from src.loader import LoadedDocument

# --- Paramètres de mise en page (fractions de la page, valables pour les 2 formats du corpus)
HEADER_BAND = 0.06   # bloc entièrement au-dessus de 6 % de la hauteur = en-tête courant
FOOTER_BAND = 0.90   # bloc numérique sous 90 % de la hauteur = numéro de page
COLUMN_TOLERANCE = 0.10  # marge autour du milieu de page pour classer un bloc en colonne

# --- Caractères et motifs
BULLET_GLYPHS = "•●▪■◦\x84¾"           # puces (dont glyphes de police mal encodés)
PARASITE_CHARS = dict.fromkeys(map(ord, "\x07​﻿"), None)
SPACE_CHARS = dict.fromkeys(map(ord, "\xa0    \t"), " ")
LETTER_SPACED = re.compile(r"^(?:\S ){4,}\S$")           # « S H O R T S U M M A R Y »
UNESCO_MOTTO = re.compile(r"^[“\"]?Since wars begin in the minds of men")
SENTENCE_END = re.compile(r"[.!?:;”’)\]]$")
WORD = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)*")


@dataclass
class PageText:
    """Texte nettoyé d'une page, avec ses métadonnées de localisation."""

    file_name: str
    extract_page: int            # page dans l'extrait (1..n)
    original_page: int           # page du PDF original (affichée dans les sources)
    printed_page: str | None     # numéro imprimé sur la page, s'il existe
    text: str
    raw_chars: int = 0           # taille du texte brut (get_text()), pour comparaison
    removed: dict = field(default_factory=dict)  # éléments retirés (pour le diagnostic)
    # Chemin de section en vigueur à partir d'une position du texte :
    # [(0, "3.2 Progression levels"), (812, "3.2 Progression levels > Level 2: Apply"), ...]
    sections: list[tuple[int, str]] = field(default_factory=list)

    def section_at(self, offset: int) -> str:
        """Chemin de section en vigueur à la position `offset` du texte de la page."""
        current = ""
        for start, path in self.sections:
            if start > offset:
                break
            current = path
        return current


@dataclass
class _Block:
    x0: float
    y0: float
    x1: float
    y1: float
    lines: list[str]
    is_table: bool = False
    font_size: float = 0.0       # plus petite taille de police du bloc (hors appels de note)
    light: bool = False          # police « Light » (chiffres d'infographie)


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

def _is_footnote_span(span: dict) -> bool:
    """Appel de note : span en exposant (bit 0 des flags) composé uniquement de chiffres."""
    return bool(span["flags"] & 1) and span["text"].strip().isdigit()


def _extract_blocks(page: pymupdf.Page, removed: dict) -> list[_Block]:
    """Blocs texte de la page, sans les appels de note."""
    blocks = []
    for b in page.get_text("dict")["blocks"]:
        if b["type"] != 0:  # 0 = texte, 1 = image
            continue
        lines, sizes, light = [], [], False
        for line in b["lines"]:
            parts = []
            for span in line["spans"]:
                if _is_footnote_span(span):
                    before = "".join(parts)[-25:] or (lines[-1][-25:] if lines else "")
                    removed.setdefault("footnotes", []).append(
                        (_clean_inline(before), span["text"].strip()))
                    parts.append(re.sub(r"\S", "", span["text"]))  # garde l'espace éventuel
                    continue
                parts.append(span["text"])
                if span["text"].strip():
                    sizes.append(span["size"])
                    light = light or "Light" in span["font"]
            lines.append("".join(parts))
        blocks.append(_Block(*b["bbox"], lines=lines, font_size=min(sizes, default=0.0), light=light))
    return blocks


def _cell_text(page: pymupdf.Page, rect: tuple) -> str:
    """Texte d'une cellule de tableau, sans appels de note."""
    if rect is None:
        return ""
    words = []
    for b in page.get_text("dict", clip=pymupdf.Rect(rect))["blocks"]:
        for line in b.get("lines", []):
            words.append("".join(re.sub(r"\S", "", s["text"]) if _is_footnote_span(s) else s["text"]
                                 for s in line["spans"]))
    return _clean_inline(" ".join(words)).lstrip(BULLET_GLYPHS + " ")


def _extract_tables(page: pymupdf.Page) -> list[_Block]:
    """Tableaux détectés, rendus en lignes « cellule | cellule | ... »."""
    tables = []
    for tab in page.find_tables().tables:
        rows = []
        for row in tab.rows:
            cells = [_cell_text(page, c) for c in row.cells]
            cells = [c for c in cells if c]
            if cells:
                rows.append(" | ".join(cells))
        if rows:
            tables.append(_Block(*tab.bbox, lines=rows, is_table=True))
    return tables


def _inside(block: _Block, rect: _Block) -> bool:
    cx, cy = (block.x0 + block.x1) / 2, (block.y0 + block.y1) / 2
    return rect.x0 <= cx <= rect.x1 and rect.y0 <= cy <= rect.y1


# ---------------------------------------------------------------------------
# Ordre de lecture (deux colonnes)
# ---------------------------------------------------------------------------

CAPTION = re.compile(r"^(Table|Box|Figure)\s*\d+[.:]")


def _is_caption(block: _Block) -> bool:
    """Légende de tableau ou d'encadré : rattachée à l'élément pleine largeur qui suit."""
    return bool(CAPTION.match(_clean_inline(" ".join(block.lines))))


def _looks_like_heading(block: _Block) -> bool:
    text = _clean_inline(" ".join(block.lines))
    return _is_heading(block, text)


def _reading_order(blocks: list[_Block], width: float) -> list[_Block]:
    """Colonne gauche puis droite, segment par segment entre les blocs pleine largeur.

    Un bloc large qui chevauche verticalement un bloc de colonne (cas des
    infographies des pages de résumé) est traité comme un bloc de la colonne gauche.
    """
    mid, tol = width / 2, COLUMN_TOLERANCE * width
    in_column = [b for b in blocks if not b.is_table and not _is_caption(b)]
    left = [b for b in in_column if b.x1 <= mid + tol]
    right = [b for b in in_column if b.x0 >= mid - tol and b not in left]
    full = [b for b in blocks if b not in left and b not in right]

    separators = []
    for b in full:
        overlaps = any(c.y0 < b.y1 and b.y0 < c.y1 for c in left + right)
        if overlaps and not b.is_table:
            left.append(b)
        else:
            separators.append(b)

    # Titre de la colonne gauche alors que toute la colonne droite de sa bande se termine
    # au-dessus de lui : il ouvre une nouvelle bande sous les deux colonnes
    # -> traité comme pleine largeur. (Si la colonne droite descend plus bas, elle
    # continue la section du titre : on garde l'ordre normal.)
    for h in [b for b in left if _looks_like_heading(b)]:
        band_start = max((s.y1 for s in separators if s.y1 <= h.y0), default=float("-inf"))
        band_end = min((s.y0 for s in separators if s.y0 > h.y0), default=float("inf"))
        band_right = [r for r in right if band_start <= r.y0 < band_end]
        if band_right and all(r.y1 <= h.y0 for r in band_right):
            left.remove(h)
            separators.append(h)
    separators.sort(key=lambda b: b.y0)

    ordered, previous_y = [], float("-inf")
    for sep in separators + [None]:
        limit = sep.y0 if sep else float("inf")
        for column in (left, right):
            ordered += sorted((b for b in column if previous_y <= b.y0 < limit), key=lambda b: b.y0)
        if sep:
            ordered.append(sep)
            previous_y = sep.y0
    return ordered


# ---------------------------------------------------------------------------
# Nettoyage du texte
# ---------------------------------------------------------------------------

def _clean_inline(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(PARASITE_CHARS).translate(SPACE_CHARS)
    return re.sub(r" {2,}", " ", text).strip()


def _join_lines(lines: list[str], vocabulary: set[str], removed: dict) -> str:
    """Recolle les lignes d'un bloc en un paragraphe ; gère puces et césures."""
    out = ""
    for raw in lines:
        line = _clean_inline(raw)
        if not line:
            continue
        if line.strip(BULLET_GLYPHS + " ") == "":        # ligne réduite à une puce
            out += ("\n" if out else "") + "- "
            continue
        if line[0] in BULLET_GLYPHS:                      # « • texte »
            line = "- " + line.lstrip(BULLET_GLYPHS + " ")
            out += ("\n" if out else "") + line
            continue
        if not out or out.endswith("\n- ") or out == "- ":
            out += line                                   # début de bloc ou texte juste après une puce
        elif out.endswith("-") and out[-2:-1].isalpha() and line[0].isalpha():
            out = _join_hyphen(out, line, vocabulary, removed)
        elif out.endswith(("–", "/")):                    # « AI–\npedagogy », « ensure/\nimprove »
            out += line
        else:
            out += " " + line
    return out.strip()


def _join_hyphen(out: str, line: str, vocabulary: set[str], removed: dict) -> str:
    """Règle prudente : le trait d'union est conservé, sauf si le mot recollé
    sans trait d'union existe ailleurs dans le corpus et pas la forme avec trait d'union."""
    head = re.search(r"([A-Za-z]+)-$", out).group(1)
    tail = re.match(r"[A-Za-z]+", line).group(0)
    merged, hyphenated = (head + tail).lower(), f"{head}-{tail}".lower()
    if merged in vocabulary and hyphenated not in vocabulary:
        removed.setdefault("hyphen_merged", []).append(f"{head}-|{tail} -> {head}{tail}")
        return out[:-1] + line
    removed.setdefault("hyphen_kept", []).append(f"{head}-|{tail} -> {head}-{tail}")
    return out + line


def _is_boilerplate(text: str) -> bool:
    return bool(LETTER_SPACED.match(text) or UNESCO_MOTTO.match(text))


@dataclass
class _Paragraph:
    text: str
    is_heading: bool = False
    font_size: float = 0.0


def _merge_paragraphs(paragraphs: list[_Paragraph]) -> list[_Paragraph]:
    """Recolle un paragraphe coupé (par une colonne) avec sa suite.
    Un titre n'est recollé qu'à la suite d'un titre de même taille
    (« Chapter 3: Structure of the AI competency » + « framework for students »)."""
    merged: list[_Paragraph] = []
    for p in paragraphs:
        prev = merged[-1] if merged else None
        if (prev and prev.is_heading == p.is_heading
                and (not p.is_heading or abs(prev.font_size - p.font_size) < 0.5)
                and not prev.text.startswith("- ") and "\n" not in prev.text
                and not SENTENCE_END.search(prev.text) and p.text[:1].islower()):
            prev.text += " " + p.text
        else:
            merged.append(p)
    return merged


# ---------------------------------------------------------------------------
# Titres de section
# ---------------------------------------------------------------------------

HEADING_MIN_SIZE = 11.0   # corps du texte en 10 pt ; titres de 11 à 23 pt
HEADING_MAX_CHARS = 150
CHAPTER_SIZE = 18.0       # titre non numéroté de cette taille = niveau 1
NUMBERING = re.compile(r"^(?:Chapter\s+\d+|(\d+(?:\.\d+)*))\.?\s")


def _is_heading(block: _Block, text: str) -> bool:
    """Titre : police >= 11 pt (hors infographie), texte court sans ponctuation finale,
    ni légende de tableau ou d'encadré."""
    return (not block.is_table and not block.light and block.font_size >= HEADING_MIN_SIZE
            and len(text) <= HEADING_MAX_CHARS and "\n" not in text
            and not text.rstrip().endswith((".", ",", ";"))
            and not CAPTION.match(text))


def _heading_level(text: str, font_size: float, stack: list[tuple[int, str, bool]]) -> tuple[int, bool]:
    """Niveau d'un titre et s'il est numéroté.
    « Chapter 3 » / « 2. » -> 1 ; « 3.2 » -> 2 ; « 3.2.1 » -> 3 ;
    titre non numéroté -> enfant de la dernière section numérotée (ou niveau 1 si grande police)."""
    m = NUMBERING.match(text)
    if m:
        return (1 if m.group(1) is None else m.group(1).count(".") + 1), True
    if font_size >= CHAPTER_SIZE:
        return 1, False
    numbered = [level for level, _, is_numbered in stack if is_numbered]
    return (max(numbered) + 1 if numbered else 1), False


def _update_stack(stack: list[tuple[int, str, bool]], heading: _Paragraph) -> None:
    """Met à jour le chemin de section (pile de titres) avec un nouveau titre."""
    level, numbered = _heading_level(heading.text, heading.font_size, stack)
    stack[:] = [entry for entry in stack if entry[0] < level]
    stack.append((level, heading.text, numbered))


def _path(stack: list[tuple[int, str, bool]]) -> str:
    return " > ".join(title for _, title, _ in stack)


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

def build_vocabulary(documents: list[LoadedDocument]) -> set[str]:
    """Mots du corpus (hors fragments de fin de ligne), pour arbitrer les césures."""
    counts = Counter()
    for doc in documents:
        for page in doc.pdf:
            for line in page.get_text().splitlines():
                tokens = WORD.findall(line)
                if line.rstrip().endswith("-") and tokens:
                    tokens = tokens[:-1]           # mot coupé : pas une preuve
                counts.update(t.lower() for t in tokens)
    return set(counts)


def parse_page(doc: LoadedDocument, page_index: int, vocabulary: set[str],
               section_stack: list | None = None) -> PageText:
    """Extrait et nettoie une page (page_index à partir de 0).
    `section_stack` (chemin de section courant) est mis à jour pour la page suivante."""
    section_stack = [] if section_stack is None else section_stack
    page = doc.pdf[page_index]
    width, height = page.rect.width, page.rect.height
    removed: dict = {}

    blocks = _extract_blocks(page, removed)

    # En-têtes et numéros de page
    printed_page, kept = None, []
    for b in blocks:
        text = _clean_inline(" ".join(b.lines))
        if b.y1 <= HEADER_BAND * height:
            removed.setdefault("headers", []).append(text)
        elif b.y0 >= FOOTER_BAND * height and text.isdigit():
            printed_page = text
            removed.setdefault("page_numbers", []).append(text)
        else:
            kept.append(b)

    # Tableaux : remplacent les blocs qu'ils contiennent
    tables = _extract_tables(page)
    kept = [b for b in kept if not any(_inside(b, t) for t in tables)] + tables

    paragraphs = []
    for b in _reading_order(kept, width):
        text = "\n".join(b.lines) if b.is_table else _join_lines(b.lines, vocabulary, removed)
        if not text:
            continue
        if _is_boilerplate(text):
            removed.setdefault("boilerplate", []).append(text[:60])
            continue
        paragraphs.append(_Paragraph(text, _is_heading(b, text), b.font_size))

    # Texte de la page + chemin de section en vigueur à chaque position
    sections = [(0, _path(section_stack))] if section_stack else []
    parts, offset = [], 0
    for p in _merge_paragraphs(paragraphs):
        if p.is_heading:
            _update_stack(section_stack, p)
            sections.append((offset, _path(section_stack)))
            removed.setdefault("headings", []).append(_path(section_stack))
        parts.append(p.text)
        offset += len(p.text) + 2  # séparateur "\n\n"

    return PageText(
        file_name=doc.file_name,
        extract_page=page_index + 1,
        original_page=doc.original_page(page_index + 1),
        printed_page=printed_page,
        text="\n\n".join(parts),
        raw_chars=len(page.get_text()),
        removed=removed,
        sections=sections,
    )


def parse_documents(documents: list[LoadedDocument]) -> list[PageText]:
    """Pages nettoyées de tous les documents ; les pages vides sont écartées."""
    vocabulary = build_vocabulary(documents)
    pages = []
    for doc in documents:
        stack: list = []
        previous_page = None
        for i in range(doc.page_count):
            original = doc.original_page(i + 1)
            if previous_page is not None and original != previous_page + 1:
                stack = []  # saut de pages dans l'extrait : le chemin de section n'est plus valable
            if not stack:
                stack = _chapter_from_header(doc.pdf[i])
            page = parse_page(doc, i, vocabulary, stack)
            previous_page = original
            if page.text.strip():
                pages.append(page)
    return pages


HEADER_CHAPTER = re.compile(r"(Chapter \d+:[^–\n]*|(?<![\d.])\d+\. [A-Z][^\n]*)")


def _chapter_from_header(page: pymupdf.Page) -> list:
    """Chapitre courant d'après le titre courant (en-tête) de la page, s'il le mentionne."""
    height = page.rect.height
    for b in page.get_text("blocks"):
        if b[3] <= HEADER_BAND * height:
            m = HEADER_CHAPTER.search(_clean_inline(b[4].replace("\n", " ")))
            if m:
                return [(1, m.group(1).strip(), True)]
    return []


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from config import DATA_DIR
    from src.loader import load_documents

    docs = load_documents(DATA_DIR)
    pages = parse_documents(docs)

    print("=== Caractères avant / après nettoyage ===")
    for doc in docs:
        doc_pages = [p for p in pages if p.file_name == doc.file_name]
        raw = sum(p.raw_chars for p in doc_pages)
        clean = sum(len(p.text) for p in doc_pages)
        print(f"- {doc.file_name} : {len(doc_pages)}/{doc.page_count} pages, "
              f"{raw} -> {clean} caractères ({clean / raw:.0%})")

    def show(kind, limit=None):
        items = [(p, x) for p in pages for x in p.removed.get(kind, [])]
        print(f"\n=== {kind} ({len(items)}) ===")
        for p, x in items[:limit]:
            print(f"  [{p.file_name[:30]} p.{p.original_page}] {x}")

    show("footnotes")
    show("hyphen_merged")
    show("hyphen_kept", 15)
    show("boilerplate")
    show("headers", 4)

    target = sys.argv[1] if len(sys.argv) > 1 else "unesco_ai_competency_teachers_extrait.pdf:22"
    name, num = target.rsplit(":", 1)
    for p in pages:
        if p.file_name == name and p.original_page == int(num):
            print(f"\n=== Page nettoyée : {name}, p. {p.original_page} du PDF original "
                  f"(page {p.extract_page} de l'extrait, numéro imprimé {p.printed_page}) ===\n")
            print(p.text)
