"""Outils de l'agent : documents (retriever existant), SQL en lecture seule, recherche web."""

# Imports paresseux : importer agent.tools.sql_tool (serveur MCP) ne charge pas le modèle
# d'embedding de l'outil Documents (~30 s).
from agent.tools.sources import Source, SourceRegistry

_LAZY = {"make_doc_tool": "agent.tools.doc_tool", "make_sql_tool": "agent.tools.sql_tool",
         "make_web_tool": "agent.tools.web_tool", "WebCache": "agent.tools.web_tool"}


def __getattr__(name):
    if name in _LAZY:
        import importlib
        return getattr(importlib.import_module(_LAZY[name]), name)
    raise AttributeError(f"module 'agent.tools' has no attribute {name!r}")

ALL_SOURCES = ("doc", "sql", "web")


def build_tools(cfg, base_retriever, registry: SourceRegistry, tracker, bilingual: bool = True,
                injection_filter=None, enabled=ALL_SOURCES, web_cache=None) -> list:
    """Outils des sources activées, avec les réglages de config.py
    (mêmes réglages que le RAG classique pour les documents)."""
    from agent.tools.doc_tool import make_doc_tool
    from agent.tools.sql_tool import make_sql_tool
    from agent.tools.web_tool import make_web_tool

    tools = []
    if "doc" in enabled:
        tools.append(make_doc_tool(base_retriever, registry, tracker, cfg.TOP_K, bilingual))
    if "sql" in enabled:
        tools.append(make_sql_tool(cfg.SQL_DB_PATH, registry, cfg.SQL_MAX_ROWS, cfg.SQL_TIMEOUT))
    if "web" in enabled:
        tools.append(make_web_tool(registry, injection_filter=injection_filter, cache=web_cache,
                                   sleep=lambda s: tracker.sleep("web", s, "reprise recherche web"),
                                   fallback_engines=tuple(cfg.WEB_FALLBACK_ENGINES)))
    return tools


__all__ = ["ALL_SOURCES", "build_tools", "make_doc_tool", "make_sql_tool", "make_web_tool", "Source",
           "SourceRegistry", "WebCache"]
