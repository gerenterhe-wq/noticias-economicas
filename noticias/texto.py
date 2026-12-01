"""Utilidades de normalización de texto y compilación de palabras clave."""

from __future__ import annotations

import html
import re
import unicodedata

_TAGS = re.compile(r"<[^>]+>")
_ESPACIOS = re.compile(r"\s+")
_TOKEN = re.compile(r"[a-z0-9]+")

STOPWORDS = {
    # en
    "the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "as", "at", "by",
    "with", "from", "is", "are", "be", "its", "it", "this", "that", "after", "over",
    "says", "say", "said", "new", "will", "has", "have", "amid", "into", "up", "down",
    # es
    "el", "la", "los", "las", "un", "una", "de", "del", "en", "y", "o", "por", "para",
    "con", "que", "se", "su", "sus", "al", "lo", "como", "mas", "tras", "sobre", "ante",
    # pt / fr / de / it (mínimo)
    "do", "da", "dos", "das", "em", "le", "les", "des", "et", "der", "die", "das", "und",
    "il", "di", "e",
}


def limpiar_html(texto: str | None) -> str:
    """Quita etiquetas HTML, decodifica entidades y compacta espacios."""
    if not texto:
        return ""
    texto = html.unescape(_TAGS.sub(" ", texto))
    return _ESPACIOS.sub(" ", texto).strip()


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar palabras clave en cualquier idioma."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    # Unificar apóstrofos y guiones tipográficos
    return texto.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")


def recortar(texto: str, maximo: int = 300) -> str:
    """Recorta en el último espacio antes de `maximo` caracteres."""
    if len(texto) <= maximo:
        return texto
    corte = texto[:maximo].rsplit(" ", 1)[0]
    return corte.rstrip(",.;:-") + "…"


def tokens(texto: str) -> set[str]:
    """Conjunto de palabras significativas (para detectar duplicados)."""
    return {t for t in _TOKEN.findall(normalizar(texto)) if t not in STOPWORDS and len(t) > 1}


def compilar_terminos(terminos: list[str]) -> list[tuple[str, re.Pattern]]:
    """Convierte la lista de palabras clave en expresiones regulares.

    - Coincidencia por palabra completa (límites no alfanuméricos).
    - Un `*` final indica prefijo: ``arancel*`` -> aranceles.
    """
    compilados = []
    for termino in terminos:
        t = normalizar(str(termino)).strip()
        if not t:
            continue
        prefijo = t.endswith("*")
        base = re.escape(t.rstrip("*"))
        cola = r"[a-z0-9]*" if prefijo else ""
        patron = re.compile(rf"(?<![a-z0-9]){base}{cola}(?![a-z0-9])")
        compilados.append((t, patron))
    return compilados
