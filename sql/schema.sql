-- Schéma de la base « formations des enseignants à l'IA »
-- DONNÉES FICTIVES GÉNÉRÉES PAR SCRIPT (sql/seed.py, graine fixe) : établissements,
-- enseignants et formations sont inventés ; seules les villes sont réelles.
--
-- Les dimensions et les niveaux reprennent le « AI competency framework for teachers »
-- de l'UNESCO (2024), présent dans le corpus documentaire :
--   5 dimensions et 3 niveaux de progression (Acquire, Deepen, Create).
--
-- Création : python -m sql.create_db

PRAGMA foreign_keys = ON;

CREATE TABLE etablissements (
    id      INTEGER PRIMARY KEY,
    nom     TEXT    NOT NULL UNIQUE,
    ville   TEXT    NOT NULL,
    type    TEXT    NOT NULL CHECK (type IN ('école primaire', 'collège', 'lycée', 'université'))
);

CREATE TABLE enseignants (
    id                 INTEGER PRIMARY KEY,
    prenom             TEXT    NOT NULL,
    nom                TEXT    NOT NULL,
    discipline         TEXT    NOT NULL,
    annees_experience  INTEGER NOT NULL CHECK (annees_experience BETWEEN 0 AND 45),
    etablissement_id   INTEGER NOT NULL REFERENCES etablissements(id)
);

CREATE TABLE formations_ia (
    id                INTEGER PRIMARY KEY,
    enseignant_id     INTEGER NOT NULL REFERENCES enseignants(id),
    intitule          TEXT    NOT NULL,
    dimension_unesco  TEXT    NOT NULL CHECK (dimension_unesco IN (
                          'Approche centrée sur l''humain',
                          'Éthique de l''IA',
                          'Fondements et applications de l''IA',
                          'Pédagogie de l''IA',
                          'IA pour le développement professionnel')),
    niveau            TEXT    NOT NULL CHECK (niveau IN ('Acquérir', 'Approfondir', 'Créer')),
    date_formation    TEXT    NOT NULL CHECK (date_formation GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    heures            INTEGER NOT NULL CHECK (heures > 0),
    score_evaluation  REAL    CHECK (score_evaluation IS NULL OR score_evaluation BETWEEN 0 AND 20)
    -- score sur 20 ; NULL = formation non évaluée
);

CREATE INDEX idx_enseignants_etablissement ON enseignants(etablissement_id);
CREATE INDEX idx_formations_enseignant     ON formations_ia(enseignant_id);
CREATE INDEX idx_formations_dimension      ON formations_ia(dimension_unesco);
