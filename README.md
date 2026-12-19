# Assistant documentaire RAG : l'IA dans l'éducation

Mini-projet du module *Prompt Engineering & Agentic IA* (5ᵉ année GI DS, 2026/2027).

L'idée est simple : poser une question en français sur l'usage de l'IA à l'école et obtenir une réponse qui s'appuie uniquement sur des documents de l'UNESCO, avec la page d'où vient l'information. Si les documents ne permettent pas de répondre, l'application le dit au lieu d'inventer.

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
├── app.py              interface Streamlit
├── ingest.py           indexation du corpus
├── evaluate.py         évaluation sur les questions de test
├── config.py           paramètres (tailles de chunks, k, seuil, modèles)
├── src/                une étape du pipeline par fichier
├── data/               les 3 PDF et sources.json
├── evaluation/         questions, résultats et tableau d'évaluation
├── requirements.txt
├── requirements-lock.txt
└── .env.example
```

## Licence

Le code est sous licence MIT (voir `LICENSE`). Les PDF de `data/` sont des extraits de publications de l'UNESCO, sous licence CC-BY-SA 3.0 IGO.
