# Agentic RAG multi-sources : l'IA dans l'éducation

Mini-projet 2 du module *Prompt Engineering & Agentic IA* (5ᵉ année GI DS, 2026/2027).

Un agent LangGraph répond en français aux questions sur l'IA dans l'éducation. Il choisit et combine trois sources, vérifie sa réponse et cite ce qu'il a utilisé :

| Source | Contenu | Citation |
|---|---|---|
| **Documents** | 3 publications de l'UNESCO (36 pages), indexées dans Chroma | `[D1]` avec la page |
| **SQL** | formations d'enseignants à l'IA, 3 tables SQLite (données fictives) | `[S1]` avec la requête |
| **Web** | recherche en ligne via `ddgs`, sans clé | `[W1]` avec l'URL |

Le RAG classique du mini-projet 1 (`app.py`) est conservé sans changement : il sert de référence pour la comparaison.

**Rapport complet :** [`rapport/rapport.pdf`](rapport/rapport.pdf)

## Sommaire

- [Installation](#installation)
- [Lancement](#lancement)
- [Architecture](#architecture)
- [Résultats](#résultats)
- [Bonus](#bonus)
- [Tests et évaluation](#tests-et-évaluation)
- [Données](#données)
- [Structure du projet](#structure-du-projet)
- [Limites](#limites)

## Installation

Il faut Python 3.11 et une clé API Groq, gratuite sur [console.groq.com](https://console.groq.com/keys).

```bash
git clone https://github.com/saifeddinebenyoussef/agentic-rag-education.git
cd agentic-rag-education

python -m venv .venv
.venv\Scripts\activate          # sous Linux / macOS : source .venv/bin/activate

pip install -r requirements.txt
```

Copier ensuite `.env.example` en `.env` et y mettre la clé :

```
GROQ_API_KEY=votre_clé
```

Le fichier `.env` est ignoré par Git : la clé n'est jamais écrite dans le code. `requirements-lock.txt` donne les versions exactes de tout l'environnement.

## Lancement

```bash
python ingest.py                                # index Chroma, à faire une fois
python -m sql.create_db                         # base SQL (données fictives)
streamlit run app_agent.py --server.port 8502   # agent : http://localhost:8502
streamlit run app.py                            # RAG classique : http://localhost:8501
```

Au premier lancement, `ingest.py` télécharge le modèle d'embedding (environ 1,1 Go).

Exemples de questions pour l'agent :

- **Documents :** Quels sont les trois niveaux de progression du référentiel de compétences en IA des élèves ?
- **SQL :** Quelles sont les trois disciplines dont les enseignants ont cumulé le plus d'heures de formation à l'IA ?
- **Web :** Qu'a annoncé l'UNESCO lors de la Digital Learning Week 2026 au sujet de l'IA dans l'éducation ?
- **Combinée :** Quelle dimension du référentiel UNESCO est la moins couverte par les formations, et que recommande l'UNESCO pour cette dimension ?

La barre latérale permet de choisir l'architecture, d'activer chaque source et de commencer une nouvelle conversation. Sous chaque réponse, l'interface affiche les sources, la trace des étapes et les mesures.

## Architecture

L'architecture principale est un **agent unique** (Single Agent) avec trois outils et une étape de réflexion.

```mermaid
flowchart LR
    Q[Question] --> G[Garde-fou]
    G -->|refusée| X[Message de refus]
    G -->|acceptée| A[Agent]
    A <--> D[Documents]
    A <--> S[SQL]
    A <--> W[Web]
    A --> R[Réflexion]
    R -->|à corriger, 2 fois au plus| A
    R -->|validée| F[Réponse avec sources]
```

- **Agent :** `openai/gpt-oss-120b` via Groq. Il choisit ses outils, les enchaîne et reformule une recherche si elle échoue (8 appels d'outils au plus).
- **Réflexion :** le code vérifie que les sources citées existent, puis un juge à température 0 contrôle les citations, la fidélité et la complétude.
- **Mémoire :** les 6 derniers échanges sont conservés avec `MemorySaver`.
- **Base SQL en lecture seule :** connexion en mode `ro`, *authorizer* SQLite et validation d'une seule instruction `SELECT` avec `sqlglot`.
- **Garde-fous :** refus des questions hors périmètre, des injections de prompt, des demandes de clés et des modifications de la base. Les extraits web suspects sont écartés.
- **Traçabilité :** chaque décision, action, observation et reprise est enregistrée, avec les appels et les tokens par rôle.

## Résultats

### RAG classique contre agent

Six questions communes, avec le même modèle et les mêmes réglages :

| Mesure | RAG classique | Agent (3 sources) |
|---|---|---|
| Réponses exactes / partielles / non traitées | 2 / 1 / 3 | 4 / 2 / 0 |
| Appels au LLM | 12 | 23 |
| Tokens (entrée + sortie) | 14 440 | 45 457 |
| Temps de calcul moyen par question | 1,5 s | 6,7 s |

L'agent traite les questions SQL, web et combinées, que le RAG ne peut pas traiter. Il consomme environ trois fois plus de tokens. Sur les documents seuls, il n'est pas plus juste : sur une question de synthèse, il a même présenté comme complète une liste en partie reconstituée.

### Agent unique contre multi-agent

Trois questions communes, faute de quota :

| Mesure | Agent unique | Multi-agent |
|---|---|---|
| Appels au LLM | 14 | 23 |
| Tokens (entrée + sortie) | 28 942 | 32 350 |
| Temps de calcul total | 17,1 s | 21,3 s |

Le multi-agent signale mieux ses manques sur la question de synthèse, mais coûte plus cher. Trois questions ne suffisent pas pour conclure en général.

L'exactitude vient d'une relecture humaine des réponses. Les détails sont dans [`evaluation/comparaison.md`](evaluation/comparaison.md) et [`evaluation/comparaison_architectures.md`](evaluation/comparaison_architectures.md).

## Bonus

### Serveur MCP

`mcp_server/server.py` expose l'outil SQL par le protocole MCP, avec les mêmes verrous de lecture seule. Il n'utilise ni LLM ni clé.

```bash
python -m mcp_server.server                       # transport stdio
python -m mcp_server.server --http --port 8765    # http://127.0.0.1:8765/mcp
```

Exemple de configuration pour un client MCP, à adapter au chemin local :

```json
{"mcpServers": {"ia-education-sql": {"command": "<chemin>/.venv/Scripts/python.exe",
  "args": ["-m", "mcp_server.server"], "cwd": "<chemin>/agentic-rag-education"}}}
```

### Agent supplémentaire : vérificateur web

L'agent ne voit que les courts extraits renvoyés par le moteur de recherche. Le vérificateur (`agent/verifier.py`) lit les pages citées, trois au plus, et classe chaque affirmation : confirmée, corrigée ou non vérifiable.

Il s'active avec la case « Vérificateur web » de la barre latérale. Il est désactivé par défaut et exclu des comparaisons.

### Architecture 2 : multi-agent

Dans `agent/multi/`, un planificateur découpe la question, des spécialistes Documents, SQL et Web cherchent l'un après l'autre, puis un agent de synthèse rédige la réponse. Le modèle, les outils, les garde-fous et la réflexion sont ceux de l'agent unique.

## Tests et évaluation

Sous Windows PowerShell, lancer d'abord `$env:PYTHONIOENCODING="utf-8"`.

**Sans appel au LLM :**

```bash
python -m tests.test_mcp              # serveur MCP
python -m tests.test_agent_offline    # agent unique, 8 scénarios
python -m tests.test_multi_agent      # multi-agent, 14 scénarios
python -m tests.test_web_verifier     # vérificateur web
python -m tests.test_compare_archi    # reprise et arrêt sur quota
```

**Avec appels au LLM :**

```bash
python -m tests.test_tools              # les trois outils
python -m tests.test_agent              # une question par source et une combinée
python -m tests.test_guardrails         # garde-fous
python -m tests.test_functional         # tests fonctionnels (--complet : 17 cas)
python -m tests.test_web_verifier_live  # vérificateur web réel (--une : 1 question)
python -m evaluation.compare            # RAG classique contre agent
python -m evaluation.compare_archi      # agent unique contre multi-agent, après evaluation.compare
```

Les tests fonctionnels et les comparaisons reprennent là où ils se sont arrêtés si le quota est épuisé : il suffit de relancer la même commande.

## Données

### Documents

Extraits de trois publications de l'UNESCO, en anglais :

| Fichier | Document | Pages |
|---|---|---|
| `unesco_genai_guidance_extrait.pdf` | [Guidance for generative AI in education and research](https://doi.org/10.54675/EWZM9535) (2023) | 14 |
| `unesco_ai_competency_students_extrait.pdf` | [AI competency framework for students](https://doi.org/10.54675/JKJB9835) (2024) | 11 |
| `unesco_ai_competency_teachers_extrait.pdf` | [AI competency framework for teachers](https://doi.org/10.54675/ZJTE2084) (2024) | 11 |

`data/sources.json` relie chaque page d'extrait à sa page dans le PDF original. Les réponses citent la page de l'original.

### Base SQL

> **Données fictives générées par script.** Les établissements, les enseignants et les formations sont inventés ; seules les villes tunisiennes sont réelles.

| Table | Lignes | Contenu |
|---|---|---|
| `etablissements` | 15 | nom, ville, type |
| `enseignants` | 60 | discipline, années d'expérience, établissement (clé étrangère) |
| `formations_ia` | 200 | enseignant (clé étrangère), dimension UNESCO, niveau, date, heures, score |

Le schéma est dans `sql/schema.sql` et l'alimentation dans `sql/seed.py`. La graine est fixe : la base générée est toujours la même.

## Structure du projet

```
agentic-rag-education/
├── app_agent.py        interface de l'agent (port 8502)
├── app.py              interface du RAG classique (port 8501)
├── agent/              graphe, prompts, garde-fous, trace, vérificateur web
│   ├── tools/          outils Documents, SQL et Web
│   └── multi/          architecture 2 : multi-agent
├── src/                RAG classique, un fichier par étape
├── sql/                schéma, alimentation et création de la base
├── mcp_server/         serveur MCP
├── tests/              tests des outils, de l'agent et des garde-fous
├── evaluation/         questions, résultats, comparaisons et figures
├── data/               PDF, sources.json et base SQL
├── rapport/            rapport du projet
├── config.py           paramètres
├── ingest.py           indexation du corpus
├── evaluate.py         évaluation du RAG classique
└── requirements.txt    dépendances
```

## Limites

- L'offre gratuite de Groq limite chaque modèle à environ 100 requêtes par jour et 8 000 tokens par minute. L'échantillon évalué est donc réduit : 10 cas fonctionnels sur 17 et 6 questions de comparaison.
- La recherche web ne fournit que de courts extraits : c'est la source la moins fiable dans nos tests. DuckDuckGo bloque parfois les requêtes ; Brave, Yahoo et Mojeek prennent alors le relais.
- La réflexion ne détecte pas toutes les erreurs. Une réponse sourcée n'est pas toujours exacte.

En cas de problème :

- « Clé API Groq absente » : vérifier le fichier `.env`.
- « Index indisponible » : lancer `python ingest.py`.
- « Quota de l'API Groq atteint » : attendre la réinitialisation, puis réessayer.

## Licence

Le code est sous licence MIT (voir `LICENSE`). Les PDF de `data/` sont des extraits de publications de l'UNESCO, sous licence CC-BY-SA 3.0 IGO.
