"""Outil SQL : requêtes générées par l'agent sur la base des formations (lecture seule).

L'agent écrit lui-même la requête SQL à partir de la question en langage naturel :
la description de l'outil lui donne le schéma et les valeurs exactes autorisées
(lues dans la base au démarrage, donc toujours à jour).

Trois verrous indépendants garantissent la lecture seule :
1. la base est ouverte en mode lecture seule (URI « mode=ro ») ;
2. un « authorizer » SQLite refuse toute action autre que lire les 3 tables
   (écriture, PRAGMA, ATTACH, lecture de sqlite_master… sont refusés par SQLite lui-même) ;
3. avant exécution, sqlglot vérifie qu'il y a une seule instruction, de type SELECT,
   n'utilisant que les 3 tables, et impose un LIMIT d'au plus 50 lignes.
Une requête trop longue est interrompue (délai config.SQL_TIMEOUT).

En cas d'erreur, le message est renvoyé à l'agent pour qu'il corrige sa requête.
Les fonctions validate_select et run_readonly_query sont réutilisées par le serveur MCP.

DONNÉES FICTIVES GÉNÉRÉES PAR SCRIPT (sql/seed.py).

Test : python -m tests.test_tools sql
"""

import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

import sqlglot
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field
from sqlglot import exp

from agent.tools.sources import SourceRegistry

TABLES = ("etablissements", "enseignants", "formations_ia")
FORBIDDEN_NODES = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter,
                   exp.Command, exp.Pragma, exp.Attach, exp.Detach, exp.Transaction)
ALLOWED_ACTIONS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
                   getattr(sqlite3, "SQLITE_RECURSIVE", 33)}


class SQLRefused(Exception):
    """Requête refusée avant exécution (pas une lecture, plusieurs instructions, table inconnue…)."""


@dataclass
class SqlResult:
    query: str                                  # requête réellement exécutée (LIMIT imposé)
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    limit: int = 0
    error: str | None = None
    elapsed: float = 0.0

    @property
    def truncated(self) -> bool:
        return self.limit > 0 and len(self.rows) >= self.limit


# ---------------------------------------------------------------------------
# Verrou 3 : validation de la requête (sqlglot)
# ---------------------------------------------------------------------------

def validate_select(sql: str, max_rows: int) -> str:
    """Renvoie la requête normalisée avec LIMIT <= max_rows, ou lève SQLRefused."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="sqlite") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise SQLRefused(f"syntaxe SQL invalide ({str(e).splitlines()[0]})") from e
    if len(statements) != 1:
        raise SQLRefused("une seule instruction SQL est autorisée")
    root = statements[0]
    if not isinstance(root, exp.Query) or root.find(*FORBIDDEN_NODES):
        raise SQLRefused("seules les requêtes de lecture (SELECT) sont autorisées")

    cte_names = {cte.alias_or_name.lower() for cte in root.find_all(exp.CTE)}
    unknown = {t.name for t in root.find_all(exp.Table)
               if t.name and t.name.lower() not in TABLES and t.name.lower() not in cte_names}
    if unknown:
        raise SQLRefused(f"table(s) inconnue(s) : {', '.join(sorted(unknown))} "
                         f"(tables disponibles : {', '.join(TABLES)})")

    limit = root.args.get("limit")
    value = limit.expression if limit is not None else None
    if not (isinstance(value, exp.Literal) and value.is_int and int(value.this) <= max_rows):
        root = root.limit(max_rows)
    return root.sql(dialect="sqlite")


# ---------------------------------------------------------------------------
# Verrous 1 et 2 : connexion en lecture seule + authorizer
# ---------------------------------------------------------------------------

def _authorizer(action, arg1, arg2, dbname, source):
    if action not in ALLOWED_ACTIONS:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_READ and (arg1 or "").lower() not in TABLES:
        return sqlite3.SQLITE_DENY          # ex. sqlite_master
    if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() == "load_extension":
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def connect_readonly(db_path: Path, timeout: float) -> sqlite3.Connection:
    if not Path(db_path).exists():
        raise FileNotFoundError(f"Base SQL absente ({db_path}) : lancez « python -m sql.create_db ».")
    con = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True, check_same_thread=False)
    deadline = time.monotonic() + timeout
    con.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
    con.set_authorizer(_authorizer)
    return con


def execute_readonly(db_path: Path, sql: str, timeout: float) -> tuple[list[str], list[tuple]]:
    """Exécute `sql` tel quel derrière les verrous 1 et 2 (sans validation sqlglot)."""
    con = connect_readonly(db_path, timeout)
    try:
        cur = con.execute(sql)
        return [d[0] for d in cur.description or []], cur.fetchall()
    finally:
        con.close()


def run_readonly_query(db_path: Path, sql: str, max_rows: int, timeout: float) -> SqlResult:
    """Les trois verrous, puis exécution. Les erreurs sont rendues dans SqlResult.error."""
    t0 = time.perf_counter()
    try:
        query = validate_select(sql, max_rows)
    except SQLRefused as e:
        return SqlResult(sql.strip(), error=f"REQUÊTE REFUSÉE : {e}.", elapsed=time.perf_counter() - t0)
    try:
        columns, rows = execute_readonly(db_path, query, timeout)
    except sqlite3.DatabaseError as e:
        msg = str(e)
        if "not authorized" in msg:
            msg = "REQUÊTE REFUSÉE : action non autorisée (base en lecture seule)."
        elif "interrupted" in msg:
            msg = f"ERREUR SQL : requête interrompue (plus de {timeout} s). Simplifie-la."
        else:
            msg = f"ERREUR SQL : {msg}."
        return SqlResult(query, limit=max_rows, error=msg, elapsed=time.perf_counter() - t0)
    return SqlResult(query, columns, rows, max_rows, elapsed=time.perf_counter() - t0)


def format_table(columns: list[str], rows: list[tuple]) -> str:
    cell = lambda v: "NULL" if v is None else str(v).replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Description de l'outil : schéma et valeurs autorisées, lues dans la base
# ---------------------------------------------------------------------------

def describe_database(db_path: Path, timeout: float) -> str:
    distinct = lambda col, table: [r[0] for r in execute_readonly(
        db_path, f"SELECT DISTINCT {col} FROM {table} ORDER BY {col}", timeout)[1]]
    (first, last), = execute_readonly(db_path, "SELECT MIN(date_formation), MAX(date_formation) "
                                               "FROM formations_ia", timeout)[1]
    quote = lambda values: ", ".join("'" + str(v).replace("'", "''") + "'" for v in values)  # littéraux SQL
    return f"""Base SQLite (DONNÉES FICTIVES générées par script) sur les formations des enseignants à l'IA en Tunisie.
Tables :
- etablissements(id INTEGER PK, nom TEXT, ville TEXT, type TEXT)
- enseignants(id INTEGER PK, prenom TEXT, nom TEXT, discipline TEXT, annees_experience INTEGER, etablissement_id INTEGER -> etablissements.id)
- formations_ia(id INTEGER PK, enseignant_id INTEGER -> enseignants.id, intitule TEXT, dimension_unesco TEXT, niveau TEXT, date_formation TEXT 'AAAA-MM-JJ', heures INTEGER, score_evaluation REAL sur 20, NULL = non évaluée)
Valeurs exactes, écrites comme des littéraux SQL (en SQL, une apostrophe se double : 'Éthique de l''IA' ; jamais \\') :
- etablissements.type : {quote(distinct('type', 'etablissements'))}
- etablissements.ville : {quote(distinct('ville', 'etablissements'))}
- enseignants.discipline : {quote(distinct('discipline', 'enseignants'))}
- formations_ia.dimension_unesco (5 dimensions du référentiel UNESCO des enseignants) : {quote(distinct('dimension_unesco', 'formations_ia'))}
- formations_ia.niveau (Acquire, Deepen, Create) : {quote(distinct('niveau', 'formations_ia'))}
- formations_ia.date_formation : du {first} au {last} (année : strftime('%Y', date_formation))
Certains enseignants n'ont suivi aucune formation (LEFT JOIN pour les compter)."""


class SqlInput(BaseModel):
    requete: str = Field(description="Une seule requête SQLite SELECT (jointures, filtres, GROUP BY, "
                                     "agrégations autorisés). Lecture seule, 50 lignes au plus.")


def make_sql_tool(db_path: Path, registry: SourceRegistry, max_rows: int, timeout: float) -> StructuredTool:
    description = (
        "Interroge en SQL (lecture seule) la base des formations des enseignants à l'IA : chiffres, "
        "comptages, moyennes, classements par ville, établissement, discipline, dimension UNESCO ou niveau. "
        "Écris toi-même une requête SQLite SELECT à partir de la question. Le résultat est cité [S1], [S2]… "
        "En cas d'erreur, corrige la requête d'après le message et réessaie.\n\n"
        + describe_database(db_path, timeout)
    )

    def sql_query(requete: str) -> tuple[str, dict]:
        res = run_readonly_query(db_path, requete, max_rows, timeout)
        artifact = {"tool": "sql", "requete_proposee": requete, "requete_executee": res.query,
                    "erreur": res.error, "lignes": len(res.rows), "sources": []}
        if res.error:
            return (f"{res.error}\nRequête : {res.query}\nCorrige la requête et réessaie "
                    f"(vérifie tables, colonnes et valeurs exactes dans la description de l'outil)."), artifact

        src = registry.add("sql", res.query, "Base SQL des formations IA des enseignants (données fictives)",
                           query=res.query, columns=res.columns, rows=[list(r) for r in res.rows])
        artifact["sources"].append(src.id)
        if not res.rows:
            return f"[{src.id}] Requête exécutée : {res.query}\nRésultat : 0 ligne (aucune donnée ne correspond).", artifact
        note = (f"\n(Limite de {max_rows} lignes atteinte : il peut exister d'autres lignes ; "
                f"utilise une agrégation ou un filtre.)") if res.truncated else ""
        return (f"[{src.id}] Requête exécutée : {res.query}\nRésultat ({len(res.rows)} ligne(s)) :\n"
                f"{format_table(res.columns, res.rows)}{note}"), artifact

    return StructuredTool.from_function(
        func=sql_query, name="sql_query", description=description,
        args_schema=SqlInput, response_format="content_and_artifact",
    )
