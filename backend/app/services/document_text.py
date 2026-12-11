import re
import subprocess
from bisect import bisect_left
from pathlib import Path
from typing import NamedTuple

SUPPORTED_SUFFIXES = {".txt", ".md", ".pdf"}
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_TEXT_CHARACTERS = 500_000
CHUNK_SIZE = 1_000
CHUNK_OVERLAP = 150


class DocumentExtractionError(ValueError):
    pass


class TextChunk(NamedTuple):
    locator: str
    content: str


def _extract_text(path: Path) -> str:
    if path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise DocumentExtractionError("Formats acceptés : TXT, Markdown (.md) et PDF textuels.")
    try:
        if not path.is_file():
            raise DocumentExtractionError("Le fichier indiqué est inaccessible.")
        if path.stat().st_size > MAX_FILE_BYTES:
            raise DocumentExtractionError("Le document dépasse la limite de 20 Mio.")
        if path.suffix.lower() != ".pdf":
            return path.read_text(encoding="utf-8-sig")

        result = subprocess.run(
            ["pdftotext", "-enc", "UTF-8", str(path.resolve()), "-"],
            capture_output=True, check=True, timeout=30, encoding="utf-8",
        )
        return result.stdout
    except FileNotFoundError as error:
        raise DocumentExtractionError("Le fichier ou l’exécutable pdftotext est indisponible.") from error
    except (OSError, UnicodeError, subprocess.SubprocessError) as error:
        raise DocumentExtractionError("Impossible d’extraire le texte du document.") from error


def _chunk_spans(text: str):
    start = 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            minimum_end = start + CHUNK_SIZE // 2
            boundary = max(text.rfind("\n", minimum_end, end), text.rfind(" ", minimum_end, end))
            if boundary != -1:
                end = boundary + 1

        content = text[start:end]
        trimmed = content.strip()
        if trimmed:
            first = start + len(content) - len(content.lstrip())
            yield first, first + len(trimmed) - 1, trimmed
        if end == len(text):
            break
        start = end - CHUNK_OVERLAP


def extract_chunks(path: Path) -> list[TextChunk]:
    text = _extract_text(path)
    if len(text) > MAX_TEXT_CHARACTERS or "\x00" in text:
        raise DocumentExtractionError("Le texte extrait est trop volumineux ou contient des données binaires.")

    chunks = []
    if path.suffix.lower() == ".pdf":
        for page, page_text in enumerate(text.split("\f"), start=1):
            chunks.extend(TextChunk(f"page {page}", content) for _, _, content in _chunk_spans(page_text))
    else:
        newlines = [match.start() for match in re.finditer("\n", text)]
        for start, end, content in _chunk_spans(text):
            first = bisect_left(newlines, start) + 1
            last = bisect_left(newlines, end) + 1
            locator = f"ligne {first}" if first == last else f"lignes {first}–{last}"
            chunks.append(TextChunk(locator, content))

    if not chunks:
        raise DocumentExtractionError("Aucun texte extractible. Les PDF numérisés nécessitent une couche de texte.")
    return chunks
