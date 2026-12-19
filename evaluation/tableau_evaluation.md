# Tableau d'évaluation des résultats

**Jeu de test :** 12 questions ([questions.json](questions.json)) :
- 8 questions dont la réponse se trouve dans le corpus (factuelles, explications, listes, synthèses) ;
- 1 question partiellement couverte ;
- 1 question proche du thème mais sans réponse dans le corpus ;
- 2 questions hors sujet.

**Configuration :** k = 8, seuil = 0,78, recherche bilingue FR + EN, embeddings `intfloat/multilingual-e5-base`, LLM `openai/gpt-oss-120b` (Groq, température 0,2).
**Méthode :**
- **Mesures automatiques** avec `python evaluate.py` (détail complet dans [resultats.md](resultats.md) et [resultats.csv](resultats.csv)) ;
- **jugement manuel** de l'exactitude et de la fidélité, en comparant chaque réponse aux pages citées.

**Légende :**
- ✅ correct ;
- ⚠️ partiel ;
- ❌ incorrect ;
- *Chunks pertinents* : nombre de chunks récupérés (sur 8) issus du bon document et des pages attendues.

| ID | Question | Catégorie | Chunks pertinents | Sources citées | Exactitude | Fidélité au corpus | Info. insuffisante | Temps | Commentaire |
|---|---|---|---|---|---|---|---|---|---|
| Q01 | Combien de paramètres possède GPT-3 ? | factuelle | 3/8 | ✅ guidance p. 12 | ✅ | ✅ | ✅ non signalée | 1,9 s | « 175 000 millions, soit 175 milliards » (Table 2). |
| Q02 | Pourquoi les modèles d'IA générative sont-ils qualifiés de boîtes noires ? | explication | 2/8 | ✅ guidance p. 18 | ✅ | ✅ | ✅ | 1,4 s | Réseaux de neurones non inspectables, poids opaques, sortie inexplicable (§ 2.4). |
| Q03 | Quelles sont les étapes proposées par l'UNESCO pour réguler l'IA générative dans l'éducation ? | synthèse | 7/8 | ✅ guidance p. 21-23 | ⚠️ 5 étapes sur 7 | ⚠️ | ✅ | 1,7 s | Les étapes 4 et 5 ne sont pas dans les 8 chunks. Le modèle annonce bien « sept étapes », mais il a renuméroté les étapes 6 et 7 en « 4 » et « 5 ». Lors d'une autre exécution, il les avait correctement signalées comme absentes. |
| Q04 | Quels sont les aspects du cadre de compétences en IA pour les enseignants ? | synthèse | 5/8 | ✅ enseignants p. 22-23 | ⚠️ 3 aspects sur 5 | ⚠️ | ✅ | 14,5 s | Seuls les aspects 3, 4 et 5 (§ 3.2.3 à 3.2.5) sont décrits. Pourtant, l'extrait [2] (résumé p. 3) énumère les cinq « dimensions » : le modèle n'a pas fait le lien entre « aspects » et « dimensions ». |
| Q05 | Que doivent savoir faire les enseignants au niveau « Acquire » ? | explication | 5/8 | ✅ enseignants p. 24 | ✅ | ✅ | ✅ | 7,5 s | Les 5 compétences attendues sont présentes, avec les bénéfices et risques et l'impact sur la qualité de l'enseignement (§ 3.3.1). |
| Q06 | Quels critères de validation des systèmes d'IA sont recommandés avant leur utilisation dans les écoles ? | liste | 2/8 | ✅ enseignants p. 43-44 | ✅ | ✅ | ✅ | 13,4 s | Les 10 critères sont présents. La citation de la p. 43 (validation indépendante) est correcte : la précision automatique de 0,5 vient d'une référence trop étroite (p. 44 seule). |
| Q07 | Quels sont les niveaux de progression du cadre de compétences pour les élèves ? | synthèse | 6/8 | ✅ élèves p. 19-20 | ✅ | ✅ | ✅ | 16,5 s | Understand, Apply et Create, correctement décrits (§ 3.2). |
| Q08 | Combien de pays avaient intégré des objectifs d'apprentissage de l'IA dans leurs programmes scolaires en 2022 ? | factuelle | 1/8 | ✅ élèves p. 3 | ✅ | ✅ | ✅ | 13,2 s | « Seulement 15 pays » (résumé). |
| Q09 | Comment utiliser ChatGPT pour corriger des copies d'examen ? | partiellement couverte | — | — | ✅ | ✅ | ✅ signalée | 16,3 s | Le corpus ne traite pas de la correction de copies : phrase « information insuffisante » (score 0,846, LLM appelé). |
| Q10 | Quel est le budget de l'UNESCO consacré à l'IA en 2025 ? | proche du thème | — | — | ✅ | ✅ | ✅ signalée | 14,8 s | Passe le seuil (0,821), mais le prompt fait refuser la réponse au LLM : pas d'invention. |
| Q11 | Quelle est la recette de la pizza margherita ? | hors sujet | — | — | ✅ | ✅ | ✅ signalée | 0,6 s | Sous le seuil (0,746) : **LLM non appelé**. |
| Q12 | Qui a gagné la Coupe du monde de football 2022 ? | hors sujet | — | — | ✅ | ✅ | ✅ signalée | 0,5 s | Sous le seuil (0,739) : **LLM non appelé**. |

## Synthèse

- **Exactitude :** 10 réponses sur 12 sont correctes. Les 2 autres (Q03, Q04) sont **partielles** sur des questions de synthèse : elles sont exactes, mais il leur manque des éléments.
- **Fidélité au corpus :** aucune information inventée. En revanche, les deux réponses partielles **présentent mal ce qui manque** : renumérotation pour Q03, et aspects manquants non signalés pour Q04.
- **Sources :** dans les 8 réponses du corpus, toutes les sources citées pointent vers le bon document et des pages qui contiennent effectivement l'information. Le rappel moyen des pages attendues parmi les chunks récupérés est de 0,91.
- **Information insuffisante :** gérée correctement dans **12 cas sur 12**. Le hors-sujet est écarté par le seuil, sans appel au LLM. Les questions proches du thème sont refusées par le LLM grâce au prompt.
- **Temps de réponse :** 0,5 à 2 s quand l'API Groq n'est pas saturée. Les temps de 7 à 17 s viennent de la **limite de débit du niveau gratuit de Groq** (tokens par minute) quand les questions s'enchaînent : le client attend puis réessaie automatiquement. Environ 2 000 tokens sont envoyés par question.

## Limites observées et pistes d'amélioration

1. **Questions de synthèse (« quelles sont les N étapes / aspects… ») :** les éléments sont répartis sur plusieurs pages, et 8 chunks ne suffisent pas toujours (étapes 4 et 5 absentes pour Q03).
   - *Pistes :* augmenter k pour ce type de question ; ajouter un *reranking* ; ou une recherche hybride (BM25 + vecteurs) pour mieux cibler les titres « Step 4 » et « Step 5 ».
2. **Le LLM ne relie pas toujours les synonymes** (aspects / dimensions, Q04), même quand l'information est dans le contexte.
   - *Constat :* un raisonnement plus long (`reasoning_effort = medium`) et une règle de prompt sur les listes ont été testés, sans corriger le problème. Ils n'ont donc pas été retenus.
3. **Variabilité d'une exécution à l'autre :** malgré une température de 0,2, la présentation d'une même réponse peut changer (Q03).
4. **Améliorations déjà intégrées grâce aux tests :**
   - recherche bilingue (problème « élèves » / « students ») ;
   - rattachement de chaque chunk à sa section (le LLM inventait les niveaux Apply et Create) ;
   - k = 8 au lieu de 5 ;
   - prise en compte du format de citation natif de gpt-oss (`【n†…】`).
