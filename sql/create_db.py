"""Crée et alimente la base SQLite data/ia_education.db.

DONNÉES FICTIVES GÉNÉRÉES PAR SCRIPT (voir sql/seed.py).
La base est reconstruite entièrement à chaque lancement (graine fixe : résultat identique).

Usage : python -m sql.create_db
"""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402
from sql.seed import generate  # noqa: E402

SCHEMA = Path(__file__).with_name("schema.sql")

CHECKS = {
    "Formations par dimension UNESCO": """
        SELECT dimension_unesco, COUNT(*) AS formations, SUM(heures) AS heures
        FROM formations_ia GROUP BY dimension_unesco ORDER BY formations DESC""",
    "Heures de formation par ville (3 tables)": """
        SELECT e.ville, COUNT(DISTINCT n.id) AS enseignants_formes, SUM(f.heures) AS heures
        FROM formations_ia f
        JOIN enseignants n ON n.id = f.enseignant_id
        JOIN etablissements e ON e.id = n.etablissement_id
        GROUP BY e.ville ORDER BY heures DESC""",
    "Formations par niveau": """
        SELECT niveau, COUNT(*), ROUND(AVG(score_evaluation), 2) AS score_moyen,
               SUM(score_evaluation IS NULL) AS non_evaluees
        FROM formations_ia GROUP BY niveau""",
    "Enseignants sans formation": """
        SELECT COUNT(*) FROM enseignants n
        LEFT JOIN formations_ia f ON f.enseignant_id = n.id WHERE f.id IS NULL""",
    "Niveaux hors ordre (doit être 0)": """
        SELECT COUNT(*) FROM formations_ia a JOIN formations_ia b
          ON a.enseignant_id = b.enseignant_id AND a.dimension_unesco = b.dimension_unesco
        WHERE a.niveau = 'Acquérir' AND b.niveau IN ('Approfondir', 'Créer')
          AND b.date_formation < a.date_formation""",
}


def build(db_path: Path, seed: int) -> dict[str, int]:
    tmp = db_path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    data = generate(seed)
    with sqlite3.connect(tmp) as con:
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript(SCHEMA.read_text(encoding="utf-8"))
        for table, rows in data.items():
            placeholders = ", ".join("?" * len(rows[0]))
            con.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)
        if con.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("Clés étrangères incohérentes")
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("Base corrompue")
    con.close()
    tmp.replace(db_path)  # remplace l'ancienne base seulement si tout s'est bien passé
    return {table: len(rows) for table, rows in data.items()}


def main():
    counts = build(config.SQL_DB_PATH, config.SQL_SEED)
    print(f"Base créée : {config.SQL_DB_PATH}  (données fictives, graine {config.SQL_SEED})")
    for table, n in counts.items():
        print(f"  {table:<15} {n:>4} lignes")
    with sqlite3.connect(f"file:{config.SQL_DB_PATH.as_posix()}?mode=ro", uri=True) as con:
        for title, query in CHECKS.items():
            print(f"\n{title}")
            for row in con.execute(query):
                print("  ", " | ".join(str(v) for v in row))
    con.close()


if __name__ == "__main__":
    main()
