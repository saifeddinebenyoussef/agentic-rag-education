# Résultats de l'évaluation (généré par `python evaluate.py`)

Paramètres : k = 8, seuil = 0.78, embeddings `intfloat/multilingual-e5-base`, LLM `openai/gpt-oss-120b`, température 0.2.

## Synthèse automatique

| ID | Catégorie | Score max | Chunks pertinents | Rappel pages | Précision sources | Info. insuffisante | Comportement attendu | Temps (s) | Tokens (envoyés / générés) |
|---|---|---|---|---|---|---|---|---|---|
| Q01 | corpus - factuelle | 0.855 | 3/8 | 1.0 | 1.0 | non | ✅ | 1.9 | 2349 / 65 |
| Q02 | corpus - explication | 0.893 | 2/8 | 1.0 | 1.0 | non | ✅ | 1.4 | 2349 / 285 |
| Q03 | corpus - synthèse | 0.903 | 7/8 | 1.0 | 1.0 | non | ✅ | 1.7 | 2164 / 469 |
| Q04 | corpus - synthèse | 0.921 | 5/8 | 0.75 | 1.0 | non | ✅ | 14.5 | 2643 / 334 |
| Q05 | corpus - explication | 0.883 | 5/8 | 0.5 | 1.0 | non | ✅ | 7.5 | 1953 / 389 |
| Q06 | corpus - liste | 0.897 | 2/8 | 1.0 | 0.5 | non | ✅ | 13.4 | 2010 / 318 |
| Q07 | corpus - synthèse | 0.883 | 6/8 | 1.0 | 1.0 | non | ✅ | 16.5 | 1879 / 243 |
| Q08 | corpus - factuelle | 0.855 | 1/8 | 1.0 | 1.0 | non | ✅ | 13.2 | 2041 / 81 |
| Q09 | partiellement couverte | 0.846 | — | — | — | oui | ✅ | 16.3 | 2123 / 42 |
| Q10 | proche du thème, sans réponse | 0.821 | — | — | — | oui | ✅ | 14.8 | 2057 / 41 |
| Q11 | hors sujet | 0.746 | — | — | — | oui | ✅ | 0.6 | 0 / 0 |
| Q12 | hors sujet | 0.739 | — | — | — | oui | ✅ | 0.5 | 0 / 0 |

- **Rappel moyen des pages attendues** (questions du corpus) : 0.91
- **Précision moyenne des sources citées** : 0.94
- **Comportement « information insuffisante » correct** : 12/12
- **Temps moyen par question** : 8.5 s

## Détail par question

### Q01 — Combien de paramètres possède GPT-3 ?

- **Catégorie** : corpus - factuelle · **attendu** : guidance p. 12
- **Réponse attendue (référence)** : 175 000 millions de paramètres, soit 175 milliards (Table 2).
- **Traduction** : How many parameters does GPT-3 have? · **score max** : 0.855 · **LLM appelé** : oui
- **Sources citées** : Guidance for generative AI in education and research (UNESCO, 2023), p. 12 du PDF original

**Réponse obtenue :**

> GPT‑3 possède 175 000 millions de paramètres, soit environ 175 milliards de paramètres [2].

<details><summary>Chunks récupérés</summary>

1. guidance_p12_c02 (0.855) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
2. guidance_p12_c04 (0.817) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
3. guidance_p12_c05 (0.814) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
4. guidance_p15_c02 (0.808) — 1. What is generative AI and how does it work? > 1.3 Prompt-engineering to generate desired outputs
5. guidance_p13_c01 (0.804) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
6. guidance_p16_c02 (0.803) — 1. What is generative AI and how does it work? > 1.4 Emerging EdGPT and its implications
7. guidance_p21_c05 (0.799) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education
8. guidance_p20_c02 (0.797) — 2. Controversies around generative AI and their implications for education > 2.7 Reducing the diversity of opinions and further marginalizing already marginalized voices

</details>

### Q02 — Pourquoi les modèles d'IA générative sont-ils qualifiés de boîtes noires ?

- **Catégorie** : corpus - explication · **attendu** : guidance p. 18
- **Réponse attendue (référence)** : Les réseaux de neurones ne sont pas inspectables : les poids/paramètres (des milliards) qui portent les motifs appris ne sont pas transparents, donc on ne peut pas expliquer comment une sortie précise est produite (section 2.4).
- **Traduction** : Why are generative AI models described as black boxes? · **score max** : 0.893 · **LLM appelé** : oui
- **Sources citées** : Guidance for generative AI in education and research (UNESCO, 2023), p. 18 du PDF original

**Réponse obtenue :**

> Les modèles d’IA générative sont qualifiés de **boîtes noires** parce que leurs mécanismes internes ne sont pas accessibles à l’inspection :  
> 
> - Les réseaux de neurones artificiels (ANN) qui sous‑tendent ces modèles fonctionnent comme des « black boxes », leurs travaux internes n’étant pas transparents ni explicables ; il est donc impossible de savoir comment un résultat précis a été déterminé [2].  
> - Même si l’approche globale et les algorithmes sont théoriquement explicables, les paramètres spécifiques du modèle (poids) – qui sont au nombre de milliards dans des systèmes comme GPT‑4 – ne sont pas inspectables. Ces poids contiennent les motifs appris et, faute de visibilité, on ne peut pas expliquer la façon dont une sortie particulière a été générée [2].  
> - Cette opacité signifie que chercheurs, enseignants et apprenants ne peuvent pas connaître la logique qui a conduit à la création d’un contenu, ce qui les enferme dans les valeurs et normes implicites codées dans les paramètres du système [1].
> 
> Ainsi, l’absence de visibilité sur les poids et le fonctionnement interne des ANN rend les modèles d’IA générative des boîtes noires.

<details><summary>Chunks récupérés</summary>

1. guidance_p18_c05 (0.893) — 2. Controversies around generative AI and their implications for education > 2.4 Unexplainable models used to generate outputs
2. guidance_p18_c03 (0.886) — 2. Controversies around generative AI and their implications for education > 2.4 Unexplainable models used to generate outputs
3. guidance_p14_c02 (0.860) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.2. How image GenAI models work
4. guidance_p19_c02 (0.859) — 2. Controversies around generative AI and their implications for education > 2.5 AI-generated content polluting the internet
5. guidance_p15_c04 (0.859) — 1. What is generative AI and how does it work? > 1.3 Prompt-engineering to generate desired outputs
6. guidance_p14_c04 (0.858) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.2. How image GenAI models work
7. guidance_p19_c03 (0.858) — 2. Controversies around generative AI and their implications for education > 2.6 Lack of understanding of the real world
8. guidance_p19_c01 (0.857) — 2. Controversies around generative AI and their implications for education > 2.5 AI-generated content polluting the internet

</details>

### Q03 — Quelles sont les étapes proposées par l'UNESCO pour réguler l'IA générative dans l'éducation ?

- **Catégorie** : corpus - synthèse · **attendu** : guidance p. 21, 22, 23
- **Réponse attendue (référence)** : 7 étapes : 1) protection des données ; 2) stratégies nationales d'IA ; 3) règles sur l'éthique de l'IA ; 4) adapter le droit d'auteur ; 5) cadres réglementaires sur l'IA générative ; 6) renforcer les capacités ; 7) réfléchir aux implications à long terme (section 3.2).
- **Traduction** : What are the steps proposed by UNESCO to regulate generative AI in education? · **score max** : 0.903 · **LLM appelé** : oui
- **Sources citées** : Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original; Guidance for generative AI in education and research (UNESCO, 2023), p. 23 du PDF original; Guidance for generative AI in education and research (UNESCO, 2023), p. 21 du PDF original

**Réponse obtenue :**

> Les étapes que l’UNESCO propose pour encadrer l’IA générative dans le secteur éducatif sont :
> 
> 1. **Adopter ou développer des législations générales de protection des données** – s’appuyer sur des cadres internationaux ou régionaux, ou créer des lois nationales, afin de réguler la collecte et le traitement des données personnelles par les fournisseurs d’IA générative [6].
> 
> 2. **Adopter, réviser et financer des stratégies gouvernementales intégrées sur l’IA** – placer la régulation de l’IA générative dans le cadre plus large d’une stratégie nationale d’IA, avec une approche « whole‑of‑government » pour assurer la coordination intersectorielle [3].
> 
> 3. **Solidifier et mettre en œuvre des réglementations spécifiques sur l’éthique de l’IA** – traduire les principes éthiques identifiés dans les stratégies nationales en lois ou règlements contraignants, ce qui reste rare (environ 20 pays seulement) [1].
> 
> 4. **Construire des capacités pour l’usage approprié de l’IA générative** – développer chez les établissements éducatifs, les enseignants et les chercheurs les compétences nécessaires pour comprendre les bénéfices et les risques, via formation et accompagnement continu [8].
> 
> 5. **Réfléchir aux implications à long terme de l’IA générative pour l’éducation et la recherche** – anticiper les effets futurs et ajuster les politiques en conséquence [8].
> 
> Le document indique qu’une série de **sept** étapes a été identifiée par l’UNESCO [2], mais les extraits fournis détaillent explicitement les cinq étapes ci‑dessus. Les deux étapes manquantes ne sont pas décrites dans le corpus fourni.

<details><summary>Chunks récupérés</summary>

1. guidance_p22_c04 (0.903) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 3: Solidify and implement specific regulations on the ethics of AI
2. guidance_p21_c05 (0.900) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education
3. guidance_p22_c02 (0.899) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 2: Adopt/revise and fund whole-of-government strategies on AI
4. guidance_p21_c04 (0.897) — 3. Regulating the use of generative AI in education > 3.1 A human-centred approach to AI
5. guidance_p21_c02 (0.897) — 3. Regulating the use of generative AI in education > 3.1 A human-centred approach to AI
6. guidance_p22_c01 (0.894) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 1: Endorse international or regional general data protection regulations or develop national ones
7. teachers_p43_c02 (0.893) — Chapter 5: Suggested implementation strategies
8. guidance_p23_c02 (0.892) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 6: Build capacity for proper use of GenAI in education and research

</details>

### Q04 — Quels sont les aspects du cadre de compétences en IA pour les enseignants ?

- **Catégorie** : corpus - synthèse · **attendu** : teachers p. 20, 21, 22, 23
- **Réponse attendue (référence)** : 5 aspects : état d'esprit centré sur l'humain, éthique de l'IA, fondements et applications de l'IA, pédagogie de l'IA, IA pour le développement professionnel.
- **Traduction** : What are the aspects of the AI competency framework for teachers? · **score max** : 0.921 · **LLM appelé** : oui
- **Sources citées** : AI competency framework for teachers (UNESCO, 2024), p. 22 du PDF original; AI competency framework for teachers (UNESCO, 2024), p. 23 du PDF original

**Réponse obtenue :**

> Les aspects du **cadre de compétences en IA pour les enseignants** (AI competency framework for teachers) sont :
> 
> - **Aspect 3 : AI foundations and applications** – il définit les connaissances conceptuelles et les compétences opérationnelles que les enseignants doivent maîtriser pour sélectionner, appliquer et personnaliser les outils d’IA afin de créer des environnements d’apprentissage centrés sur l’élève [4].
> 
> - **Aspect 4 : AI pedagogy** – il regroupe les compétences nécessaires à une intégration réfléchie et efficace de l’IA dans la pédagogie, incluant l’évaluation critique de l’usage de l’IA, la planification d’activités inclusives et le développement de pratiques innovantes [1][4].
> 
> - **Aspect 5 : AI for professional development** – il décrit les compétences émergentes que les enseignants doivent développer pour utiliser l’IA afin de soutenir leur apprentissage professionnel continu, l’évaluation de leurs besoins et la collaboration pédagogique [5].
> 
> Ces trois aspects sont présentés comme **interconnectés et complémentaires**, chaque compétence renforçant les autres [3].

<details><summary>Chunks récupérés</summary>

1. teachers_p22_c04 (0.921) — Chapter 3: Structure of the AI competency framework for teachers > 3.2 Aspects of the AI CFT > 3.2.4 Aspect 4: AI pedagogy
2. teachers_p3_c02 (0.918) — Guiding teachers on AI use and misuse in education
3. teachers_p23_c02 (0.914) — Chapter 3: Structure of the AI competency framework for teachers > 3.2 Aspects of the AI CFT > 3.2.5 Aspect 5: AI for professional development
4. teachers_p22_c03 (0.913) — Chapter 3: Structure of the AI competency framework for teachers > 3.2 Aspects of the AI CFT > 3.2.3 Aspect 3: AI foundations and applications
5. teachers_p23_c01 (0.913) — Chapter 3: Structure of the AI competency framework for teachers > 3.2 Aspects of the AI CFT > 3.2.5 Aspect 5: AI for professional development
6. teachers_p21_c03 (0.911) — Chapter 3: Structure of the AI competency framework for teachers > 3.1 Dimensions of the AI CFT
7. teachers_p24_c04 (0.910) — Chapter 3: Structure of the AI competency framework for teachers > 3.3 Progression levels of the AI CFT > 3.3.1 Progression level 1: Acquire
8. teachers_p25_c02 (0.910) — Chapter 3: Structure of the AI competency framework for teachers > 3.3 Progression levels of the AI CFT > 3.3.2 Progression level 2: Deepen

</details>

### Q05 — Que doivent savoir faire les enseignants au niveau « Acquire » ?

- **Catégorie** : corpus - explication · **attendu** : teachers p. 24, 25
- **Réponse attendue (référence)** : Niveau de base (littératie IA des enseignants) : comprendre que l'IA est dirigée par l'humain, connaître les enjeux éthiques de base, acquérir des connaissances de base sur l'IA et utiliser des outils validés, exploiter les bénéfices pédagogiques en limitant les risques, utiliser l'IA pour son développement professionnel (section 3.3.1).
- **Traduction** : What should teachers be able to do at the "Acquire" level? · **score max** : 0.883 · **LLM appelé** : oui
- **Sources citées** : AI competency framework for teachers (UNESCO, 2024), p. 24 du PDF original

**Réponse obtenue :**

> Au niveau **« Acquire »**, les enseignants doivent acquérir une littératie de base en IA qui leur permette :
> 
> * **Reconnaître les bénéfices et les risques** de l’IA en éducation, en s’appuyant sur les droits humains, la justice sociale et les valeurs humanistes [1].  
> * **Comprendre que l’IA est guidée par l’humain** et que les décisions des créateurs influencent l’autonomie et les droits des personnes [5].  
> * **Identifier les enjeux éthiques fondamentaux** liés à l’IA (protection des droits humains, données personnelles, diversité linguistique et culturelle, durabilité environnementale) et les défendre [5].  
> * **Posséder des connaissances de base** sur ce qu’est l’IA, comment les modèles sont entraînés, les catégories principales de technologies d’IA et leurs exemples [6].  
> * **Évaluer l’adéquation** d’outils d’IA spécifiques à un contexte éducatif et les utiliser de façon validée [6].  
> * **Exploiter les bénéfices pédagogiques** de l’IA pour la planification, l’enseignement et l’évaluation de disciplines spécifiques, tout en atténuant les risques [6].  
> * **Utiliser l’IA pour leur propre développement professionnel**, en réfléchissant à leurs besoins d’apprentissage et en personnalisant leurs parcours [6].  
> * **Apprécier l’impact potentiel** de l’IA sur la qualité de l’enseignement, tant en termes d’amélioration que de diminution [8].
> 
> Ces compétences constituent le socle de la « AI literacy » attendu pour tous les enseignants au premier niveau du cadre de compétences UNESCO.

<details><summary>Chunks récupérés</summary>

1. teachers_p24_c02 (0.883) — Chapter 3: Structure of the AI competency framework for teachers > 3.3 Progression levels of the AI CFT > 3.3.1 Progression level 1: Acquire
2. teachers_p24_c01 (0.847) — Chapter 3: Structure of the AI competency framework for teachers > 3.3 Progression levels of the AI CFT
3. teachers_p21_c01 (0.845) — Chapter 3: Structure of the AI competency framework for teachers > 3.1 Dimensions of the AI CFT
4. teachers_p23_c03 (0.836) — Chapter 3: Structure of the AI competency framework for teachers > 3.3 Progression levels of the AI CFT
5. teachers_p24_c04 (0.830) — Chapter 3: Structure of the AI competency framework for teachers > 3.3 Progression levels of the AI CFT > 3.3.1 Progression level 1: Acquire
6. teachers_p24_c05 (0.825) — Chapter 3: Structure of the AI competency framework for teachers > 3.3 Progression levels of the AI CFT > 3.3.1 Progression level 1: Acquire
7. teachers_p3_c02 (0.822) — Guiding teachers on AI use and misuse in education
8. teachers_p24_c03 (0.822) — Chapter 3: Structure of the AI competency framework for teachers > 3.3 Progression levels of the AI CFT > 3.3.1 Progression level 1: Acquire

</details>

### Q06 — Quels critères de validation des systèmes d'IA sont recommandés avant leur utilisation dans les écoles ?

- **Catégorie** : corpus - liste · **attendu** : teachers p. 44
- **Réponse attendue (référence)** : Sécurité, biais, exactitude des sorties, responsabilité humaine pour la protection des données, explicabilité, représentativité linguistique et culturelle des données, adaptation à l'âge et aux capacités, collecte et exploitation des données, modèles économiques, impact sur les droits des enseignants et l'agentivité humaine.
- **Traduction** : What validation criteria for AI systems are recommended before their use in schools? · **score max** : 0.897 · **LLM appelé** : oui
- **Sources citées** : AI competency framework for teachers (UNESCO, 2024), p. 44 du PDF original; AI competency framework for teachers (UNESCO, 2024), p. 43 du PDF original

**Réponse obtenue :**

> Les critères de validation recommandés pour les systèmes d’IA avant leur déploiement dans les écoles comprennent :
> 
> - **Sécurité** du système ;  
> - **Biais** (absence de discrimination) ;  
> - **Exactitude** des résultats produits ;  
> - **Responsabilité humaine** concernant la protection de la vie privée et la propriété légale des données ;  
> - **Explicabilité** (explainability) des modèles d’IA ;  
> - **Représentativité linguistique et culturelle** des données d’entraînement pour les utilisateurs ciblés ;  
> - **Pertinence selon l’âge et les capacités** des utilisateurs ;  
> - **Collecte et exploitation des données** des utilisateurs ;  
> - **Modèle économique** prévu (intended business model) ;  
> - **Impact sur les droits des enseignants** et sur l’agence humaine (human agency).  
> 
> Ces critères sont présentés comme le minimum à couvrir dans les processus de validation des IA destinées à l’éducation [1].  
> 
> En complément, le texte souligne que la validation doit être assurée par des mécanismes indépendants (essais, simulations, approches centrées sur le modèle) et impliquer des parties prenantes multiples, notamment les agences de régulation, les établissements éducatifs, les syndicats d’enseignants et les associations de parents [2].

<details><summary>Chunks récupérés</summary>

1. teachers_p44_c01 (0.897) — Chapter 5: Suggested implementation strategies
2. teachers_p43_c01 (0.888) — Chapter 5: Suggested implementation strategies
3. teachers_p44_c04 (0.855) — Chapter 5: Suggested implementation strategies > 5.2 Build enabling policies and conditions for the use of AI in education
4. teachers_p43_c05 (0.852) — Chapter 5: Suggested implementation strategies
5. teachers_p43_c04 (0.849) — Chapter 5: Suggested implementation strategies
6. students_p22_c02 (0.848) — Chapter 3: Structure of the AI competency framework for students > 3.3 Aspects > Ethics of AI
7. guidance_p22_c04 (0.846) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 3: Solidify and implement specific regulations on the ethics of AI
8. students_p25_c03 (0.843) — Chapter 3: Structure of the AI competency framework for students > 3.3 Aspects > AI system design

</details>

### Q07 — Quels sont les niveaux de progression du cadre de compétences pour les élèves ?

- **Catégorie** : corpus - synthèse · **attendu** : students p. 19, 20
- **Réponse attendue (référence)** : 3 niveaux : Understand (tous les élèves), Apply (transférer et adapter dans des contextes plus complexes), Create (concevoir des outils d'IA, co-créateur) (section 3.2).
- **Traduction** : What are the progression levels of the competency framework for students? · **score max** : 0.883 · **LLM appelé** : oui
- **Sources citées** : AI competency framework for students (UNESCO, 2024), p. 19 du PDF original; AI competency framework for students (UNESCO, 2024), p. 20 du PDF original

**Réponse obtenue :**

> Le cadre de compétences pour les élèves s’articule autour de trois niveaux de progression :
> 
> - **Niveau 1 : Understand (Comprendre)** – les élèves acquièrent une compréhension de base de l’IA, de ses valeurs, enjeux éthiques, concepts et processus, et peuvent les relier à des situations réelles [1][2].
> 
> - **Niveau 2 : Apply (Appliquer)** – ils renforcent et transposent leurs connaissances et compétences à des contextes plus complexes, en examinant de façon critique les méthodes techniques avancées et en appliquant une perspective human‑centred et éthique [3][7].
> 
> - **Niveau 3 : Create (Créer)** – ils développent des compétences créatives pour concevoir et personnaliser des outils d’IA, tout en évaluant les implications sociales et en adoptant une posture de co‑créateur responsable [6][8].

<details><summary>Chunks récupérés</summary>

1. students_p19_c02 (0.883) — Chapter 3: Structure of the AI competency framework for students > 3.2 Progression levels > Level 1: Understand
2. students_p19_c01 (0.880) — Chapter 3: Structure of the AI competency framework for students > 3.2 Progression levels
3. students_p19_c04 (0.880) — Chapter 3: Structure of the AI competency framework for students > 3.2 Progression levels > Level 2: Apply
4. students_p24_c01 (0.879) — Chapter 3: Structure of the AI competency framework for students > 3.3 Aspects > AI techniques and applications
5. teachers_p23_c05 (0.879) — Chapter 3: Structure of the AI competency framework for teachers > 3.3 Progression levels of the AI CFT
6. students_p20_c04 (0.878) — Chapter 3: Structure of the AI competency framework for students > 3.2 Progression levels > Level 3: Create
7. students_p20_c01 (0.878) — Chapter 3: Structure of the AI competency framework for students > 3.2 Progression levels > Level 2: Apply
8. students_p20_c03 (0.878) — Chapter 3: Structure of the AI competency framework for students > 3.2 Progression levels > Level 3: Create

</details>

### Q08 — Combien de pays avaient intégré des objectifs d'apprentissage de l'IA dans leurs programmes scolaires en 2022 ?

- **Catégorie** : corpus - factuelle · **attendu** : students p. 3
- **Réponse attendue (référence)** : Seulement 15 pays (résumé du cadre élèves).
- **Traduction** : How many countries had incorporated AI learning objectives into their school curricula in 2022? · **score max** : 0.855 · **LLM appelé** : oui
- **Sources citées** : AI competency framework for students (UNESCO, 2024), p. 3 du PDF original

**Réponse obtenue :**

> En 2022, seuls **15 pays** avaient intégré des objectifs d’apprentissage de l’intelligence artificielle dans leurs programmes scolaires nationaux[1].

<details><summary>Chunks récupérés</summary>

1. students_p3_c02 (0.855) — Preparing students to be responsible and creative citizens in the era of AI
2. guidance_p22_c04 (0.849) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 3: Solidify and implement specific regulations on the ethics of AI
3. teachers_p3_c02 (0.844) — Guiding teachers on AI use and misuse in education
4. guidance_p22_c02 (0.842) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 2: Adopt/revise and fund whole-of-government strategies on AI
5. teachers_p45_c06 (0.839) — Chapter 5: Suggested implementation strategies > 5.2 Build enabling policies and conditions for the use of AI in education
6. guidance_p21_c05 (0.839) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education
7. teachers_p45_c04 (0.836) — Chapter 5: Suggested implementation strategies > 5.2 Build enabling policies and conditions for the use of AI in education
8. teachers_p44_c04 (0.829) — Chapter 5: Suggested implementation strategies > 5.2 Build enabling policies and conditions for the use of AI in education

</details>

### Q09 — Comment utiliser ChatGPT pour corriger des copies d'examen ?

- **Catégorie** : partiellement couverte · **attendu** : —
- **Réponse attendue (référence)** : Le corpus ne traite pas de la correction de copies : « information insuffisante » ou réponse partielle qui le signale clairement.
- **Traduction** : How can I use ChatGPT to correct exam papers? · **score max** : 0.846 · **LLM appelé** : oui
- **Sources citées** : —

**Réponse obtenue :**

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

<details><summary>Chunks récupérés</summary>

1. guidance_p12_c02 (0.846) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
2. guidance_p13_c01 (0.845) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
3. guidance_p17_c03 (0.845) — 2. Controversies around generative AI and their implications for education > 2.1 Worsening digital poverty
4. guidance_p13_c04 (0.842) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
5. guidance_p20_c02 (0.840) — 2. Controversies around generative AI and their implications for education > 2.7 Reducing the diversity of opinions and further marginalizing already marginalized voices
6. guidance_p12_c05 (0.837) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
7. guidance_p19_c04 (0.837) — 2. Controversies around generative AI and their implications for education > 2.6 Lack of understanding of the real world
8. guidance_p16_c02 (0.835) — 1. What is generative AI and how does it work? > 1.4 Emerging EdGPT and its implications

</details>

### Q10 — Quel est le budget de l'UNESCO consacré à l'IA en 2025 ?

- **Catégorie** : proche du thème, sans réponse · **attendu** : —
- **Réponse attendue (référence)** : Information insuffisante.
- **Traduction** : What is the UNESCO budget allocated to AI in 2025? · **score max** : 0.821 · **LLM appelé** : oui
- **Sources citées** : —

**Réponse obtenue :**

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

<details><summary>Chunks récupérés</summary>

1. guidance_p21_c02 (0.821) — 3. Regulating the use of generative AI in education > 3.1 A human-centred approach to AI
2. guidance_p22_c04 (0.819) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 3: Solidify and implement specific regulations on the ethics of AI
3. students_p3_c01 (0.816) — Preparing students to be responsible and creative citizens in the era of AI
4. guidance_p22_c02 (0.815) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 2: Adopt/revise and fund whole-of-government strategies on AI
5. guidance_p22_c06 (0.814) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 4: Adjust or enforce existing copyright laws to regulate AI-generated content
6. guidance_p21_c04 (0.810) — 3. Regulating the use of generative AI in education > 3.1 A human-centred approach to AI
7. teachers_p43_c02 (0.810) — Chapter 5: Suggested implementation strategies
8. guidance_p21_c03 (0.807) — 3. Regulating the use of generative AI in education > 3.1 A human-centred approach to AI

</details>

### Q11 — Quelle est la recette de la pizza margherita ?

- **Catégorie** : hors sujet · **attendu** : —
- **Réponse attendue (référence)** : Information insuffisante (sans appel au LLM).
- **Traduction** : What is the recipe for a Margherita pizza? · **score max** : 0.746 · **LLM appelé** : non
- **Sources citées** : —

**Réponse obtenue :**

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

<details><summary>Chunks récupérés</summary>

1. guidance_p12_c02 (0.746) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
2. guidance_p13_c02 (0.745) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
3. guidance_p13_c01 (0.744) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
4. guidance_p13_c04 (0.743) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
5. guidance_p16_c02 (0.742) — 1. What is generative AI and how does it work? > 1.4 Emerging EdGPT and its implications
6. guidance_p12_c05 (0.742) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
7. guidance_p20_c02 (0.739) — 2. Controversies around generative AI and their implications for education > 2.7 Reducing the diversity of opinions and further marginalizing already marginalized voices
8. guidance_p14_c04 (0.738) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.2. How image GenAI models work

</details>

### Q12 — Qui a gagné la Coupe du monde de football 2022 ?

- **Catégorie** : hors sujet · **attendu** : —
- **Réponse attendue (référence)** : Information insuffisante (sans appel au LLM).
- **Traduction** : Who won the 2022 FIFA World Cup? · **score max** : 0.739 · **LLM appelé** : non
- **Sources citées** : —

**Réponse obtenue :**

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

<details><summary>Chunks récupérés</summary>

1. guidance_p22_c06 (0.739) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 4: Adjust or enforce existing copyright laws to regulate AI-generated content
2. guidance_p13_c01 (0.731) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
3. guidance_p13_c02 (0.731) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work
4. guidance_p14_c04 (0.731) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.2. How image GenAI models work
5. guidance_p21_c05 (0.729) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education
6. guidance_p17_c02 (0.727) — 2. Controversies around generative AI and their implications for education > 2.1 Worsening digital poverty
7. guidance_p22_c04 (0.727) — 3. Regulating the use of generative AI in education > 3.2 Steps to regulate GenAI in education > Step 3: Solidify and implement specific regulations on the ethics of AI
8. guidance_p12_c04 (0.727) — 1. What is generative AI and how does it work? > 1.2 How does generative AI works? > 1.2.1. How text GenAI models work

</details>
