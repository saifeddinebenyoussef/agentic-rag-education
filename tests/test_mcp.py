"""Test du serveur MCP (bonus), sans aucun appel au LLM.

Un client MCP lance le serveur en sous-processus (transport stdio, comme un client de bureau),
liste ses outils, puis appelle directement sql_query :
- une requête valide (jointure sur 3 tables + agrégation) ;
- des requêtes qui doivent être refusées (écriture, plusieurs instructions, PRAGMA, sqlite_master) ;
- une requête erronée (colonne inexistante).
La base est comparée avant/après (empreinte identique attendue).

Usage : python -m tests.test_mcp
"""

import asyncio
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from mcp import Client, StdioServerParameters  # noqa: E402

SEP = "=" * 90
VALID = """SELECT e.type, COUNT(f.id) AS formations, SUM(f.heures) AS heures
FROM formations_ia f JOIN enseignants n ON n.id = f.enseignant_id
JOIN etablissements e ON e.id = n.etablissement_id
GROUP BY e.type ORDER BY heures DESC"""
REFUSED = ["DELETE FROM formations_ia",
           "SELECT 1; DROP TABLE enseignants",
           "INSERT INTO etablissements VALUES (99, 'x', 'Tunis', 'lycée')",
           "PRAGMA table_info(enseignants)",
           "SELECT name FROM sqlite_master"]


def text_of(result) -> str:
    return "\n".join(getattr(block, "text", "") for block in result.content)


async def main() -> int:
    digest = lambda: hashlib.md5(config.SQL_DB_PATH.read_bytes()).hexdigest()
    before, errors = digest(), 0
    params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"], cwd=str(ROOT),
                                   env={"PYTHONIOENCODING": "utf-8"})
    async with Client(params) as client:
        tools = (await client.list_tools()).tools
        print(f"{SEP}\nOutils exposés par le serveur MCP\n{SEP}")
        for t in tools:
            a = t.annotations
            print(f"- {t.name} : {t.title} | lecture seule : {a.read_only_hint}, destructif : {a.destructive_hint}")
        errors += [t.name for t in tools] != ["sql_query"]

        r = await client.call_tool("sql_query", {"requete": VALID})
        print(f"\n{SEP}\nRequête valide (jointure 3 tables + agrégation) → is_error = {r.is_error}\n{SEP}\n{text_of(r)}")
        errors += r.is_error or "LIMIT 50" not in text_of(r)

        print(f"\n{SEP}\nRequêtes refusées\n{SEP}")
        for q in REFUSED:
            r = await client.call_tool("sql_query", {"requete": q})
            first = text_of(r).splitlines()[0]
            print(f"  {q!r:<66} → is_error = {r.is_error} | {first}")
            errors += not (r.is_error and "REFUSÉE" in first)

        r = await client.call_tool("sql_query", {"requete": "SELECT nom, region FROM etablissements"})
        print(f"\nColonne inexistante → is_error = {r.is_error} | {text_of(r).splitlines()[0]}")
        errors += not r.is_error

    after = digest()
    print(f"\nEmpreinte de la base avant/après : {before} / {after}")
    errors += before != after
    print("\nTEST MCP : " + ("OK" if not errors else f"{errors} ÉCART(S)"))
    return errors


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
