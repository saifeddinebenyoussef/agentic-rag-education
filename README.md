# Agentic RAG multi-sources : l'IA dans l'éducation

Mini-projet 2 du module *Prompt Engineering & Agentic IA* (5ᵉ année GI DS, 2026/2027).

Un agent LangGraph répond en français aux questions sur l'IA dans l'éducation. Il choisit et combine trois sources : des documents de l'UNESCO, une base SQL (données fictives générées par script) et le web. Il vérifie sa réponse et cite ses sources.

Le RAG classique du mini-projet 1 (`app.py`) est conservé pour la comparaison.

## Corpus

Nous avons pris trois extraits de publications de l'UNESCO (en anglais, 36 pages au total) :

| Fichier | Document | Pages |
|---|---|---|
| `unesco_genai_guidance_extrait.pdf` | Guidance for generative AI in education and research (2023), [doi:10.54675/EWZM9535](https://doi.org/10.54675/EWZM9535) | 14 |
| `unesco_ai_competency_students_extrait.pdf` | AI competency framework for students (2024), [doi:10.54675/JKJB9835](https://doi.org/10.54675/JKJB9835) | 11 |
| `unesco_ai_competency_teachers_extrait.pdf` | AI competency framework for teachers (2024), [doi:10.54675/ZJTE2084](https://doi.org/10.54675/ZJTE2084) | 11 |

Ce sont des extraits, donc la page 1 d'un fichier ne correspond pas à la page 1 du rapport complet. Le fichier `data/sources.json` contient, pour chaque PDF, le titre, l'année, le DOI, la licence et la correspondance entre les pages de l'extrait et celles du PDF original. C'est ce qui permet d'afficher des sources du type « p. 19 du PDF original ».

## Choix techniques

- **Streamlit** pour l'interface : on reste en Python, et les composants de chat (`st.chat_message`, `st.chat_input`) et `st.session_state` suffisent pour un assistant avec historique.
- **PyMuPDF** pour lire les PDF. Il donne accès aux blocs de texte avec leur position et leur police, ce dont on avait besoin pour gérer les deux colonnes, enlever les appels de note et repérer les titres. Il sait aussi détecter les tableaux.
- **LangChain Text Splitters** (`RecursiveCharacterTextSplitter`) pour le découpage : il coupe d'abord aux paragraphes, puis aux lignes, puis aux phrases. On n'utilise que ce paquet, pas tout LangChain.
- **Sentence Transformers** avec le modèle `intfloat/multilingual-e5-base` pour les embeddings. Il tourne en local, sans clé, et il est multilingue : c'est important, car les questions sont en français et les documents en anglais.
- **Chroma** comme base vectorielle : elle se sauvegarde sur le disque (on n'a pas à tout réindexer à chaque lancement) et garde les métadonnées avec les vecteurs, ce qui est plus pratique que FAISS pour citer les pages.
- **Groq** pour le LLM (`openai/gpt-oss-120b` pour les réponses, `openai/gpt-oss-20b` pour traduire la question). L'offre gratuite suffit pour le projet, c'est rapide, et on n'a pas besoin de GPU.

## Fonctionnement

Le pipeline suit les 8 étapes classiques d'un RAG, avec un fichier par étape dans `src/` :

1. **Chargement** (`loader.py`) : lecture des PDF de `data/` et de leurs métadonnées.
2. **Parsing et nettoyage** (`preprocessing.py`) : texte extrait page par page, en remettant les deux colonnes dans l'ordre. On enlève les en-têtes, les numéros de page et les appels de note (seulement ceux en exposant, pour ne pas toucher à « GPT-4 » ou « 2023 »). Les tableaux sont reconstruits, et on garde pour chaque passage la section dont il fait partie.
3. **Découpage** (`chunking.py`) : chunks de 1 000 caractères avec 150 de chevauchement, sans jamais mélanger deux pages. On obtient 158 chunks, chacun avec sa source, sa page et sa section.
4. **Embeddings** (`embeddings.py`) : vecteurs de 768 dimensions, normalisés. Le titre et la section sont ajoutés au début du texte vectorisé, ce qui a nettement amélioré la recherche sur les questions de synthèse.
5. **Indexation** (`vector_store.py`) : stockage dans Chroma avec la distance cosinus.
6. **Recherche** (`retriever.py`) : on récupère les 8 chunks les plus proches. La question est aussi traduite en anglais et les deux recherches sont fusionnées, parce que le modèle rapprochait mal « élèves » et « students ».
7. **Construction du prompt** (`prompt.py`) : les extraits sont numérotés, avec leur source et leur section. Les consignes demandent de répondre seulement à partir de ces extraits, de citer `[n]` et d'utiliser une phrase fixe quand l'information manque.
8. **Génération** (`generator.py`) : appel à Groq, puis lecture des citations pour afficher les sources utilisées.

Pour les questions hors sujet, il y a deux garde-fous. Si le meilleur score de similarité est sous 0,78, on n'appelle même pas le LLM. Au-dessus, c'est le prompt qui lui impose de répondre « Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question. »

L'interface (`app.py`) affiche la réponse au fur et à mesure, puis les sources avec un lien vers le DOI. Un mode diagnostic (dans la barre latérale) montre les chunks récupérés, leurs scores, la traduction utilisée et le temps de réponse. L'historique est conservé pendant la session.

## Installation

Il faut Python 3.11 et une clé API Groq (gratuite sur [console.groq.com](https://console.groq.com/keys)).

```bash
git clone <URL_DU_DEPOT>
cd mini-projet-rag

python -m venv .venv
.venv\Scripts\activate          # sous Linux / macOS : source .venv/bin/activate

pip install -r requirements.txt
```

`requirements-lock.txt` contient l'environnement complet si on veut exactement les mêmes versions.

Ensuite, copier `.env.example` en `.env` et y mettre la clé :

```
GROQ_API_KEY=votre_clé
```

Le fichier `.env` est dans le `.gitignore` : la clé n'est jamais écrite dans le code.

## Lancement

```bash
python ingest.py        # construit l'index Chroma (à faire une fois)
streamlit run app.py    # puis ouvrir http://localhost:8501
```

Au premier lancement, `ingest.py` télécharge le modèle d'embedding (environ 1,1 Go), ce qui peut prendre plusieurs minutes. Ensuite, l'indexation prend environ une minute, et l'application met 20 à 30 secondes à démarrer. Une réponse arrive en quelques secondes ; c'est parfois plus long quand on atteint la limite de l'offre gratuite de Groq.

Chaque module peut aussi se lancer seul pour vérifier son étape, par exemple `python -m src.chunking` ou `python -m src.retriever "ma question"`.

Problèmes possibles :
- « Clé API Groq absente » : le fichier `.env` manque ou la clé est vide.
- « Index indisponible » : il faut lancer `python ingest.py`.
- « Quota de l'API Groq atteint » : attendre un peu et réessayer.
- Erreur d'encodage dans le terminal Windows : faire `set PYTHONIOENCODING=utf-8` avant la commande.

## Évaluation

Le dossier `evaluation/` contient 12 questions de test (`questions.json`) :
- 8 questions dont la réponse est dans les documents ;
- 1 question partiellement couverte ;
- 1 question proche du thème mais sans réponse dans les documents ;
- 2 questions hors sujet.

Pour chacune, la réponse et les pages attendues sont notées. `python evaluate.py` relance tout et écrit `resultats.md` et `resultats.csv`. Le bilan est dans `tableau_evaluation.md`.

En résumé :
- 10 réponses correctes sur 12, les 2 autres sont partielles ;
- pas d'information inventée ;
- les sources pointent toujours vers le bon document et la bonne page ;
- les 4 questions sans réponse sont bien refusées.

Le point faible concerne les questions qui demandent une longue liste (par exemple les 7 étapes de régulation de l'UNESCO) : les 8 chunks récupérés ne contiennent pas toujours tous les éléments, et la réponse est alors incomplète. Pour l'améliorer, on pourrait ajouter un reranker ou récupérer aussi les chunks voisins de la même section.

## Structure du projet

```
mini-projet-rag/
├── app.py              interface Streamlit du RAG classique (port 8501)
├── app_agent.py        interface Streamlit de l'agent (port 8502)
├── ingest.py           indexation du corpus
├── evaluate.py         évaluation du RAG classique sur les questions de test
├── config.py           paramètres (tailles de chunks, k, seuil, modèles, base SQL, garde-fous)
├── src/                RAG classique : une étape du pipeline par fichier (inchangé par l'agent)
├── agent/              agent LangGraph : graphe, prompts, garde-fous, traçage, vérificateur web
│   ├── tools/          outils Documents, SQL (lecture seule) et Web
│   └── multi/          architecture 2 : multi-agent (planificateur, spécialistes, synthèse)
├── sql/                schéma, génération des données fictives, création de la base
├── mcp_server/         bonus : serveur MCP exposant l'outil SQL en lecture seule
├── tests/              tests des outils, de l'agent, des garde-fous, du serveur MCP, tests fonctionnels
├── data/               les 3 PDF, sources.json et ia_education.db (données fictives)
├── evaluation/         questions, résultats, tests fonctionnels, comparaison et figures
├── rapport/            rapport (rapport.md, rapport.pdf) et export PDF
├── requirements.txt
├── requirements-lock.txt
└── .env.example
```

## Agentic RAG multi-sources (mini-projet 2)

Le RAG ci-dessus reste inchangé et sert de référence pour la comparaison. Un agent LangGraph (dossier `agent/`, interface `app_agent.py`) réutilise son retriever (même index Chroma, k = 8, recherche bilingue, seuil 0,78) et y ajoute deux sources : une base SQL et la recherche web.

**Architecture : un seul agent (Single Agent) avec réflexion.** Le graphe enchaîne :

1. préparation ;
2. garde-fou d'entrée ;
3. agent (`openai/gpt-oss-120b`, température 0,2), qui choisit lui-même ses outils et peut reformuler une recherche (2 fois au plus) ;
4. outils, avec un retour vers l'agent tant qu'il en a besoin (8 appels d'outils au plus) ;
5. réflexion (température 0), qui vérifie que les sources citées existent et appuient bien la réponse ; elle peut demander 2 corrections au plus ;
6. réponse finale, avec les sources regroupées par type.

La mémoire de conversation (`MemorySaver`) garde les 6 derniers échanges (questions et réponses finales, sans les sorties brutes des outils).

| Source | Outil | Contenu |
|---|---|---|
| Documents | `search_documents` | le corpus UNESCO, avec le retriever du RAG classique ; citations `[D1]`, `[D2]`… |
| SQL | `sql_query` | la base `data/ia_education.db`, en lecture seule ; citations `[S1]`… |
| Web | `web_search` | ddgs : DuckDuckGo, puis Brave, Yahoo ou Mojeek si DuckDuckGo est bloqué ; sans clé ; citations `[W1]`… |

**Garde-fous :**
- *questions refusées sans appeler l'agent :*
  - questions hors périmètre (classifieur `openai/gpt-oss-20b`, avec un repli par mots-clés) ;
  - injections de prompt (Llama Prompt Guard 2 et des motifs) ;
  - demandes du prompt système, de clés ou de variables d'environnement ;
  - demandes de modifier la base ;
  - questions de plus de 1 000 caractères ;
- *extraits web :* ceux qui ressemblent à une injection sont écartés ;
- *réponse :* tout motif de clé API est masqué.

### Installation (en plus du RAG classique)

Les dépendances de l'agent sont dans `requirements.txt` : LangChain, LangGraph, langchain-groq, ddgs, sqlglot, matplotlib et mcp. L'installation est donc la même que plus haut :

```bash
pip install -r requirements.txt
```

La seule clé nécessaire est `GROQ_API_KEY`, dans le fichier `.env`, comme pour le RAG classique. Copiez `.env.example` (qui ne contient aucune valeur) en `.env`. La recherche web n'a pas besoin de clé.

### Base SQL : formations des enseignants à l'IA

> **Données fictives générées par script.** Les établissements, les enseignants et les formations sont inventés ; seules les villes (Tunis, Sfax, Sousse, Gabès…) sont réelles. Ces données servent uniquement à tester l'agent.

Trois tables liées par des clés étrangères (`sql/schema.sql`) :

| Table | Lignes | Colonnes |
|---|---|---|
| `etablissements` | 15 | `id`, `nom`, `ville`, `type` (école primaire, collège, lycée, université) |
| `enseignants` | 60 | `id`, `prenom`, `nom`, `discipline`, `annees_experience`, `etablissement_id` → `etablissements` |
| `formations_ia` | 200 | `id`, `enseignant_id` → `enseignants`, `intitule`, `dimension_unesco`, `niveau`, `date_formation`, `heures`, `score_evaluation` (sur 20, NULL si non évaluée) |

Les dimensions (5) et les niveaux (Acquérir, Approfondir, Créer) reprennent le *AI competency framework for teachers* de l'UNESCO, qui fait partie du corpus. On peut donc croiser les chiffres de la base avec les recommandations des documents.

```bash
python -m sql.create_db   # crée data/ia_education.db (sql/create_db.py ; graine fixe : base identique à chaque fois)
```

Le script vérifie les clés étrangères et l'ordre des niveaux, puis affiche quelques agrégations de contrôle.

La base est en **lecture seule pour l'agent**, avec trois verrous indépendants :
1. connexion SQLite en mode `ro` ;
2. un *authorizer* SQLite qui n'autorise que la lecture des 3 tables ;
3. une validation `sqlglot` : une seule instruction `SELECT`, des tables connues, `LIMIT` ≤ 50 imposé.

Un délai maximal d'exécution s'y ajoute.

### Lancer les applications

```bash
python ingest.py                                   # index Chroma (si pas encore fait)
python -m sql.create_db                            # base SQL (données fictives)
streamlit run app_agent.py --server.port 8502      # agent : http://localhost:8502
streamlit run app.py                               # RAG classique : http://localhost:8501
```

Les deux applications peuvent tourner en même temps.

Dans l'interface de l'agent :
- la barre latérale permet d'activer ou de désactiver chaque source (Documents, SQL, Web) et la recherche bilingue, de démarrer une nouvelle conversation et de lancer 4 exemples ;
- pendant le calcul, les étapes de l'agent s'affichent en direct ; la réponse n'apparaît qu'une fois vérifiée par la réflexion ;
- sous chaque réponse : les sources citées par type (documents avec la page et le DOI, requêtes SQL avec leur résultat, pages web avec l'URL et le moteur), la trace complète et les mesures (temps de calcul, temps d'attente des reprises, appels et tokens par catégorie).

### Serveur MCP (bonus)

`mcp_server/server.py` expose l'outil `sql_query` par le protocole MCP (Model Context Protocol). Il applique les mêmes verrous de lecture seule, car il appelle la même fonction que l'agent, et il n'utilise ni LLM ni clé API. Les requêtes refusées renvoient une erreur MCP (`isError`).

```bash
python -m mcp_server.server                       # transport stdio (Claude Desktop, MCP Inspector…)
python -m mcp_server.server --http --port 8765    # transport Streamable HTTP : http://127.0.0.1:8765/mcp
python -m tests.test_mcp                          # test avec un client MCP, sans LLM
```

Le test vérifie quatre points :
- l'outil est listé avec l'annotation « lecture seule » ;
- une jointure sur les 3 tables renvoie un résultat ;
- 5 requêtes d'écriture ou de contournement sont refusées ;
- la base n'est pas modifiée (empreinte MD5 identique avant et après).

Exemple de configuration pour un client MCP de bureau, à adapter au chemin local :

```json
{"mcpServers": {"ia-education-sql": {"command": "<chemin>/.venv/Scripts/python.exe",
  "args": ["-m", "mcp_server.server"], "cwd": "<chemin>/mini-projet-rag"}}}
```

### Architecture 2 : multi-agent (bonus)

`agent/multi/` contient une seconde architecture, à choisir dans la barre latérale (Single Agent par défaut) :

1. un **planificateur** découpe la question en 1 à 3 tâches, une par source au plus ;
2. des **spécialistes** Documents, SQL et Web, avec un seul outil chacun et 3 appels au plus, travaillent l'un après l'autre et se transmettent leurs constats ;
3. un **agent de synthèse**, sans outil, rédige la réponse à partir des constats ;
4. la **réflexion** peut demander 2 corrections à la synthèse.

La classe `MultiAgent` hérite de `Agent` : modèle, températures, outils, garde-fous, réflexion, mémoire et limite de 8 appels d'outils sont les mêmes. Une conversation peut continuer quand on change d'architecture.

```bash
python -m evaluation.compare                 # d'abord : résultats de l'agent unique et cache web
python -m evaluation.compare_archi --etat    # questions qui seraient exécutées, sans rien lancer
python -m evaluation.compare_archi           # multi-agent sur C1 à C6 -> evaluation/comparaison_architectures.md
```

`compare_archi` exécute seulement le multi-agent et reprend les résultats de l'agent unique. Il faut compter 32 à 45 requêtes `gpt-oss-120b` pour les 6 questions. Faute de quota, seules C2, C5 et C6 ont été exécutées ; les résultats sont dans `evaluation/comparaison_architectures.md`.

Les colonnes « Exactitude » et « Hallucination » des rapports viennent d'une relecture humaine, saisie dans `evaluation/relecture.json`.

### Agent supplémentaire : vérificateur web (bonus)

**Rôle.** Après la réflexion, le vérificateur (`agent/verifier.py`, nœud `web_check` du graphe) télécharge les pages complètes des URL `[W]` citées par la réponse, 3 au plus. Il classe chaque affirmation web comme confirmée, corrigée ou non vérifiable, et remplace la réponse par une version corrigée si une page contredit une affirmation.

**Pertinence.** L'outil web ne donne à l'agent que l'extrait de 2 ou 3 phrases renvoyé par le moteur de recherche. La réflexion vérifie la réponse par rapport à ce même extrait, elle ne peut donc pas repérer un extrait tronqué, ancien ou sorti de son contexte. Le vérificateur consulte une source indépendante de l'extrait : la page elle-même.

**Valeur ajoutée.** Les informations récentes, qui ne viennent que du web, sont mieux vérifiées : dates, chiffres, noms. Chaque correction est justifiée par une phrase de la page, affichée sous la réponse avec la réponse d'origine. Le coût reste faible : un seul appel LLM, et seulement pour les réponses qui citent le web.

**Garde-fous propres au vérificateur :**
- *pages :* délai de 10 s et 2 Mo au plus par page ;
- *contenu :* HTML ou texte seulement ; les scripts, menus et pieds de page sont retirés ; les phrases qui ressemblent à une injection sont écartées ; le contenu des pages est traité comme une donnée ;
- *réponse corrigée :* elle n'est acceptée que si elle ne cite aucune nouvelle source et garde les citations documents et SQL ;
- *page inaccessible :* ses affirmations restent « non vérifiables » ;
- *aucune page lisible :* le LLM n'est pas appelé ;
- *panne du vérificateur :* elle ne bloque jamais la réponse.

**Utilisation.** Le vérificateur est désactivé par défaut. On l'active avec la case « Vérificateur web » de la barre latérale, qui n'est disponible que si la source Web est active. Ses appels LLM sont comptés dans une catégorie à part, `verification_web`, exclue des mesures des tests fonctionnels et de la comparaison. Il n'est pas utilisé dans la comparaison, pour que les deux systèmes restent comparables.

### Tests

Sous Windows, faites d'abord `set PYTHONIOENCODING=utf-8`.

```bash
python -m tests.test_tools          # les trois outils (documents, SQL en lecture seule, web)
python -m tests.test_agent          # une question par source + une question combinée (trace et comptage)
python -m tests.test_guardrails     # garde-fous : refus, questions valides inhabituelles, injections web
python -m tests.test_mcp            # serveur MCP (sans LLM)
python -m tests.test_agent_offline  # architecture 1 : 8 scénarios (faux LLM, réseau bloqué)
python -m tests.test_multi_agent    # architecture 2 : 14 scénarios (faux LLM, réseau bloqué)
python -m tests.test_compare_archi  # reprise et arrêt sur quota de compare_archi (faux agent)
python -m tests.test_web_verifier   # vérificateur web : faux LLM, pages simulées, échec de téléchargement (sans LLM)
python -m tests.test_functional     # tests fonctionnels, jeu réduit de 6 cas -> evaluation/tests_fonctionnels.md
python -m tests.test_functional --complet   # les 17 cas
python -m evaluation.compare        # comparaison RAG classique / agent -> evaluation/comparaison.md, .csv, figures/
python -m evaluation.compare --rapport      # régénère rapport et figures sans appel LLM
python -m tests.test_web_verifier_live      # vérificateur web, test réel sur 2 questions (--une : 1 seule)
```

Les tests fonctionnels et la comparaison enregistrent leurs résultats au fur et à mesure. S'ils sont interrompus, par exemple parce que le quota journalier de Groq est épuisé, il suffit de relancer la même commande : seuls les cas non terminés sont exécutés.

**Offre gratuite Groq :** chaque modèle est limité à environ 100 requêtes par jour et 8 000 tokens par minute. Une question posée à l'agent consomme 3 à 5 requêtes `gpt-oss-120b` (agent et réflexion), en plus de la traduction et du garde-fou, qui utilisent `gpt-oss-20b`. Les appels du garde-fou sont exclus des mesures de comparaison.

## Licence

Le code est sous licence MIT (voir `LICENSE`). Les PDF de `data/` sont des extraits de publications de l'UNESCO, sous licence CC-BY-SA 3.0 IGO.
