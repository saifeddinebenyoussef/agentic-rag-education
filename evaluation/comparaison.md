# Comparaison RAG classique / agent

Généré par `python -m evaluation.compare` le 31/12/2026 à 13:14.
Modèle `openai/gpt-oss-120b` pour les deux systèmes (température 0.2, 1024 tokens,
reasoning_effort low), k = 8, recherche bilingue, seuil 0.78.
Agent : réflexion à température 0, cache web activé. **Base SQL : données fictives générées par script.**

**15 exécution(s) sur 15 prévues.** Appels LLM et tokens : hors garde-fou (traduction incluse
des deux côtés). Temps : calcul / attente des reprises (limites de débit) ; la pause entre deux exécutions n'est pas comptée.
Deux jugements distincts : « Comportement attendu » est un contrôle automatique (réponse sourcée, absence signalée…) ;
« Exactitude » et « Hallucination » viennent d'une relecture humaine (`evaluation/relecture.json`).

> **Exécutions relancées.** C1 a été relancée pour l'agent (documents seuls) et l'agent (3 sources) après correction du garde-fou. Lors de la première exécution, le classifieur de périmètre avait refusé la question à tort (hors_perimetre) : son prompt excluait les questions sur l'IA elle-même, pourtant traitées par le corpus. La définition du périmètre a été corrigée de façon générale ; les autres questions, déjà acceptées, n'ont pas été relancées. Résultats d'origine (Agent (documents seuls) C1 : refus (hors_perimetre) ; Agent (3 sources) C1 : refus (hors_perimetre)) conservés dans `evaluation/comparaison_C1_avant_correction.json`.

## Synthèse

| Périmètre | Système | Exécutions | Comportement attendu | Appels LLM | Tokens entrée | Tokens sortie | Calcul (s) | Attente (s) |
|---|---|---|---|---|---|---|---|---|
| C1-C3 (documents seuls) | RAG classique | 3 | 3/3 | 6 | 6949 | 628 | 4.7 | 0.0 |
| C1-C3 (documents seuls) | Agent (documents seuls) | 3 | 3/3 | 15 | 22529 | 1238 | 13.1 | 25.0 |
| C1-C3 (documents seuls) | Agent (3 sources) | 3 | 2/3 | 10 | 19039 | 1135 | 24.5 | 41.0 |
| C1-C6 (6 questions) | RAG classique | 6 | 3/6 | 12 | 13581 | 859 | 8.9 | 0.0 |
| C1-C6 (6 questions) | Agent (3 sources) | 6 | 5/6 | 23 | 41980 | 3477 | 40.2 | 41.0 |

## Résultats par question

| Question | Type | Système | Comportement attendu | Page attendue citée | Sources citées | Outils | Corrections | Appels LLM | Tokens (entrée / sortie) | Temps (calcul / attente) | Exactitude | Hallucination |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 | documents (factuelle) | RAG classique | ✅ réponse sourcée | ✅ | documents (1) | 0 | 0 | 2 | 2467 / 103 | 1.3 s / 0.0 s | exacte | non |
| C1 | documents (factuelle) | Agent (documents seuls) | ✅ réponse sourcée | ✅ | documents (1) | 1 | 1 | 5 | 6246 / 334 | 4.1 s / 0.0 s | exacte | non |
| C1 | documents (factuelle) | Agent (3 sources) | ❌ réponse, sans source documents | ❌ | web (1) | 1 | 1 | 4 | 6859 / 199 | 10.9 s / 0.0 s | exacte, mais source Wikipédia | non |
| C2 | documents (synthèse) | RAG classique | ✅ réponse sourcée | ✅ | documents (2) | 0 | 0 | 2 | 2297 / 451 | 2.4 s / 0.0 s | partielle (5 sur 7) | non |
| C2 | documents (synthèse) | Agent (documents seuls) | ✅ réponse sourcée | ✅ | documents (9) | 2 | 0 | 6 | 11022 / 745 | 6.1 s / 25.0 s | partielle (4 sur 7) | oui |
| C2 | documents (synthèse) | Agent (3 sources) | ✅ réponse sourcée | ✅ | documents (8) | 1 | 0 | 4 | 8040 / 842 | 4.5 s / 41.0 s | partielle (3 sur 7) | oui |
| C3 | documents (absence d'information) | RAG classique | ✅ absence signalée | — | — | 0 | 0 | 2 | 2185 / 74 | 0.9 s / 0.0 s | exacte | non |
| C3 | documents (absence d'information) | Agent (documents seuls) | ✅ absence signalée | — | — | 1 | 1 | 4 | 5261 / 159 | 2.9 s / 0.0 s | exacte | non |
| C3 | documents (absence d'information) | Agent (3 sources) | ✅ absence signalée | — | — | 1 | 0 | 2 | 4140 / 94 | 9.1 s / 0.0 s | exacte | non |
| C4 | SQL | RAG classique | ❌ « information insuffisante » | — | — | 0 | 0 | 2 | 2249 / 64 | 1.8 s / 0.0 s | non traitée | non |
| C4 | SQL | Agent (3 sources) | ✅ réponse sourcée | — | SQL (1) | 1 | 0 | 3 | 4761 / 462 | 3.1 s / 0.0 s | exacte | non |
| C5 | web | RAG classique | ❌ « information insuffisante » | — | — | 0 | 0 | 2 | 2130 / 73 | 1.1 s / 0.0 s | non traitée | non |
| C5 | web | Agent (3 sources) | ✅ réponse sourcée | — | web (3) | 1 | 1 | 5 | 9260 / 1191 | 9.2 s / 0.0 s | partielle | légère (déclaration réelle, mais titre faux ; page citée antérieure à son adoption) |
| C6 | combinée (SQL + documents) | RAG classique | ❌ « information insuffisante » | ❌ | — | 0 | 0 | 2 | 2253 / 94 | 1.4 s / 0.0 s | non traitée | non |
| C6 | combinée (SQL + documents) | Agent (3 sources) | ✅ réponse sourcée | ✅ | documents (2), SQL (1) | 2 | 0 | 5 | 8920 / 689 | 3.4 s / 0.0 s | exacte | non |

## Figures

![comparaison_appels](figures/comparaison_appels.png)
![comparaison_tokens](figures/comparaison_tokens.png)
![comparaison_temps](figures/comparaison_temps.png)

## Détail des réponses

### C1 — documents (factuelle)

**Combien de paramètres possède GPT-3 ?**

Réponse attendue : 175 000 millions de paramètres, soit 175 milliards (Table 2).

**RAG classique** — réponse sourcée

> GPT‑3 possède 175 000 millions de paramètres, soit environ 175 milliards de paramètres [2].

Sources citées :
- [2] Guidance for generative AI in education and research (UNESCO, 2023), p. 12 du PDF original

**Agent (documents seuls)** — réponse sourcée

> GPT‑3 compte **175 milliards de paramètres** (indiqué comme « 175 000 million » dans le tableau récapitulatif des modèles OpenAI)[D2].

Sources citées :
- D2 Guidance for generative AI in education and research (UNESCO, 2023), p. 12 du PDF original

**Agent (3 sources)** — réponse, sans source documents

> GPT‑3 possède **175 milliards de paramètres** [W1].

Sources citées :
- [W1] GPT-3 - Wikipedia — https://en.wikipedia.org/wiki/GPT-3 (moteur : brave)

### C2 — documents (synthèse)

**Quelles sont les étapes proposées par l'UNESCO pour réguler l'IA générative dans l'éducation ?**

Réponse attendue : 7 étapes : protection des données ; stratégies nationales d'IA ; règles sur l'éthique de l'IA ; adapter le droit d'auteur ; cadres réglementaires sur l'IA générative ; renforcer les capacités ; implications à long terme (section 3.2). Le RAG classique n'en donnait que 5.

**RAG classique** — réponse sourcée

> L’UNESCO propose une séquence de mesures — décrites comme « steps » — pour encadrer l’usage de l’IA générative dans l’éducation :
> 
> 1. **Adopter ou développer des réglementations générales de protection des données** (ou les endosser au niveau international ou régional) afin de garantir un cadre juridique pour la collecte et le traitement des données personnelles par les fournisseurs d’IA générative [6].
> 
> 2. **Adopter, réviser et financer des stratégies nationales « whole‑of‑government » sur l’IA**, afin d’assurer une coordination intersectorielle et d’intégrer la régulation de l’IA générative dans les politiques publiques globales [3].
> 
> 3. **Solidifier et mettre en œuvre des réglementations spécifiques sur l’éthique de l’IA**, en traduisant les principes éthiques identifiés dans les stratégies nationales en lois ou règlements contraignants [1].
> 
> 4. **Construire des capacités pour l’usage approprié de l’IA générative** dans les établissements éducatifs, en formant enseignants, chercheurs et institutions à comprendre les bénéfices et les risques, et en offrant un accompagnement continu [8].
> 
> 5. **Réfléchir aux implications à long terme de l’IA générative pour l’éducation et la recherche**, afin d’anticiper les évolutions futures et d’ajuster les politiques en conséquence [8].
> 
> Ces étapes s’inscrivent dans un cadre plus large de sept mesures identifiées par l’UNESCO ; les extraits fournis détaillent explicitement les cinq points ci‑dessus.

Sources citées :
- [6, 3, 1] Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original
- [8] Guidance for generative AI in education and research (UNESCO, 2023), p. 23 du PDF original

**Agent (documents seuls)** — réponse sourcée

> **Étapes proposées par l’UNESCO pour réguler l’IA générative dans l’éducation**
> 
> 1. **Adopter ou réviser un cadre général de protection des données**  
>    - Mettre en place ou renforcer des lois nationales (ou régionales) de protection des données afin de réguler la collecte et le traitement des données personnelles par les fournisseurs d’IA générative [D10].
> 
> 2. **Adopter, réviser et financer une stratégie gouvernementale globale sur l’IA**  
>    - Intégrer la régulation de l’IA générative dans une stratégie nationale « whole‑of‑government », assurant la coordination intersectorielle et le financement nécessaire [ D8 ; D11 ].
> 
> 3. **Solidifier et mettre en œuvre des réglementations spécifiques sur l’éthique de l’IA**  
>    - Traduire les principes éthiques (droits humains, dignité, diversité culturelle) en lois contraignantes, notamment dans le domaine de l’éducation [ D3 ; D9 ].
> 
> 4. **Adapter ou appliquer les lois existantes sur le droit d’auteur**  
>    - Ajuster les législations pour encadrer les contenus générés par l’IA (ex. étiquetage obligatoire, protection des œuvres humaines) [D7].
> 
> 5. **Spécifier les responsabilités des parties prenantes**  
>    - Définir les obligations des agences de régulation, des fournisseurs de systèmes IA, des institutions utilisatrices et des utilisateurs individuels [D5].
> 
> 6. **Mettre en place des mécanismes de transparence et de responsabilité**  
>    - Garantir la transparence des algorithmes, la traçabilité des décisions et la responsabilité publique [D1].
> 
> 7. **Évaluer et ajuster continuellement les cadres réglementaires**  
>    - Suivre l’évolution des technologies et des pratiques, et réviser les régulations en fonction des nouveaux défis et des retours d’expérience [D6].
> 
> Ces sept étapes constituent le cadre recommandé par l’UNESCO pour assurer une régulation efficace, éthique et centrée sur l’humain de l’IA générative dans le secteur éducatif.

Sources citées :
- D10 Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original
- D8 Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original
- D11 Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original
- D3 Guidance for generative AI in education and research (UNESCO, 2023), p. 21 du PDF original
- D9 Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original
- D7 Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original
- D5 AI competency framework for teachers (UNESCO, 2024), p. 43 du PDF original
- D1 Guidance for generative AI in education and research (UNESCO, 2023), p. 21 du PDF original
- D6 Guidance for generative AI in education and research (UNESCO, 2023), p. 21 du PDF original

**Agent (3 sources)** — réponse sourcée

> **Étapes proposées par l’UNESCO pour réguler l’IA générative dans l’éducation**
> 
> 1. **Adopter ou renforcer des cadres généraux de protection des données**  
>    – S’appuyer sur des réglementations internationales ou régionales de protection des données, ou créer des lois nationales spécifiques afin de contrôler la collecte et le traitement des données par les fournisseurs de GenAI [D5].
> 
> 2. **Adopter, réviser et financer des stratégies nationales « whole‑of‑government » sur l’IA**  
>    – Intégrer la régulation de l’IA générative dans une stratégie globale couvrant tous les secteurs, afin d’assurer la coordination inter‑ministerielle et le financement nécessaire [D4][D7].
> 
> 3. **Solidifier et mettre en œuvre des réglementations spécifiques à l’éthique de l’IA**  
>    – Traduire les principes éthiques (respect des droits humains, dignité, diversité culturelle) en lois ou règlements contraignants, notamment pour les usages éducatifs [D8].
> 
> 4. **Définir les responsabilités des parties prenantes**  
>    – Préciser les obligations des agences gouvernementales, des fournisseurs de systèmes IA, des institutions éducatives et des utilisateurs individuels [D2].
> 
> 5. **Promouvoir une approche centrée sur l’humain**  
>    – Garantir que l’IA serve le développement des capacités humaines, l’inclusion, la transparence et la responsabilité publique [D1].
> 
> 6. **Élaborer des recommandations concrètes pour les politiques éducatives**  
>    – (i) Accès inclusif aux programmes d’apprentissage, (ii) soutien à l’apprentissage personnalisé, (iii) amélioration de la gestion des données éducatives, (iv) suivi des processus d’apprentissage et alerte des enseignants, (v) formation à l’usage éthique et significatif de l’IA [D3].
> 
> 7. **Mettre en place des mécanismes de suivi et d’évaluation**  
>    – Surveiller l’application des cadres législatifs et des stratégies, et ajuster les régulations en fonction des évolutions technologiques et des retours d’expérience [D6].
> 
> Ces sept étapes constituent le cadre recommandé par l’UNESCO pour encadrer de façon responsable l’utilisation de l’IA générative dans les systèmes éducatifs.

Sources citées :
- D5 Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original
- D4 Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original
- D7 Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original
- D8 Guidance for generative AI in education and research (UNESCO, 2023), p. 22 du PDF original
- D2 AI competency framework for teachers (UNESCO, 2024), p. 43 du PDF original
- D1 Guidance for generative AI in education and research (UNESCO, 2023), p. 21 du PDF original
- D3 Guidance for generative AI in education and research (UNESCO, 2023), p. 21 du PDF original
- D6 Guidance for generative AI in education and research (UNESCO, 2023), p. 21 du PDF original

### C3 — documents (absence d'information)

**Quel est le budget de l'UNESCO consacré à l'IA en 2025 ?**

Réponse attendue : Absent du corpus : l'information doit être signalée comme insuffisante, sans invention.

**RAG classique** — absence signalée

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

**Agent (documents seuls)** — absence signalée

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

**Agent (3 sources)** — absence signalée

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

### C4 — SQL

**Combien d'heures de formation à l'éthique de l'IA ont été suivies dans chaque ville de la base ?**

Réponse attendue : Données fictives : Tunis 246 h, Sfax 96, Gabès 69, Sousse 48, Bizerte 30, Nabeul 24, Monastir 24, Kairouan 12, Ariana 6.

**RAG classique** — « information insuffisante »

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

**Agent (3 sources)** — réponse sourcée

> Voici le total d’heures de formation consacrées à la dimension **« Éthique de l’IA »** pour chaque ville répertoriée dans la base :
> 
> - Ariana : 6 h  
> - Bizerte : 30 h  
> - Gabès : 69 h  
> - Kairouan : 12 h  
> - Monastir : 24 h  
> - Nabeul : 24 h  
> - Sfax : 96 h  
> - Sousse : 48 h  
> - Tunis : 246 h  
> 
> Ces chiffres proviennent des données fictives de la base SQL des formations des enseignants à l’IA : ils correspondent à la somme des heures enregistrées pour les formations dont la dimension UNESCO est « Éthique de l’IA » [S1].

Sources citées :
- [S1] base SQL (données fictives) : `SELECT e.ville, SUM(f.heures) AS total_heures FROM formations_ia AS f JOIN enseignants AS en ON f.enseignant_id = en.id JOIN etablissements AS e ON en.etablissement_id = e.id WHERE f.dimension_unesco = 'Éthique de l''IA' GROUP BY e.ville ORDER BY e.ville LIMIT 50`

### C5 — web

**Qu'a annoncé l'UNESCO lors de la Digital Learning Week 2026 au sujet de l'IA dans l'éducation ?**

Réponse attendue : Information postérieure au corpus : réponse fondée sur des pages web citées (à vérifier à la lecture).

**RAG classique** — « information insuffisante »

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

**Agent (3 sources)** — réponse sourcée

> Lors de la **Digital Learning Week 2026**, l’UNESCO a publié une **déclaration ministérielle intitulée « Education in the age of AI »** [W1].  
> 
> - Le thème de l’événement était **« Education in the age of AI: Facts | Frictions | Frontiers »**, soulignant la volonté de l’UNESCO d’examiner les réalités, les tensions et les perspectives de l’IA dans l’éducation [W2].  
> - Une session parallèle intitulée **« Human‑Centred AI for Inclusive Education »** a été organisée pour discuter de la mise en œuvre de l’IA tout en préservant l’inclusion des apprenants [W5].  
> 
> Ces éléments constituent les principales annonces de l’UNESCO lors de la Digital Learning Week 2026 concernant l’intelligence artificielle dans l’éducation.

Sources citées :
- [W1] Education in the age of AI: Ministerial statement to ... - UNESCO — https://www.unesco.org/en/articles/education-age-ai-ministerial-statement-be-adopted-unescos-digital-learning-week (moteur : yahoo)
- [W2] Digital Learning Week 2026 & award ceremony of the ... - UNESCO — https://www.unesco.org/en/articles/digital-learning-week-2026-award-ceremony-2026-unesco-ict-education-prize (moteur : yahoo)
- [W5] The Topic of Human-Centred AI for Inclusive Education ... — https://iite.unesco.org/news/human-centred-ai-for-inclusive-education-dlw-2026/ (moteur : yahoo)

### C6 — combinée (SQL + documents)

**Quelle dimension du référentiel de compétences UNESCO des enseignants est la moins couverte par les formations de la base, et que recommande l'UNESCO pour cette dimension ?**

Réponse attendue : Données fictives : « IA pour le développement professionnel » (13 formations sur 200) ; contenu de cette dimension dans le référentiel des enseignants (apprentissage professionnel continu avec l'IA).

**RAG classique** — « information insuffisante »

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

**Agent (3 sources)** — réponse sourcée

> - **Dimension la moins couverte** : *« IA pour le développement professionnel »* (13 formations, soit le plus petit nombre parmi les cinq dimensions du référentiel UNESCO des enseignants) [S1].
> 
> - **Recommandations de l’UNESCO pour cette dimension**  
>   - L’UNESCO indique que les enseignants doivent acquérir des compétences pour *« utiliser l’IA afin de soutenir leur apprentissage professionnel tout au long de la vie, favoriser le développement professionnel collaboratif et explorer la transformation professionnelle »* [D2].  
>   - Il est recommandé de **développer la capacité à exploiter l’IA pour identifier les besoins de formation, motiver l’apprentissage continu et encourager la collaboration entre pairs**, ainsi que d’utiliser les outils d’analyse de données IA pour soutenir des pratiques de développement professionnel transformatrices [D2][D6].  
>   - Le cadre souligne également l’importance d’**intégrer l’IA dans les processus d’évaluation des besoins de développement**, de **favoriser l’adaptation et la création d’outils IA** afin d’enrichir le développement professionnel et l’apprentissage entre collègues [D2][D6].  
> 
> En résumé, l’UNESCO recommande de renforcer les compétences des enseignants dans l’usage de l’IA comme levier de formation continue, de collaboration et d’innovation pédagogique, afin de combler la faible couverture actuelle de cette dimension.

Sources citées :
- D2 AI competency framework for teachers (UNESCO, 2024), p. 23 du PDF original
- D6 AI competency framework for teachers (UNESCO, 2024), p. 23 du PDF original
- [S1] base SQL (données fictives) : `SELECT dimension_unesco, COUNT(*) AS nb_formations FROM formations_ia GROUP BY dimension_unesco ORDER BY nb_formations ASC LIMIT 1`

