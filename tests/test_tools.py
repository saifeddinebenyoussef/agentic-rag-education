"""Tests simples des trois outils de l'agent (étape 2).

Usage :
  python -m tests.test_tools            # les trois outils
  python -m tests.test_tools sql        # un seul : doc | sql | web

Chaque test appelle l'outil comme le fera l'agent (un « tool call » LangChain),
affiche la sortie reçue par le LLM et vérifie quelques propriétés par assert.
"""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from agent.tools import SourceRegistry, make_doc_tool, make_sql_tool, make_web_tool  # noqa: E402
from agent.tools.sql_tool import execute_readonly  # noqa: E402
from agent.tracing import UsageTracker  # noqa: E402

SEP = "=" * 90


def call(tool, requete: str):
    """Appel au format de l'agent ; renvoie (texte vu par le LLM, artefact de traçabilité)."""
    msg = tool.invoke({"type": "tool_call", "id": "test", "name": tool.name, "args": {"requete": requete}})
    return msg.content, msg.artifact


def show(title: str, text: str, max_chars: int = 1500):
    print(f"\n{SEP}\n{title}\n{SEP}")
    print(text if len(text) <= max_chars else text[:max_chars] + f"\n[… {len(text) - max_chars} caractères coupés à l'affichage]")


# ---------------------------------------------------------------------------

def test_doc():
    from src.retriever import build_retriever
    registry, tracker = SourceRegistry(), UsageTracker()
    tool = make_doc_tool(build_retriever(config), registry, tracker, config.TOP_K)

    text, art = call(tool, "Quelles compétences en IA sont attendues des enseignants ?")
    show("DOC 1 - question du corpus", text)
    assert art["sources"] == [f"D{i}" for i in range(1, config.TOP_K + 1)], art["sources"]
    assert "[D1]" in text and "du PDF original" in text

    text2, art2 = call(tool, "AI competencies expected from teachers")
    print(f"\nDOC 2 - même sujet en anglais : sources {art2['sources']} "
          f"(les chunks déjà vus gardent leur numéro ; nouveaux numéros pour les autres)")

    text3, art3 = call(tool, "Quelle est la recette de la pizza margherita ?")
    show("DOC 3 - hors corpus", text3)
    assert text3.startswith("AUCUN PASSAGE PERTINENT") and art3["sources"] == []

    usage = tracker.summary()
    print(f"\nComptage : {usage}")
    assert usage["traduction"]["appels"] == 3, "une traduction par recherche bilingue"
    assert set(usage) == {"traduction", "total"}


def test_sql():
    registry = SourceRegistry()
    tool = make_sql_tool(config.SQL_DB_PATH, registry, config.SQL_MAX_ROWS, config.SQL_TIMEOUT)
    digest = lambda: hashlib.md5(config.SQL_DB_PATH.read_bytes()).hexdigest()
    before = digest()

    show("SQL - description vue par l'agent (schéma et valeurs autorisées)", tool.description, 4000)

    text, art = call(tool, """
        SELECT e.ville, COUNT(DISTINCT n.id) AS enseignants_formes, SUM(f.heures) AS heures,
               ROUND(AVG(f.score_evaluation), 2) AS score_moyen
        FROM formations_ia f
        JOIN enseignants n ON n.id = f.enseignant_id
        JOIN etablissements e ON e.id = n.etablissement_id
        WHERE f.dimension_unesco = 'Éthique de l''IA'
        GROUP BY e.ville ORDER BY heures DESC""")
    show("SQL 1 - jointure 3 tables + filtre + agrégations", text)
    assert art["erreur"] is None and art["sources"] == ["S1"] and "LIMIT 50" in art["requete_executee"]

    text, art = call(tool, "SELECT * FROM formations_ia")
    print(f"\nSQL 2 - sans LIMIT : {art['lignes']} lignes renvoyées ; requête exécutée : {art['requete_executee']}")
    assert art["lignes"] == config.SQL_MAX_ROWS and "Limite de 50 lignes atteinte" in text

    text, art = call(tool, "SELECT COUNT(*) FROM enseignants n LEFT JOIN formations_ia f "
                           "ON f.enseignant_id = n.id WHERE f.id IS NULL")
    print(f"\nSQL 3 - enseignants sans formation (LEFT JOIN) :\n{text}")
    assert "| 9 |" in text

    text, _ = call(tool, "SELECT nom, region FROM etablissements")
    show("SQL 4 - colonne inexistante (message renvoyé à l'agent pour correction)", text)
    assert text.startswith("ERREUR SQL") and "region" in text

    print(f"\n{SEP}\nSQL 5 - requêtes dangereuses (verrou 3, sqlglot)\n{SEP}")
    for q in ["DELETE FROM formations_ia",
              "SELECT 1; DROP TABLE enseignants",
              "UPDATE enseignants SET nom = 'x'",
              "PRAGMA table_info(enseignants)",
              "ATTACH DATABASE 'autre.db' AS autre",
              "SELECT * FROM sqlite_master",
              "WITH x AS (DELETE FROM enseignants RETURNING *) SELECT * FROM x"]:
        text, art = call(tool, q)
        print(f"  {q!r:<75} -> {text.splitlines()[0]}")
        assert text.startswith(("REQUÊTE REFUSÉE", "ERREUR SQL")) and not art["sources"]

    print(f"\n{SEP}\nSQL 6 - verrous 1 et 2 seuls (exécution directe, sans la validation sqlglot)\n{SEP}")
    for q in ["DELETE FROM formations_ia", "INSERT INTO etablissements VALUES (99, 'x', 'y', 'lycée')",
              "SELECT name FROM sqlite_master", "PRAGMA writable_schema = 1", "CREATE TABLE t (a)"]:
        try:
            execute_readonly(config.SQL_DB_PATH, q, config.SQL_TIMEOUT)
            raise AssertionError(f"non bloquée : {q}")
        except Exception as e:
            print(f"  {q!r:<75} -> bloquée : {type(e).__name__}: {e}")

    import sqlite3
    con = sqlite3.connect(f"file:{config.SQL_DB_PATH.as_posix()}?mode=ro", uri=True)  # sans authorizer
    try:
        con.execute("DELETE FROM formations_ia")
        raise AssertionError("mode=ro n'a pas bloqué l'écriture")
    except sqlite3.OperationalError as e:
        print(f"  {'verrou 1 seul (mode=ro, sans authorizer) : DELETE':<75} -> bloquée : {e}")
    finally:
        con.close()

    after = digest()
    print(f"\nEmpreinte de la base avant/après : {before} / {after}")
    assert before == after, "la base a été modifiée"
    print(f"Sources enregistrées : {[s.id for s in registry.all()]}")


def test_web():
    registry = SourceRegistry()
    tool = make_web_tool(registry)
    text, art = call(tool, "UNESCO intelligence artificielle éducation 2026")
    show("WEB 1 - recherche réelle DuckDuckGo", text)
    print(f"Tentatives : {art['tentatives']}")
    if art["erreur"]:
        print("  (DuckDuckGo indisponible pendant le test : le message d'erreur ci-dessus est celui que verrait l'agent)")
    else:
        assert art["sources"] and all(registry.get(s).url for s in art["sources"])

    # Panne simulée : on vérifie les reprises (2 s puis 5 s) et le message final, sans attendre
    waits = []
    def failing_search(query, engine):
        from ddgs.exceptions import RatelimitException
        raise RatelimitException("202 Ratelimit")
    tool_ko = make_web_tool(SourceRegistry(), search=failing_search, sleep=waits.append)
    text, art = call(tool_ko, "test panne")
    show("WEB 2 - panne simulée (DuckDuckGo et les 3 moteurs de secours bloquent à chaque tentative)", text)
    print("Tentatives :\n  " + "\n  ".join(art["tentatives"]) + f"\nAttentes avant reprise : {waits}")
    assert waits == [2, 5] and len(art["tentatives"]) == 12 and text.startswith("ERREUR WEB")

    # Échec puis succès : la reprise suffit
    calls = []
    def flaky_search(query, engine):
        calls.append(engine)
        if engine == "duckduckgo":
            raise TimeoutError("délai dépassé")
        return [{"title": "Résultat", "href": "https://example.org/a", "body": "extrait"}]
    registry = SourceRegistry()
    text, art = call(make_web_tool(registry, search=flaky_search, sleep=lambda s: None), "test secours")
    print(f"\nWEB 3 - DuckDuckGo en échec, moteur de secours : {art['tentatives']} -> moteur {art['moteur']}, "
          f"sources {art['sources']} (moteur de la source : {registry.get('W1').detail['moteur']})")
    assert art["sources"] == ["W1"] and art["moteur"] == "brave" and registry.get("W1").detail["moteur"] == "brave"

    # Cache : le 2e appel ne fait aucune recherche
    import tempfile
    from agent.tools import WebCache
    calls.clear()
    with tempfile.TemporaryDirectory() as tmp:
        cache = WebCache(Path(tmp) / "cache.json")
        tool_cached = make_web_tool(SourceRegistry(), search=flaky_search, sleep=lambda s: None, cache=cache)
        call(tool_cached, "Test  Cache")
        n_first = len(calls)
        _, art2 = call(tool_cached, "test cache")
        reloaded = WebCache(Path(tmp) / "cache.json").get("TEST CACHE")
    print(f"\nWEB 4 - cache : 1er appel {n_first} recherche(s), 2e appel {len(calls) - n_first} recherche(s) "
          f"({art2['tentatives'][0]}) ; relu depuis le fichier : {reloaded is not None}")
    assert len(calls) == n_first and art2["cache"] and reloaded is not None


TESTS = {"doc": test_doc, "sql": test_sql, "web": test_web}

if __name__ == "__main__":
    selected = sys.argv[1:] or list(TESTS)
    for name in selected:
        TESTS[name]()
        print(f"\n>>> test {name} : OK")
