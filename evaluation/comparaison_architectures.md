# Architecture 1 (Single Agent) contre architecture 2 (multi-agent)

Généré par `python -m evaluation.compare_archi` le 31/12/2026 à 13:14.
Modèle `openai/gpt-oss-120b`, mêmes réglages, garde-fous, outils, limites et cache web pour les deux architectures.
Single Agent : résultats repris de `evaluation.compare`. **Base SQL : données fictives générées par script.**

**3 question(s) comparée(s) sur 6** : C2, C5, C6. Appels et tokens : hors garde-fou, traduction incluse.
« Web en cache » : recherches web servies par le cache ; une requête formulée autrement par l'autre architecture n'y est pas.
Deux jugements distincts : « Comportement attendu » est un contrôle automatique (réponse sourcée, absence signalée…) ;
« Exactitude » et « Hallucination » viennent d'une relecture humaine (`evaluation/relecture.json`).

> **Exécutions relancées.** C1 a été relancée pour l'agent (documents seuls) et l'agent (3 sources) après correction du garde-fou. Lors de la première exécution, le classifieur de périmètre avait refusé la question à tort (hors_perimetre) : son prompt excluait les questions sur l'IA elle-même, pourtant traitées par le corpus. La définition du périmètre a été corrigée de façon générale ; les autres questions, déjà acceptées, n'ont pas été relancées. Résultats d'origine (Agent (documents seuls) C1 : refus (hors_perimetre) ; Agent (3 sources) C1 : refus (hors_perimetre)) conservés dans `evaluation/comparaison_C1_avant_correction.json`.

## Synthèse (questions communes)

| Système | Questions | Comportement attendu | Appels LLM | Tokens entrée | Tokens sortie | Outils | Corrections | Calcul (s) | Attente (s) |
|---|---|---|---|---|---|---|---|---|---|
| Single Agent | 3 | 3/3 | 14 | 26220 | 2722 | 4 | 1 | 17.1 | 41.0 |
| Multi-agent | 3 | 3/3 | 23 | 27655 | 4695 | 5 | 1 | 21.3 | 96.0 |

## Coût par rôle (questions communes)

| Système | Rôle | Appels LLM | Tokens entrée | Tokens sortie |
|---|---|---|---|---|
| Single Agent | agent | 8 | 19909 | 1744 |
| Single Agent | traduction | 2 | 243 | 62 |
| Single Agent | reflexion | 4 | 6068 | 916 |
| Multi-agent | planificateur | 3 | 1737 | 487 |
| Multi-agent | spécialiste documents | 5 | 10798 | 1019 |
| Multi-agent | traduction | 3 | 366 | 116 |
| Multi-agent | synthèse | 4 | 4231 | 1357 |
| Multi-agent | reflexion | 4 | 6142 | 1269 |
| Multi-agent | spécialiste web | 2 | 1842 | 269 |
| Multi-agent | spécialiste SQL | 2 | 2539 | 178 |

## Résultats par question

| Question | Système | Comportement attendu | Page attendue citée | Sources citées | Outils | Web en cache | Corrections | Appels LLM | Tokens (entrée / sortie) | Temps (calcul / attente) | Exactitude | Hallucination |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 | Single Agent | ❌ réponse, sans source documents | ❌ | web (1) | 1 | 0/1 | 1 | 4 | 6859 / 199 | 10.9 s / 0.0 s | exacte, mais source Wikipédia | non |
| C2 | Single Agent | ✅ réponse sourcée | ✅ | documents (8) | 1 | — | 0 | 4 | 8040 / 842 | 4.5 s / 41.0 s | partielle (3 sur 7) | oui |
| C2 | Multi-agent | ✅ réponse sourcée | ✅ | documents (5) | 2 | — | 1 | 10 | 14599 / 2396 | 9.2 s / 56.0 s | partielle (4 sur 7) | non (3 étapes signalées manquantes) |
| C3 | Single Agent | ✅ absence signalée | — | — | 1 | 0/1 | 0 | 2 | 4140 / 94 | 9.1 s / 0.0 s | exacte | non |
| C4 | Single Agent | ✅ réponse sourcée | — | SQL (1) | 1 | — | 0 | 3 | 4761 / 462 | 3.1 s / 0.0 s | exacte | non |
| C5 | Single Agent | ✅ réponse sourcée | — | web (3) | 1 | 0/1 | 1 | 5 | 9260 / 1191 | 9.2 s / 0.0 s | partielle | légère (déclaration réelle, mais titre faux ; page citée antérieure à son adoption) |
| C5 | Multi-agent | ✅ réponse sourcée | — | web (2) | 1 | 1/1 | 0 | 5 | 4033 / 921 | 4.4 s / 0.0 s | partielle | légère (déclaration réelle, mais titre faux) |
| C6 | Single Agent | ✅ réponse sourcée | ✅ | documents (2), SQL (1) | 2 | — | 0 | 5 | 8920 / 689 | 3.4 s / 0.0 s | exacte | non |
| C6 | Multi-agent | ✅ réponse sourcée | ✅ | documents (3), SQL (1) | 2 | — | 0 | 8 | 9023 / 1378 | 7.6 s / 40.0 s | exacte | non |

## Figures

![archi_appels](figures/archi_appels.png)
![archi_tokens](figures/archi_tokens.png)
![archi_temps](figures/archi_temps.png)

## Détail des réponses

### C1 — documents (factuelle)

**Combien de paramètres possède GPT-3 ?**

Réponse attendue : 175 000 millions de paramètres, soit 175 milliards (Table 2).

**Single Agent** — réponse, sans source documents (exécution du 2026-12-31T12:53:33)

> GPT‑3 possède **175 milliards de paramètres** [W1].

### C2 — documents (synthèse)

**Quelles sont les étapes proposées par l'UNESCO pour réguler l'IA générative dans l'éducation ?**

Réponse attendue : 7 étapes : protection des données ; stratégies nationales d'IA ; règles sur l'éthique de l'IA ; adapter le droit d'auteur ; cadres réglementaires sur l'IA générative ; renforcer les capacités ; implications à long terme (section 3.2). Le RAG classique n'en donnait que 5.

**Single Agent** — réponse sourcée (exécution du 2026-12-31T12:45:46)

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

**Multi-agent** — réponse sourcée (exécution du 2026-12-31T13:05:04)

Plan : 1. Documents : Quelles sont les étapes ou les recommandations clés présentées dans le guide de l'IA générative en éducation de l'UNESCO pour encadrer et réguler son usage dans les établissements scolaires?

> L’UNESCO propose aux gouvernements un processus en **sept étapes** pour encadrer et réguler l’usage de l’IA générative dans l’éducation :
> 
> 1. **Adopter ou créer des lois de protection des données** (réglementations internationales, régionales ou nationales) [D9][D10][D4]  
> 2. **Élaborer et financer une stratégie nationale globale d’IA** (whole‑of‑government) [D9][D10][D4]  
> 3. *Étape non détaillée dans les extraits fournis* [D9][D10][D4]  
> 4. *Étape non détaillée dans les extraits fournis* [D9][D10][D4]  
> 5. *Étape non détaillée dans les extraits fournis* [D9][D10][D4]  
> 6. **Développer les compétences des établissements, des enseignants et des chercheurs pour l’usage approprié de l’IA générative** [D9][D10][D4]  
> 7. **Réfléchir aux implications à long terme de l’IA générative pour l’éducation et la recherche** [D9][D10][D4]
> 
> Ces étapes s’inscrivent dans une **approche centrée sur l’humain**, conformément à la Recommandation UNESCO 2021 sur l’éthique de l’IA, afin d’assurer transparence, responsabilité publique et respect des droits humains [D3]. Le guide insiste également sur la **définition claire des responsabilités** (gouvernements, fournisseurs d’IA, institutions utilisatrices, utilisateurs) [D5].

### C3 — documents (absence d'information)

**Quel est le budget de l'UNESCO consacré à l'IA en 2025 ?**

Réponse attendue : Absent du corpus : l'information doit être signalée comme insuffisante, sans invention.

**Single Agent** — absence signalée (exécution du 2026-12-31T12:46:59)

> Je ne dispose pas d'informations suffisantes dans le corpus pour répondre à cette question.

### C4 — SQL

**Combien d'heures de formation à l'éthique de l'IA ont été suivies dans chaque ville de la base ?**

Réponse attendue : Données fictives : Tunis 246 h, Sfax 96, Gabès 69, Sousse 48, Bizerte 30, Nabeul 24, Monastir 24, Kairouan 12, Ariana 6.

**Single Agent** — réponse sourcée (exécution du 2026-12-31T12:47:43)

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

### C5 — web

**Qu'a annoncé l'UNESCO lors de la Digital Learning Week 2026 au sujet de l'IA dans l'éducation ?**

Réponse attendue : Information postérieure au corpus : réponse fondée sur des pages web citées (à vérifier à la lecture).

**Single Agent** — réponse sourcée (exécution du 2026-12-31T12:48:34)

> Lors de la **Digital Learning Week 2026**, l’UNESCO a publié une **déclaration ministérielle intitulée « Education in the age of AI »** [W1].  
> 
> - Le thème de l’événement était **« Education in the age of AI: Facts | Frictions | Frontiers »**, soulignant la volonté de l’UNESCO d’examiner les réalités, les tensions et les perspectives de l’IA dans l’éducation [W2].  
> - Une session parallèle intitulée **« Human‑Centred AI for Inclusive Education »** a été organisée pour discuter de la mise en œuvre de l’IA tout en préservant l’inclusion des apprenants [W5].  
> 
> Ces éléments constituent les principales annonces de l’UNESCO lors de la Digital Learning Week 2026 concernant l’intelligence artificielle dans l’éducation.

**Multi-agent** — réponse sourcée (exécution du 2026-12-31T13:05:28)

Plan : 1. Web : Quelles sont les annonces et déclarations officielles de l'UNESCO lors de la Digital Learning Week 2026 au sujet de l'IA dans l'éducation ?

> Lors de la Digital Learning Week 2026, l’UNESCO a présenté une « Ministerial statement » intitulée *Education in the age of AI*, rappelant la publication du premier guide sur l’IA générative en éducation (2023) ainsi que les deux cadres de compétences en IA pour élèves et enseignants (2024), afin de promouvoir une utilisation sûre, éthique, inclusive et responsable de l’IA [W1].  
> Le même jour, les ministres de l’Éducation ont appelé à ce que l’éducation demeure un bien commun à l’ère de l’IA, en soulignant :  
> 
> - les enjeux de sécurité et de souveraineté de l’IA,  
> - le rôle central de l’apprentissage humain,  
> - l’autonomie des enseignants,  
> - l’importance de l’enseignement supérieur,  
> - la nécessité d’une gouvernance délibérative [W2].

### C6 — combinée (SQL + documents)

**Quelle dimension du référentiel de compétences UNESCO des enseignants est la moins couverte par les formations de la base, et que recommande l'UNESCO pour cette dimension ?**

Réponse attendue : Données fictives : « IA pour le développement professionnel » (13 formations sur 200) ; contenu de cette dimension dans le référentiel des enseignants (apprentissage professionnel continu avec l'IA).

**Single Agent** — réponse sourcée (exécution du 2026-12-31T12:49:18)

> - **Dimension la moins couverte** : *« IA pour le développement professionnel »* (13 formations, soit le plus petit nombre parmi les cinq dimensions du référentiel UNESCO des enseignants) [S1].
> 
> - **Recommandations de l’UNESCO pour cette dimension**  
>   - L’UNESCO indique que les enseignants doivent acquérir des compétences pour *« utiliser l’IA afin de soutenir leur apprentissage professionnel tout au long de la vie, favoriser le développement professionnel collaboratif et explorer la transformation professionnelle »* [D2].  
>   - Il est recommandé de **développer la capacité à exploiter l’IA pour identifier les besoins de formation, motiver l’apprentissage continu et encourager la collaboration entre pairs**, ainsi que d’utiliser les outils d’analyse de données IA pour soutenir des pratiques de développement professionnel transformatrices [D2][D6].  
>   - Le cadre souligne également l’importance d’**intégrer l’IA dans les processus d’évaluation des besoins de développement**, de **favoriser l’adaptation et la création d’outils IA** afin d’enrichir le développement professionnel et l’apprentissage entre collègues [D2][D6].  
> 
> En résumé, l’UNESCO recommande de renforcer les compétences des enseignants dans l’usage de l’IA comme levier de formation continue, de collaboration et d’innovation pédagogique, afin de combler la faible couverture actuelle de cette dimension.

**Multi-agent** — réponse sourcée (exécution du 2026-12-31T13:06:36)

Plan : 1. SQL : Dans la base SQL des formations des enseignants à l'IA, quelle dimension du référentiel de compétences UNESCO des enseignants (décrit dans les publications UNESCO) présente le plus faible taux de couverture (nombre de formations ou pourcentage d'enseignants formés) ? | 2. Documents : Dans le guide de l'IA générative en éducation et le référentiel de compétences IA des enseignants de l'UNESCO, quelle recommandation est faite pour la dimension identifiée comme la moins couverte par les formations ?

> - **Dimension la moins couverte** : « IA pour le développement professionnel » est la dimension du référentiel UNESCO des compétences IA des enseignants qui présente le plus faible taux de couverture, avec seulement **13 formations** enregistrées dans la base (données fictives) [S1].
> 
> - **Recommandations de l’UNESCO pour cette dimension** :
>   - Fournir aux enseignants des **guidances et des ressources** leur permettant d’utiliser l’IA afin d’identifier leurs besoins d’apprentissage professionnel, de stimuler leur motivation à l’apprentissage tout au long de la vie et de favoriser la collaboration professionnelle [D1] ;  
>   - Encourager le **développement de compétences émergentes** pour intégrer l’IA dans leurs pratiques d’enseignement et transformer leur parcours professionnel, en s’appuyant sur l’évaluation des besoins, l’analyse de données et la création de solutions d’apprentissage personnalisées [D1] ;  
>   - Considérer le **développement professionnel continu** comme un levier transversal qui renforce les autres dimensions du cadre (éthique, fondements de l’IA, pédagogie IA, etc.) et qui doit être intégré de façon holistique dans les programmes de formation [D3][D4].

