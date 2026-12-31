"""Génération des données de la base SQL.

DONNÉES FICTIVES GÉNÉRÉES PAR SCRIPT : les établissements, les enseignants et leurs
formations sont inventés (seules les villes sont réelles). La graine est fixe
(config.SQL_SEED) : la base est identique à chaque génération.

Règles de cohérence appliquées :
- chaque établissement a au moins 2 enseignants, et la discipline dépend du type
  d'établissement (pas de philosophie en primaire, par exemple) ;
- quelques enseignants n'ont suivi aucune formation (utile pour les jointures externes) ;
- pour un enseignant et une dimension, les niveaux se suivent dans l'ordre
  Acquérir → Approfondir → Créer, à des dates croissantes ;
- la durée dépend du niveau, et ~8 % des formations ne sont pas évaluées (score NULL) ;
- les dimensions ne sont pas couvertes de la même façon (certaines le sont nettement
  moins), pour que les questions d'agrégation aient une réponse non triviale.
"""

import random
from datetime import date, timedelta

N_TEACHERS = 60
N_TRAININGS = 200
N_UNTRAINED = 6                    # enseignants sans aucune formation
PERIOD = (date(2024, 9, 2), date(2026, 6, 30))   # deux années scolaires

ESTABLISHMENTS = [  # (nom fictif, ville, type)
    ("Lycée Horizon de Tunis", "Tunis", "lycée"),
    ("Collège Al Amal de Tunis", "Tunis", "collège"),
    ("Institut supérieur des sciences de l'éducation de Tunis", "Tunis", "université"),
    ("École primaire Les Jasmins", "Ariana", "école primaire"),
    ("Lycée des Oliviers de Sfax", "Sfax", "lycée"),
    ("Collège Ennour de Sfax", "Sfax", "collège"),
    ("Faculté des technologies éducatives de Sfax", "Sfax", "université"),
    ("Lycée de la Corniche de Sousse", "Sousse", "lycée"),
    ("École primaire El Wafa", "Sousse", "école primaire"),
    ("Lycée de l'Oasis de Gabès", "Gabès", "lycée"),
    ("Collège Les Palmiers de Gabès", "Gabès", "collège"),
    ("Lycée du Vieux Port de Bizerte", "Bizerte", "lycée"),
    ("Collège Ennakhil de Kairouan", "Kairouan", "collège"),
    ("Lycée Al Bahr de Monastir", "Monastir", "lycée"),
    ("École primaire Les Orangers", "Nabeul", "école primaire"),
]

DISCIPLINES = {
    "école primaire": ["Enseignement général", "Enseignement général", "Français", "Arabe", "Anglais"],
    "collège": ["Mathématiques", "Informatique", "Physique-chimie", "SVT", "Français", "Arabe",
                "Anglais", "Histoire-géographie", "Technologie"],
    "lycée": ["Mathématiques", "Informatique", "Physique-chimie", "SVT", "Français", "Arabe",
              "Anglais", "Histoire-géographie", "Philosophie", "Économie-gestion"],
    "université": ["Informatique", "Sciences de l'éducation", "Mathématiques", "Didactique des langues"],
}
TYPE_WEIGHT = {"école primaire": 1, "collège": 2, "lycée": 3, "université": 3}  # postes supplémentaires

FIRST_NAMES = ["Amira", "Mohamed", "Sarra", "Youssef", "Ines", "Ahmed", "Rania", "Karim", "Salma",
               "Hamza", "Nour", "Bilel", "Meriem", "Walid", "Yasmine", "Aymen", "Hela", "Mehdi",
               "Olfa", "Sami", "Leila", "Anis", "Fatma", "Skander", "Emna", "Nizar", "Asma", "Hichem"]
LAST_NAMES = ["Ben Salah", "Trabelsi", "Gharbi", "Jlassi", "Mansouri", "Hammami", "Bouazizi",
              "Chaabane", "Ferchichi", "Khelifi", "Ayari", "Sassi", "Mejri", "Dridi", "Baccouche",
              "Zouari", "Karray", "Masmoudi", "Ben Amor", "Hadded", "Belhadj", "Rezgui", "Saidi", "Nasri"]

# Dimensions du référentiel UNESCO des enseignants, avec leur poids (couverture inégale)
DIMENSIONS = {
    "Fondements et applications de l'IA": 0.32,
    "Pédagogie de l'IA": 0.26,
    "Éthique de l'IA": 0.18,
    "Approche centrée sur l'humain": 0.14,
    "IA pour le développement professionnel": 0.10,
}
LEVELS = ["Acquérir", "Approfondir", "Créer"]
HOURS = {"Acquérir": (6, 12), "Approfondir": (12, 24), "Créer": (18, 30)}  # multiples de 3

TITLES = {
    ("Fondements et applications de l'IA", "Acquérir"): "Comprendre l'IA et l'apprentissage automatique",
    ("Fondements et applications de l'IA", "Approfondir"): "Utiliser les outils d'IA générative en classe",
    ("Fondements et applications de l'IA", "Créer"): "Concevoir des applications d'IA simples",
    ("Pédagogie de l'IA", "Acquérir"): "Intégrer l'IA dans la préparation des cours",
    ("Pédagogie de l'IA", "Approfondir"): "Scénarios pédagogiques avec l'IA",
    ("Pédagogie de l'IA", "Créer"): "Innover en pédagogie grâce à l'IA",
    ("Éthique de l'IA", "Acquérir"): "Principes éthiques de l'IA à l'école",
    ("Éthique de l'IA", "Approfondir"): "Données personnelles, biais et usage responsable de l'IA",
    ("Éthique de l'IA", "Créer"): "Élaborer une charte d'usage de l'IA pour l'établissement",
    ("Approche centrée sur l'humain", "Acquérir"): "L'humain au centre : l'agentivité face à l'IA",
    ("Approche centrée sur l'humain", "Approfondir"): "Responsabilité humaine dans les usages de l'IA",
    ("Approche centrée sur l'humain", "Créer"): "Construire une culture critique de l'IA",
    ("IA pour le développement professionnel", "Acquérir"): "L'IA pour se former tout au long de la carrière",
    ("IA pour le développement professionnel", "Approfondir"): "Communautés de pratique et IA",
    ("IA pour le développement professionnel", "Créer"): "Piloter un projet de formation à l'IA",
}


def _teachers(rng: random.Random) -> list[tuple]:
    """(id, prenom, nom, discipline, annees_experience, etablissement_id)"""
    counts = [2] * len(ESTABLISHMENTS)
    weights = [TYPE_WEIGHT[t] for _, _, t in ESTABLISHMENTS]
    for i in rng.choices(range(len(ESTABLISHMENTS)), weights=weights, k=N_TEACHERS - sum(counts)):
        counts[i] += 1

    used_names, rows = set(), []
    for etab_id, ((_, _, etab_type), n) in enumerate(zip(ESTABLISHMENTS, counts), start=1):
        for _ in range(n):
            while (name := (rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES))) in used_names:
                pass
            used_names.add(name)
            discipline = rng.choice(DISCIPLINES[etab_type])
            experience = rng.randint(1, 35)
            rows.append((len(rows) + 1, *name, discipline, experience, etab_id))
    return rows


def _random_dates(rng: random.Random, n: int) -> list[date]:
    """n dates croissantes dans la période, hors dimanche."""
    span = (PERIOD[1] - PERIOD[0]).days
    days = sorted(rng.sample(range(span), n))
    dates = [PERIOD[0] + timedelta(days=d) for d in days]
    return [d + timedelta(days=1) if d.weekday() == 6 else d for d in dates]


def _trainings(rng: random.Random, teachers: list[tuple]) -> list[tuple]:
    """(id, enseignant_id, intitule, dimension_unesco, niveau, date_formation, heures, score_evaluation)"""
    untrained = set(rng.sample([t[0] for t in teachers], N_UNTRAINED))
    trained = [t for t in teachers if t[0] not in untrained]
    # les enseignants d'informatique et de mathématiques se forment un peu plus
    weights = [2 if t[3] in ("Informatique", "Mathématiques") else 1 for t in trained]
    dims, dim_weights = list(DIMENSIONS), list(DIMENSIONS.values())

    paths: dict[tuple, int] = {}  # (enseignant_id, dimension) -> nombre de niveaux suivis
    total = 0
    while total < N_TRAININGS:
        teacher = rng.choices(trained, weights=weights)[0]
        key = (teacher[0], rng.choices(dims, weights=dim_weights)[0])
        if paths.get(key, 0) < len(LEVELS):
            paths[key] = paths.get(key, 0) + 1
            total += 1

    rows = []
    for (teacher_id, dimension), n_levels in paths.items():
        for level, day in zip(LEVELS[:n_levels], _random_dates(rng, n_levels)):
            low, high = HOURS[level]
            hours = rng.randrange(low, high + 1, 3)
            score = None if rng.random() < 0.08 else round(min(20, max(6, rng.gauss(13.5, 2.8))) * 2) / 2
            rows.append([teacher_id, TITLES[(dimension, level)], dimension, level, day.isoformat(), hours, score])

    rows.sort(key=lambda r: (r[4], r[0]))  # identifiants dans l'ordre chronologique
    return [(i, *r) for i, r in enumerate(rows, start=1)]


def generate(seed: int) -> dict[str, list[tuple]]:
    """Toutes les lignes, par table, dans l'ordre d'insertion (clés étrangères)."""
    rng = random.Random(seed)
    establishments = [(i, *e) for i, e in enumerate(ESTABLISHMENTS, start=1)]
    teachers = _teachers(rng)
    return {
        "etablissements": establishments,
        "enseignants": teachers,
        "formations_ia": _trainings(rng, teachers),
    }
