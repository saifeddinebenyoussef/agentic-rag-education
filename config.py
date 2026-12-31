"""Paramètres centralisés du projet RAG."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Racine du projet et chargement du fichier .env (jamais versionné)
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Corpus et base vectorielle
DATA_DIR = BASE_DIR / "data"
CHROMA_DIR = BASE_DIR / "chroma_db"
COLLECTION_NAME = "unesco_ia_education"

# Étape 3 - Chunking (en caractères ; ~200-250 tokens e5, sous la limite de 512)
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
CHUNK_SEPARATORS = ["\n\n", "\n", ". ", " ", ""]  # paragraphe > ligne > phrase > mot

# Étape 4 - Embeddings (modèle multilingue : questions en français, corpus en anglais)
EMBEDDING_MODEL = "intfloat/multilingual-e5-base"

# Étape 6 - Retrieval
TOP_K = 8                 # valeur par défaut (réglable de 3 à 10 dans l'interface) ; 5 ne suffisait pas aux questions de synthèse
TOP_K_MIN, TOP_K_MAX = 3, 10
TRANSLATION_MODEL = "openai/gpt-oss-20b"   # traduction FR -> EN de la question (Groq)
# Seuil « information insuffisante » (score cosinus du meilleur chunk, recherche bilingue).
# Mesuré : questions du corpus >= 0.857 ; hors sujet <= 0.748. Il écarte le hors-sujet
# franc ; les questions proches du thème sans réponse (~0.82) sont gérées par le prompt.
SCORE_THRESHOLD = 0.78

# Étape 8 - LLM Groq (génération de la réponse)
GROQ_MODEL = "openai/gpt-oss-120b"
LLM_TEMPERATURE = 0.2         # réponses stables, peu de variation
LLM_MAX_TOKENS = 1024
LLM_REASONING_EFFORT = "low"  # raisonnement interne court et non affiché
LLM_TIMEOUT = 60              # secondes
GROQ_API_KEY = os.getenv("GROQ_API_KEY")  # lue depuis .env, jamais en dur


# ---------------------------------------------------------------------------
# Agentic RAG (mini-projet 2) - ajouts uniquement, le RAG classique n'utilise rien d'ici
# ---------------------------------------------------------------------------

# Base SQL (données fictives générées par script : python -m sql.create_db)
SQL_DB_PATH = DATA_DIR / "ia_education.db"
SQL_SEED = 42                 # graine fixe : la base est identique à chaque génération
SQL_MAX_ROWS = 50             # LIMIT imposé à toute requête de l'agent
SQL_TIMEOUT = 5               # secondes, au-delà la requête est interrompue

# Garde-fous de l'agent (appels comptés dans « garde-fou », exclus des mesures de comparaison)
GUARD_MODEL = "openai/gpt-oss-20b"                         # classifieur de périmètre
PROMPT_GUARD_MODEL = "meta-llama/llama-prompt-guard-2-86m"  # détection d'injection (question et extraits web)
PROMPT_GUARD_THRESHOLD = 0.5                               # probabilité au-delà de laquelle le texte est écarté
MAX_QUESTION_CHARS = 1000

# Recherche web de l'agent
WEB_FALLBACK_ENGINES = ("brave", "yahoo", "mojeek")   # moteurs ddgs essayés si DuckDuckGo bloque
WEB_CACHE_PATH = BASE_DIR / "evaluation" / "web_cache.json"  # cache activable pour l'évaluation (reproductibilité)

# Agent supplémentaire : vérificateur web (désactivé par défaut, exclu des mesures de comparaison)
WEB_VERIFIER_MAX_PAGES = 3          # pages [W] citées téléchargées au plus par réponse
WEB_VERIFIER_TIMEOUT = 10           # secondes par page
WEB_VERIFIER_MAX_BYTES = 2_000_000  # taille maximale d'une page téléchargée
WEB_VERIFIER_PAGE_CHARS = 3000      # texte retenu par page (passages les plus proches des affirmations)
WEB_VERIFIER_MAX_TOKENS = 2048      # verdict + réponse corrigée éventuelle
