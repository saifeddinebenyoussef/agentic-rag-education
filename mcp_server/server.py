"""Bonus MCP : serveur exposant l'outil SQL de l'agent, en lecture seule.

Outil exposé : sql_query(requete) — une requête SQLite SELECT sur la base des formations
des enseignants à l'IA (DONNÉES FICTIVES générées par script, data/ia_education.db).

Les verrous sont exactement ceux de l'agent : le serveur appelle la même fonction
agent.tools.sql_tool.run_readonly_query :
1. base ouverte en mode lecture seule (URI « mode=ro ») ;
2. « authorizer » SQLite : seule la lecture des 3 tables est autorisée ;
3. validation sqlglot : une seule instruction SELECT, tables connues, LIMIT <= 50 imposé ;
plus le délai maximal d'exécution (config.SQL_TIMEOUT).
Une requête refusée ou en erreur renvoie un résultat MCP marqué « isError » avec le message.

Le serveur n'utilise aucun LLM ni aucune clé API.

Lancement :
  python -m mcp_server.server                       # transport stdio (clients MCP de bureau)
  python -m mcp_server.server --http --port 8765    # transport Streamable HTTP (http://127.0.0.1:8765/mcp)
Test : python -m tests.test_mcp
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from mcp_types import ToolAnnotations  # noqa: E402

import config  # noqa: E402
from agent.tools.sql_tool import describe_database, format_table, run_readonly_query  # noqa: E402

SERVER_NAME = "ia-education-sql"


def build_server(db_path: Path = config.SQL_DB_PATH, max_rows: int = config.SQL_MAX_ROWS,
                 timeout: float = config.SQL_TIMEOUT) -> MCPServer:
    if not Path(db_path).exists():
        raise FileNotFoundError(f"Base SQL absente ({db_path}) : lancez « python -m sql.create_db ».")
    schema = describe_database(db_path, timeout)
    server = MCPServer(
        SERVER_NAME,
        title="Base SQL des formations des enseignants à l'IA (lecture seule)",
        instructions=("Base SQLite en lecture seule (données fictives générées par script). "
                      "Utiliser l'outil sql_query avec une seule requête SELECT.\n\n" + schema),
        version="1.0",
        log_level="WARNING",
    )

    @server.tool(
        name="sql_query",
        title="Requête SQL en lecture seule",
        description=("Exécute une seule requête SQLite SELECT (jointures, filtres, agrégations) sur la base des "
                     f"formations des enseignants à l'IA. Lecture seule ; {max_rows} lignes au plus.\n\n{schema}"),
        annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True,
                                    open_world_hint=False),
        structured_output=False,
    )
    def sql_query(requete: str) -> str:
        res = run_readonly_query(db_path, requete, max_rows, timeout)
        if res.error:
            raise ToolError(f"{res.error}\nRequête : {res.query}")
        if not res.rows:
            return f"Requête exécutée : {res.query}\nRésultat : 0 ligne. (Données fictives générées par script.)"
        note = (f"\n(Limite de {max_rows} lignes atteinte : il peut exister d'autres lignes.)"
                if res.truncated else "")
        return (f"Requête exécutée : {res.query}\nRésultat ({len(res.rows)} ligne(s), données fictives "
                f"générées par script) :\n{format_table(res.columns, res.rows)}{note}")

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--http", action="store_true", help="transport Streamable HTTP au lieu de stdio")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = build_server()
    if args.http:
        server.run(transport="streamable-http", host="127.0.0.1", port=args.port)
    else:
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
