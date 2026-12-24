# Entretien garanti — Agent IA de candidature automatique

Mini-projet universitaire (Master, Data Science). Application Streamlit qui
automatise une partie de la recherche d'emploi : import du CV, collecte
d'offres, matching explicable, génération de lettres de motivation, suivi
des candidatures, et règle d'arrêt automatique dès qu'un entretien est
obtenu.

## 1. Fonctionnalités

- **Comptes utilisateurs** : inscription, connexion, déconnexion. Mots de
  passe hachés avec `hashlib.pbkdf2_hmac` + sel aléatoire (`secrets`).
  Vérification en temps constant (`hmac.compare_digest`).
- **Profil candidat** : import CV (PDF texte, DOCX, TXT), extraction
  automatique (nom, email, téléphone, ville, compétences, expériences,
  formation, langues), édition et revue par le candidat.
- **Collecte d'offres** : API publiques Arbeitnow + Remotive, plus un jeu
  de démonstration hors-ligne (`data/demo_jobs.json`). Déduplication par
  hash de titre + entreprise + ville.
- **Matching explicable** : score pondéré
  `0.55 × compétences + 0.30 × cosinus TF-IDF + 0.15 × bonus ville`,
  renormalisé à 0.667 / 0.333 (0.30/0.45 et 0.15/0.45) lorsque l'offre ne contient aucune compétence
  identifiable. Chaque score est accompagné d'une explication textuelle.
- **Lettres de motivation** : génération via Groq (Llama 3.1 8B) si
  `LLM_API_KEY` est définie, sinon template Python hors-ligne. Le prompt
  interdit explicitement d'inventer des compétences, expériences ou
  diplômes. Export `.docx`.
- **Suivi des candidatures** : statuts `a_envoyer`, `envoyee`, `reponse`,
  `entretien`, `refus`, tous modifiables dans l'UI.
- **Trois plans d'abonnement simulés** : Free, Pro, Premium. Les limites
  sont appliquées dans la logique métier, pas seulement dans l'interface.
- **Règle d'arrêt automatique** : dès qu'une candidature est marquée
  `entretien`, aucune nouvelle candidature n'est plus possible pour cet
  utilisateur. Le flag est persistant (changer le statut de la candidature
  ne réactive pas l'agent). Un bouton « réinitialiser (démonstration) »
  permet de rejouer la démo.
- **Journal d'activité** : chaque action est tracée par utilisateur.

## 2. Technologies

- **Langage** : Python 3.10+
- **Frontend** : Streamlit
- **Base de données** : SQLite (via `sqlite3` de la bibliothèque standard)
- **Matching** : Python pur (compteur TF, similarité cosinus)
- **Parsing CV** : `pypdf`, `python-docx`, regex
- **Génération** : API Groq (Llama 3.1 8B) + template Python
- **Notebooks** : Jupyter, `pandas`, `matplotlib`
- **Tests** : `unittest` (bibliothèque standard)

## 3. Structure
entretien-garanti/
├── app.py # Interface Streamlit
├── requirements.txt
├── README.md
├── .env.example
├── .gitignore
├── data/
│ └── demo_jobs.json # 18 offres de démonstration
├── src/
│ ├── init.py
│ ├── agent.py # Règles métier (arrêt, plan)
│ ├── ai_generator.py # Lettres IA + template
│ ├── cv_parser.py # Parsing CV (PDF/DOCX/TXT)
│ ├── database.py # Accès SQLite + auth
│ ├── job_collector.py # APIs + démo
│ ├── matcher.py # Score de matching
│ └── plans.py # Configuration des 3 plans
├── notebooks/
│ ├── 01_collecte_et_exploration.ipynb
│ ├── 02_parsing_cv_et_tests.ipynb
│ ├── 03_matching_et_comparaison.ipynb
│ └── 04_lettres_ia_et_agent.ipynb
└── tests/
├── init.py
├── base.py
├── test_auth.py
├── test_cv_parser.py
├── test_matcher.py
└── test_agent.py

text

## 4. Installation

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

python -m pip install -r requirements.txt
```

## 5. Configuration

Copier `.env.example` en `.env` :

```env
LLM_API_KEY=
LLM_MODEL=llama-3.1-8b-instant
```

Sans `LLM_API_KEY`, l'application fonctionne en mode **template uniquement**
(aucune dépendance à un service payant).

## 6. Lancement

```bash
streamlit run app.py
```

Ouvrir l'URL affichée (typiquement http://localhost:8501).

## 7. Premiers pas

1. Créer un compte (plan Free automatique).
2. Onglet **Profil & CV** : importer un CV (PDF/DOCX), vérifier les
   champs extraits.
3. Onglet **Collecte** : cliquer « Jeu de démonstration hors-ligne » pour
   charger les 18 offres sans réseau.
4. Onglet **Matching & Lettres** : consulter le classement, générer une
   lettre, l'éditer, l'enregistrer.
5. Onglet **Candidatures** : suivre les statuts.
6. Onglet **Abonnement** : passer d'un plan à l'autre (simulation).
7. Onglet **Journal** : consulter l'historique des actions.

## 8. Sources d'offres

| Source | Type | Clé requise | Notes |
|---|---|---|---|
| Arbeitnow | API publique | Non | Offres majoritairement européennes |
| Remotive | API publique | Non | Offres remote |
| `data/demo_jobs.json` | Démonstration | Non | 18 offres synthétiques, marquées `source="demo"` |

JobSpy (scraping Indeed/LinkedIn) est conservé dans
`src/job_collector.py:collect_from_jobspy` **uniquement pour les
notebooks**. Il n'est pas exposé dans l'interface, car le scraping
automatisé peut violer les conditions d'utilisation des plateformes
concernées.

## 9. Méthodologie de matching

Pour chaque offre, un score entre 0 et 1 est calculé :

```
score = 0.55 × (skills_matchés / skills_détectés)
      + 0.30 × cosinus_TFIDF(CV, offre)
      + 0.15 × bonus_ville
```

Si l'offre ne contient aucune compétence identifiable dans la liste
`src/cv_parser.py:SKILLS`, le poids compétences est retiré et les deux autres sont renormalisés pour sommer à 1 : `0.30/0.45 ≈ 0.667` (cosinus TF-IDF) et `0.15/0.45 ≈ 0.333` (bonus ville)
pour ne pas pénaliser artificiellement l'offre.

La liste `SKILLS` de `src/cv_parser.py` est l'unique source de vérité,
importée par `src/matcher.py` (`COMMON_SKILLS`).

## 10. Génération de lettres

Deux modes, sélectionnés automatiquement :

| Mode | Condition | Contenu |
|---|---|---|
| `llm` | `LLM_API_KEY` défini **et** plan Pro/Premium | Sortie JSON structurée (lettre + 3 questions) |
| `template` | Sinon (plan Free, pas de clé, ou erreur LLM) | Lettre Python construite à partir du profil + titre + entreprise + description + matched_skills |

Le mode utilisé est affiché à l'utilisateur. Le prompt LLM interdit
explicitement l'invention de compétences, d'expériences et de diplômes.

## 11. Plans d'abonnement

| Plan | Candidatures max | Lettres IA | Préparation entretien |
|---|---:|---|---|
| Free | 5 | Template uniquement | Non |
| Pro | 20 | Oui (Groq + fallback) | Non |
| Premium | 50 | Oui (Groq + fallback) | Oui |

Les limites sont appliquées dans `src/agent.py:_check_plan_limit`. Aucun
paiement réel n'est requis ; le changement de plan depuis l'UI est simulé.

## 12. Règle d'arrêt

Dès qu'une candidature passe au statut `entretien`, le flag
`users.agent_stopped` est mis à `1` et persiste. Toute nouvelle
candidature échoue (`ValueError`) — que l'appel vienne de l'UI ou d'un
script. Modifier ensuite le statut de la candidature ne réactive pas
l'agent. Un bouton « Réinitialiser la règle d'arrêt » est disponible
pour la démonstration.

## 13. Tests

```bash
python -m unittest discover -s tests -v
```

Tests fournis (unittest, aucun appel réseau) :

- `test_auth.py` : inscription, vérification mot de passe, doublons,
  validation d'email, stockage haché.
- `test_cv_parser.py` : parsing TXT, sections expérience/formation,
  CV vide.
- `test_matcher.py` : offre pertinente > hors-profil, offre sans skills
  gérée équitablement, CV vide.
- `test_agent.py` : règle d'arrêt, persistance, isolation entre
  utilisateurs, limites de plan, doublon de candidature, statut invalide.
