# App Flow — Parcours et navigation

**État au :** 21 novembre 2026. Légende : ✅ en service · 🔶 PR ouverte · ⬜ prévu.

## 1. Entrée dans l'application

```text
Navigateur ──► https://onepluche.duckdns.org
                 │
                 ▼
     Cookie d'accès valide ?  ── non ──► lien /?cle=… correct ?
                 │ oui                          │ oui : cookie posé (400 jours),
                 │                              │ redirection vers la même adresse sans la clé
                 │                              │ non : page « Accès sur invitation » (403)
                 ▼                              ▼
              Page demandée  ◄──────────────────┘
```

- Il n'y a **ni compte, ni page de connexion, ni inscription, ni déconnexion** : on entre
  une fois par le lien d'invitation (`https://onepluche.duckdns.org/?cle=…`), et le
  navigateur s'en souvient 400 jours (cookie `onepluche_acces`, `HttpOnly`, `Secure`).
  Le lien marche sur n'importe quelle page (`/besoins?cle=…`).
- Toutes les pages, l'API et `/api/docs` sont fermées sans cookie ; l'API répond alors
  401 en JSON. Restent publics : `/sante` (supervision), `/robots.txt` (interdit tout aux
  robots) et `/static/` (feuille de style et scripts, aucune donnée).
- Révoquer : changer `DEMO_CLE_ACCES` dans `/etc/demographie/env` et redémarrer ; tous les
  cookies distribués deviennent invalides, il faut repartager le nouveau lien.
- La vitrine <https://onepluche.neocities.org> est publique et statique ; elle renvoie vers
  l'appli.

## 2. Carte des pages

```text
/                                  Accueil : texte + une carte par question         🔶
├── /francais                      Qui sont les Français ? (résumé 6 blocs)        🔶 (aujourd'hui sur /)
│   ├── /territoire/FRANCE/{FR|FM} Fiche France, France métropolitaine             ✅
│   ├── /territoire/REG/{code}     Fiche région                                     ✅
│   ├── /territoire/DEP/{code}     Fiche département                                ✅
│   ├── /comparer                  2 à 4 territoires côte à côte                    ⬜
│   ├── /carte                     Carte et classement d'un indicateur              ⬜
│   └── /questions                 Questions guidées de l'appli 1                   ⬜
├── /besoins                       De quoi les Français ont besoin ? vue d'ensemble ✅
│   ├── /besoins/DEP/{code}        Fiche département : thèmes × Accès/Coût/Manque  ✅
│   └── /besoins/theme/{theme}     Carte et classement d'un thème                   ✅
├── /avenir                        Quel avenir pour les Français ? vue France        🔶
│   ├── /avenir/DEP/{code}         Fiche département : population projetée, âges    🔶
│   └── /avenir/theme/{theme}      Carte et classement d'un thème                    ⬜
├── /securite                      Les Français sont-ils en sécurité ? vue France   ✅
│   ├── /securite/DEP/{code}       Fiche département : taux, France, rang           ✅
│   └── /securite/famille/{famille} Carte et classement d'une famille d'atteintes   ✅
├── /travail                       Comment travaillent les Français ? vue France     🔶
│   ├── /travail/DEP/{code}        Fiche département : mêmes blocs, France, rang     🔶
│   └── /travail/theme/{theme}     Carte et classement (taux et parts)               🔶
├── /vivre                         Comment vivent les Français ? vue France         ✅
│   ├── /vivre/DEP/{code}          Fiche département : mêmes blocs, France, rang    ✅
│   └── /vivre/theme/{theme}       Carte, classement, rang de mon département       ✅
├── /argent-public                 Où va l'argent public ? vue France               🔶
│   ├── /argent-public/etat        Budget de l'État : solde mensuel, missions       🔶
│   ├── /argent-public/DEP/{code}  Fiche département : dépenses locales, CatNat     🔶
│   └── /argent-public/menage      Impôts d'un ménage type                          ⬜
├── /programmes                    Les programmes des candidats (présidentielle)    🔶
│   ├── /programmes/{candidat}     Fiche : mesures citées, contexte, coût           🔶
│   ├── /programmes/comparer       Comparaison par sujet (?sujet=retraites…)        🔶
│   └── /programmes/sondages       Intentions de vote au premier tour               🔶
├── /sources                       État des imports, licences                       ✅
└── /api/docs                      Documentation de l'API (Swagger)                 ✅
```

Adresses invalides : un niveau autre que `FRANCE`, `REG`, `DEP` ou un code hors motif
`^[0-9A-Z]{2,3}$` renvoie une erreur 422 ; un territoire inconnu renvoie 404.

## 3. Navigation commune (🔶 PR #21)

Chaque page hérite de `base.html` :

| Zone | Contenu | Comportement |
| --- | --- | --- |
| Barre latérale (ordinateur, 15rem à gauche, fixe au défilement) | « On épluche » (lien vers `/`), Accueil, la macro-catégorie « Données » (titre, puis une entrée par question), la macro-catégorie « Programmes » (« Les candidats », « Comparer les programmes »), puis Sources et API | L'entrée de la page courante est mise en évidence (`aria-current="page"`), y compris pour les sous-pages (`/besoins/...`) |
| Barre du haut (téléphone, moins de 48rem) | Les mêmes liens, en ligne, qui passent à la ligne | Aucun menu repliable, aucun JavaScript |
| Pied de page | Producteurs des données, Licence Ouverte 2.0, ECharts | — |

La liste des questions vient d'une seule constante (`QUESTIONS` dans `web/pages.py`), lue
par l'accueil et par la barre latérale sous le titre « Données ». Ajouter une application de
données = ajouter une entrée.

Deux macro-catégories : **Données** (les applications-questions, chiffres officiels) et
**Programmes** (analyse du programme de chaque candidat à la présidentielle et comparaison
par sujet ; fiches TOML de `programmes/2027/`, publiées par PR relue par Muthu).

## 4. Pages et interactions

### Accueil `/` (🔶)

| Élément | Au clic |
| --- | --- |
| Bandeau de Muthu (30 ans, présidentielle) | — |
| Titre « Données », puis une carte par question : | |
| Carte « Qui sont les Français ? » | `/francais` |
| Carte « De quoi les Français ont besoin ? » | `/besoins` |
| Carte « Quel avenir pour les Français ? » | `/avenir` |
| Carte « Les Français sont-ils en sécurité ? » | `/securite` |
| Carte « Comment vivent les Français ? » | `/vivre` |
| Carte « Comment travaillent les Français ? » | `/travail` |
| Carte « Où va l'argent public ? » | `/argent-public` |
| Titre « Programmes », carte « Les candidats » | `/programmes` |
| Carte « Comparer les programmes » | `/programmes/comparer` |

### Qui sont les Français ? `/francais` (✅ sur `/` aujourd'hui, 🔶 déplacé par la PR #21)

| Élément | Au clic |
| --- | --- |
| Six blocs (combien, âge, activité, métiers, études, santé) : phrase, chiffres, barres | Lien « Évolution depuis 1975 » ou « Pyramide des âges » → `/territoire/FRANCE/FR` |
| Barres | Survol : infobulle avec l'effectif (attribut `title`) |
| Santé : « Les N autres groupes » | Déplie la liste (`<details>`, sans JavaScript) |
| Carte « Choisir un territoire » en tête de page, bascule Régions / Départements (sans JavaScript) | Toucher une région ou un département de métropole → `/territoire/{niveau}/{code}` ; Paris et la petite couronne dans un encart agrandi |
| Boutons « Outre-mer » à côté de la carte (Guadeloupe, Martinique, Guyane, La Réunion, Mayotte) | Fiche de la région ou du département, selon la bascule |
| « Liste de tous les territoires » (repliée) : France, France métropolitaine, 18 régions avec leurs départements | `/territoire/{niveau}/{code}` |

Sans choix, la page montre la France entière : la carte ne filtre rien, elle ouvre une fiche.

Un bloc dont les données ne sont pas encore importées n'apparaît pas.

### Fiche territoire `/territoire/{niveau}/{code}` (✅)

| Élément | Interaction |
| --- | --- |
| Fil d'Ariane : Accueil (→ `/francais` après #21) › région parente | Lien |
| Chiffres clés : population, moins de 20 ans, 60 et plus, 75 et plus, indice de vieillissement | Survol : définition de l'indicateur |
| Pyramide des âges | Liste « Année » : redessine la pyramide pour l'année choisie, sans recharger la page |
| « Voir le tableau » | Déplie le tableau hommes / femmes par tranche |
| Évolution de la population | Courbe ECharts ; pointillés pour les années provisoires ; survol : valeur |
| Territoires rattachés | Liens vers les fiches enfants (régions d'un pays, départements d'une région) |
| Source | Lien vers le producteur, licence, date de mise à jour, avertissement |

Sans données : message « Aucune donnée importée pour ce territoire ».

### Sources `/sources` (✅)

Tableau : source, fichier, état (À jour, En attente de validation, Dernier fichier rejeté,
Import en cours, Pas encore importé), dernière publication, millésime, lien et licence.
Défilement horizontal du seul tableau sur téléphone.

### Rubrique `/besoins` (🔶, appli 2 phase D)

| Page | Contenu | Interactions |
| --- | --- | --- |
| `/besoins` | Courses et transports : dépense moyenne par ménage et par mois (courses alimentaires, transports, carburant ; France) et prix du litre de gazole et de SP95-E10 (moyenne des stations de métropole, lien vers la carte) ; part de chaque poste dans la dépense de consommation des ménages et part des dépenses pré-engagées dans leur revenu (comptes nationaux, France) ; hausse des prix depuis 2015 en barres (ensemble, énergie, électricité, gaz, loyers, santé, alimentation, carburants, transports ; moyennes annuelles, dernière année complète) ; un chiffre France par thème ; carte des départements en tête de page (outre-mer en boutons, liste complète repliée) | Toucher un département → `/besoins/DEP/{code}` ; thème → `/besoins/theme/{theme}` |
| `/besoins/DEP/{code}` | Trois chiffres clés (loyer au m², part des DPE F ou G, accès aux généralistes) ; un bloc par thème en trois colonnes Accès, Coût, Manque, valeur France à côté ; encadré 18-39 ans | Lien vers `/territoire/DEP/{code}` (même département dans l'appli 1) ; lien vers chaque thème |
| `/besoins/theme/{theme}` (`logement`, `energie`, `soins`…) | Onglets des thèmes ; définition de l'indicateur ; valeur France (masquée pour les effectifs), département le plus haut et le plus bas ; carte en une seule teinte (outre-mer en médaillons) ; classement ; départements sans donnée listés | Liste de l'indicateur (`?indicateur=`, recharge la page) ; clic sur un département (carte ou classement) → sa fiche ; indicateur ou thème inconnu → 404 |

### Rubrique `/securite` (✅, appli 4)

| Page | Contenu | Interactions |
| --- | --- | --- |
| `/securite` | Une carte par famille (personnes, vols, biens, stupéfiants, routes) : l'atteinte phare en grand avec sa phrase (« 211 596 cambriolages de logement enregistrés en 2025, 15 % de moins qu'en 2016 »), sa courbe depuis 2016 et les autres atteintes dépliables ; « La délinquance augmente-t-elle ? » (atteintes en hausse, stables ou en baisse depuis 2016) ; violences sexuelles ; le ressenti (trois parts, courbe coupée entre les enquêtes CVS et VRS), toujours après les faits ; six questions guidées ; carte des départements | Toucher un département → `/securite/DEP/{code}` ; « Comparer les départements » → `/securite/famille/{famille}` ; questions guidées → ancre de la page ou carte |
| `/securite/DEP/{code}` | Bandeau pour Paris et les départements très touristiques ; par famille, chaque atteinte : taux du département, taux France, rang parmi les départements (1 = le plus élevé), nombre | Lien vers `/territoire/DEP/{code}` ; vers chaque famille ; département inconnu → 404 |
| `/securite/famille/{famille}` (`personnes`, `vols`, `biens`, `stupefiants`, `routes`) | Onglets des familles ; taux seulement (pour 1 000 habitants ou logements, tués par million) ; valeur France, plus haut et plus bas ; carte colorée ; classement | `?indicateur=` ; famille inconnue, `ressenti` (France seulement) ou indicateur d'une autre famille → 404 |

### Rubrique `/vivre` (✅, appli 3)

| Page | Contenu | Interactions |
| --- | --- | --- |
| `/vivre` | Quatre chiffres en tête (niveau de vie médian, pouvoir d'achat sur un an, taux d'épargne, rapport D9/D1) ; six questions guidées (liens vers les blocs) ; Revenus : niveau de vie médian (par tranche d'âge), salaire net moyen du privé et sa courbe en euros constants depuis 1996, écart femmes-hommes par catégorie, parts du revenu disponible (barres) ; Pouvoir d'achat : évolution cumulée depuis l'année choisie, courbe annuelle ; Inégalités : seuils des 10 % les plus modestes et les plus aisés, D9/D1, pauvreté, Gini, courbes depuis 1996 (métropole) ; RSA et aides au logement (décembre, pour 1 000 habitants, aide moyenne, type de logement) ; Épargne et surendettement ; Patrimoine (âge, niveau de vie, placements) ; Retraites ; carte des départements | `?depuis=` (année, 1995 au plus tôt ; seules les années suivies sans trou se cumulent) ; `?categorie=` (catégorie socioprofessionnelle) ; toucher un département → `/vivre/DEP/{code}` ; « Comparer les départements » → `/vivre/theme/{theme}` |
| `/vivre/DEP/{code}` | Les mêmes blocs pour le département, avec la valeur France (métropole pour Filosofi et le surendettement) et le rang (1 = la plus élevée) ; quatre chiffres en tête : niveau de vie, salaire, pauvreté, foyers au RSA ; pouvoir d'achat, épargne, patrimoine et pension moyenne signalés comme nationaux | Mêmes paramètres ; département inconnu → 404 ; sans chiffre local, un bandeau le dit |
| `/vivre/theme/{theme}` (`revenus`, `inegalites`, `aides-logement`, `surendettement`, `retraites`) | Onglets des thèmes ; niveaux, parts et taux seulement ; valeur France, plus haut, plus bas, carte colorée, classement ; « Mon département » : sa valeur et son rang, surligné dans le classement ; formule des calculs On épluche | `?indicateur=`, `?dep=` ; thème, indicateur ou département inconnus → 404 |

### Rubrique `/travail` (🔶, appli travail)

| Page | Contenu | Interactions |
| --- | --- | --- |
| `/travail` | Quatre questions guidées (liens vers les blocs) ; « Qui cherche et qui crée » : chômage (phrase « France : 8,3 % de chômeurs au 2e trimestre 2026, contre 7,5 % un an plus tôt », 15-24 ans, courbe depuis 1982), demandeurs d'emploi (A, B, C et A, part depuis un an ou plus, courbe), métiers qui peinent à recruter (5 plus difficiles parmi ceux d'au moins 50 projets, 10 qui recrutent le plus, familles), créations sur 12 mois et défaillances sur 4 trimestres (courbe par année) ; « Qui travaille » : salariés par secteur et évolution sur un an, intérim, indépendants ; « Comment et combien ça paie » : contrats courts et temps partiel (par sexe et âge), salaire net moyen (écart femmes-hommes, âges, catégories) ; « Au travail » : télétravail (France, par catégorie ; la fiche montre le chiffre national) et accidents du travail (nombre et pour 1 000 salariés, courbe depuis 2005, accidents de trajet, maladies professionnelles ; régions classées ; la fiche montre sa région, comparée à la France, avec son rang) ; carte des départements | Toucher un département → `/travail/DEP/{code}` ; « Comparer les départements » → `/travail/theme/{theme}` ; famille de métiers → carte de cette famille |
| `/travail/DEP/{code}` | Les mêmes blocs pour le département, avec la valeur France et le rang (1 = la plus élevée) des taux et parts ; courbe du chômage sur 10 ans à côté de la France | Lien vers `/territoire/DEP/{code}` (métiers exercés) ; département inconnu → 404 |
| `/travail/theme/{theme}` (`chercher-creer`, `emploi`, `comment`, `salaires`) | Onglets des thèmes ; taux et parts seulement (chômage, longue durée, recrutements difficiles ; intérim, indépendants) ; pour les recrutements difficiles, onglets des 8 familles de métiers ; valeur France, plus haut, plus bas, carte colorée, classement | `?indicateur=`, `?famille=` ; thème, indicateur ou famille inconnus → 404 |

Absences de données affichées comme telles (exemple : Alsace-Moselle et Mayotte pour DVF),
jamais comme zéro : « — » et « Pas de donnée pour ce département ». Sur la fiche, la valeur
France n'est pas montrée à côté des effectifs (nombre de pharmacies, d'urgences…), qui ne
se comparent pas à un total national ; l'indice des prix, national, n'y figure pas.

### Rubrique `/avenir` (🔶, appli 5 phases A à D)

| Page | Contenu | Interactions |
| --- | --- | --- |
| `/avenir` | Population de la France d'ici 2070 (projections nationales 2026) : phrase (scénario central, maximum, fourchette), courbe du scénario central dans la bande population basse - population haute, tableau par grand groupe d'âge ; carte des départements ; avertissement sur les projections départementales de 2022 ; blocs « Climat » et « Les catastrophes naturelles » (France) ; thèmes à venir (eau, santé et dépendance) annoncés | Toucher un département → `/avenir/DEP/{code}` |
| Bloc « Le climat d'ici la fin du siècle » (`/avenir` pour la métropole, fiche département) | Choix du scénario du GIEC (SSP1-2.6, SSP2-4.5 par défaut, SSP5-8.5 ; liens `?climat=`, sans JavaScript) ; phrase pour 2080-2099 ; tableau indicateur × période (2020-2039 à 2080-2099) : médiane, fourchette des modèles, et sur la fiche la France métropolitaine en gris | Scénario inconnu → 422 ; scénario absent des données → le premier disponible |
| Bloc « Les catastrophes naturelles » (`/avenir` pour la France, fiche département) | Phrase (reconnaissances depuis 1982, péril principal, dix dernières années complètes, année record) ; parts des communes reconnues en sécheresse sur dix ans et couvertes par un plan de prévention (France à côté sur la fiche) ; barres empilées par année (inondations, sécheresse, autres ; deux dernières années pâlies, incomplètes) ; tableau par péril | Infobulle par année |
| `/avenir` : questions guidées | Six questions (habitants en 2050, plus âgé que la France, seniors pour 100 actifs en 2070, jours à 35 °C en fin de siècle, nuits tropicales d'ici 2050, sécheresse en 10 ans), chacune vers la page thème qui y répond ; liens vers les trois cartes | Lien |
| `/avenir/theme/{population,climat,risques}` | Carte colorée des départements (outre-mer en pastilles), France (ou métropole), plus haut et plus bas, classement, départements sans donnée, source | Liens de choix : indicateur ; année (population : 2030, 2050, 2070) ; scénario et période (climat, SSP2-4.5 et 2080-2099 par défaut) ; toucher un département → sa fiche ; thème, indicateur ou année inconnus → 404 ; scénario mal formé → 422 |
| `/avenir/DEP/{code}` | Quatre chiffres en 2050 (population et fourchette, évolution depuis 2018, part des 75 ans ou plus, seniors pour 100 actifs ; France = somme des départements à côté) ; phrase ; courbe et bande des trois scénarios avec tableau 2018, 2030, 2050, 2070 ; pyramide des âges projetée (scénario central) avec le contour de 2018 | Liste de l'année de la pyramide (sans rechargement) ; liens vers `/territoire/DEP/{code}` et `/besoins/DEP/{code}` ; département sans projection importée : message ; inconnu → 404 |

### Rubrique `/argent-public` (🔶, PR A, B et C)

| Page | Contenu | Interactions |
| --- | --- | --- |
| `/argent-public` | Quatre chiffres (dépense publique de la dernière année en Md€ et en % du PIB, par habitant, déficit, dette du dernier trimestre) ; lien vers le budget de l'État ; trois questions guidées ; « Pour 1 000 € de dépense publique » (barres par fonction) ; « Qui dépense ? » ; « D'où vient l'argent ? » (avec la part empruntée) ; intérêts de la dette comparés à la défense et à l'enseignement ; déficit et dette en % du PIB depuis 1978 ; dette en milliards ; carte « Mon département » (liste repliée par région) ; blocs à venir (ménage type, catastrophes naturelles) | Bascule « Euros de N / Euros de l'époque » sur la courbe de la dette (sans rechargement) ; questions → ancres de la page ; sans données : bandeau |
| `/argent-public/etat` | Solde de l'État cumulé depuis janvier, mois par mois, année en cours et deux précédentes (phrase : comparaison à la même date l'an passé) ; impôts de l'État par impôt (dernière année complète) ; voté et dépensé, plus gros dépassement et plus grosse sous-consommation ; barres votées et dépensées des missions (hors « Remboursements et dégrèvements », mentionnée à part), tableau replié | Onglets d'année des missions (`?annee=2023`, année inconnue : dernière année ; hors 2000-2100 : 422) ; sans données : bandeau |
| `/argent-public/DEP/{code}` | Dépense locale et dette locale par habitant de la dernière année, comparées à la France ; tableau département, communes, intercommunalités, ensemble ; postes du département et des communes par habitant (barres, trait de la moyenne française) ; dépense locale par habitant depuis 2016, ici et en France, en euros constants ; encadré pour les collectivités uniques (67/68, 2A/2B, 972, 973, 976), Paris et la Métropole de Lyon ; lien vers la fiche « Qui habite » | Code inconnu : 404 ; sans données : bandeau |

### Programmes `/programmes` (🔶, P3)

| Élément | Au clic |
| --- | --- |
| Frise : une ligne par candidat, losange à la déclaration de candidature, rond à chaque texte publié, trait à aujourd'hui, jusqu'au premier tour | Nom → fiche |
| Une carte par candidat (nom, parti, statut, nombre de mesures et de sujets, date de la version), ordre alphabétique puis officiel | `/programmes/{candidat}` |
| Fiche : sommaire des 12 sujets en barres d'une couleur (nombre de mesures, « pas de proposition » déduit), une carte par mesure (titre, citation, lien vers la page du texte, « Aujourd'hui », « Coût ») ; mesure retirée barrée avec sa date ; versions précédentes repliées | Lien de page → texte source ; lien d'indicateur → appli de « Données » |
| Comparer : vue d'ensemble repliable (sujets × candidats, nombre de mesures, cases plus foncées quand il y en a plus), onglets des 12 sujets, droite de chaque échelle commune (un point par valeur, noms dessous), tableau candidat × mesures (liste sur téléphone) | Titre d'une mesure → sa carte dans la fiche |
| Intentions de vote `/programmes/sondages` : un petit graphique par personne testée (au moins 3 mesures dans les 45 derniers jours), ordre alphabétique, même échelle, une couleur : un point par sondage et hypothèse, ligne de la médiane sur 45 jours ; médiane, nombre de mesures et d'instituts, plus bas et plus haut ; avertissement « un sondage n'est pas une prévision » ; tableau des 12 derniers sondages (institut, commanditaire, terrain, échantillon, marge d'erreur, notice). Même graphique en haut de la fiche d'un candidat testé. Page fermée du vendredi au dimanche de chaque tour (réserve électorale) | Clic sur un point → notice du sondage ; nom → fiche du candidat |

### Questions guidées (⬜)

Formulaire de paramètres en listes (territoire, année, indicateur) → envoi en `GET` (adresse
partageable) → réponse : une phrase à modèle fixe dont les chiffres sont lus en base, un
graphique, la source. Une question hors données reçoit « ces données n'existent pas »
avec la raison.

Questions de l'appli 2 : années de niveau de vie pour 60 m² ; loyer comparé au reste de la
France ; part des passoires énergétiques ; manque de généralistes ; pauvreté des 18-39 ans ;
prix qui ont le plus augmenté depuis 2015 (France).

## 5. Redirections et états

| Situation | Résultat |
| --- | --- |
| Ni cookie d'accès ni clé, ou mauvaise clé | Page « Accès sur invitation » (403) ; API : 401 en JSON |
| Bonne clé dans l'adresse (`?cle=…`) | Cookie posé, 303 vers la même adresse sans la clé |
| Adresse inconnue | 404 de FastAPI |
| Paramètre hors motif | 422 avec le détail de l'erreur |
| Requête de lecture de plus de 5 s | Erreur 500 (délai de la base) ; ne doit pas arriver, une fiche se charge en moins d'une seconde |
| Données absentes | Bloc masqué (résumé) ou message explicite (fiche) |

Hors l'entrée par lien secret, aucune redirection applicative n'existe : pas de session, pas de tableau de bord
personnel. Si `/` change de rôle (PR #21), l'ancien contenu passe à `/francais` sans
redirection automatique.
