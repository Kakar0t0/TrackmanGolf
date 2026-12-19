# Protocole expérimental sur frappes réelles

## Population et conditions

Constituer des séries de putting, petites approches, wedges, fers courts, fers longs, bois et drivers. Couvrir plusieurs téléphones, modes vidéo et conditions de lumière. Pour la campagne initiale, viser au moins 30 frappes référencées par catégorie et ≥ 20 contrôles sans frappe. Enregistrer plusieurs blocs par joueur et configuration. Fixer la taille définitive en fonction de la largeur d’intervalle attendue et de la variabilité du pilote. Annoter la cadence, l’exposition, la distance caméra, le type de balle, la longueur de vol visible et les mouvements hors plan observables.

Pour chaque configuration, enregistrer au début et à la fin une longueur connue dans le plan et répéter la calibration au moins une fois. Inclure des swings sans balle, des ombres, des reflets, des faux objets et des mouvements d’arrière-plan. Réserver des séries entières comme jeu de validation verrouillé et conserver les cas difficiles.

## Référence et appariement

- Enregistrer chaque frappe simultanément avec le smartphone et un launch monitor de référence, ou avec une chaîne optique indépendante étalonnée. Documenter l’appareil, son réglage, ses unités et la provenance de chaque valeur.
- Appairer les fichiers et les lignes du moniteur à l’aide d’un identifiant de tentative et d’un événement commun indépendant de la détection évaluée. Conserver les tentatives sans résultat de l’un des systèmes.
- Convertir les mesures de référence dans le repère du terrain. Comparer la norme projetée `sqrt(vx²+vy²)` et l’angle `atan2(vy,vx)` aux valeurs monoculaires lorsque la référence fournit les composantes ou les angles nécessaires. Signaler les références qui permettent seulement une comparaison à la norme 3D.
- Pour valider le carry, repérer le premier impact d’une balle sur une aire mesurée ou employer une référence qui mesure l’atterrissage. Si l’appareil de référence calcule le carry en intérieur, consigner le résultat comme comparaison de simulations. Comparer, le cas échéant, les scénarios fondés sur des spins hypothétiques et un scénario alimenté par le spin indépendant.

## Mesures et rapport

| Indicateur | Cible de recherche |
|---|---|
| Détection d’une frappe valide | ≥ 95 % sur toutes les frappes de référence |
| Moyenne des erreurs relatives absolues de vitesse projetée | < 5 % sur paires éligibles |
| Erreur absolue moyenne de l’angle vertical projeté | < 2° |
| Moyenne des erreurs relatives absolues du carry | < 5 % pour les références d’atterrissage |
| Reproductibilité et faux positifs | Quantifier entre prises et entre calibrations |
| Données insuffisantes | Identifier et conserver le motif |

Présenter pour chaque métrique le nombre de tentatives, de paires, de valeurs manquantes et de rejets, le taux de détection et le taux de faux positifs. Pour les paires, calculer le biais signé, la MAE, la RMSE, la médiane de l’erreur absolue et son 95e percentile. Calculer l’erreur relative lorsque le dénominateur est au-dessus de la résolution de référence annoncée. Conserver le nombre et les erreurs absolues des autres cas. Présenter les résultats par catégorie, configuration de capture et plage de vitesse. Fournir des intervalles par rééchantillonnage de blocs de joueurs/sessions lorsque l’effectif le permet.

Préenregistrer les exclusions strictement expérimentales et compter séparément les vidéos rejetées par l’application. Rejouer les versions concurrentes sur les mêmes archives et documenter les réglages, les échecs et le coût de calcul. La stabilité entre répétitions, l’erreur systématique et l’erreur absolue répondent à des questions distinctes. Les objectifs ci-dessus restent à évaluer sur de véritables captures.

## Archivage

Enregistrer le manifeste de tentative et les fichiers correspondants dans la [structure des jeux de données](../datasets/README.md). Conserver le logiciel et les versions d’algorithmes avec le résultat. Utiliser des identifiants pseudonymisés pour les joueurs.
