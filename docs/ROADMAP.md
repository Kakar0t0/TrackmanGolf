# Feuille de route

Les phases sont conçues pour passer de la mesure contrôlée à l’usage sur le terrain. Le [rapport de test](TEST_REPORT.md) fait foi sur les résultats exécutés. Le [protocole de validation](VALIDATION_PROTOCOL.md) définit les conditions de l’expérimentation réelle.

| Phase | Livrable | Condition de passage |
| --- | --- | --- |
| 0. Cadrage | Analyse d’observabilité, risques, contrats, structure Windows et répartition des responsabilités | Choix scientifiques et dépendances explicités. |
| 1. Fondations | Décodage avec PTS, référence synthétique reproductible, calibration, vision et reconstruction dans le plan | Une séquence connue est analysée. Les erreurs et refus sont quantifiés avec leur dénominateur. |
| 2. Simulation | Vol SI, traînée, portance conditionnelle, vent, interactions au sol | Solution analytique sans air, convergence, conservation applicable, symétrie et énergie vérifiées sur des cas contrôlés. |
| 3. Application | Sessions, clubs, import, calibration, laboratoire, corrections tracées et export | Parcours intégral local, erreurs lisibles et persistance vérifiée après redémarrage. |
| 4. Practice | Terrain original, tracer, caméras, replay et graphiques | Horodatages et positions issus du moteur scientifique éprouvés avec les commandes de rendu. |
| 5. Validation locale | Tests, captures, benchmark et documentation d’expérimentation | Contrôles exécutés sur Windows, résultats publiés, anomalies bloquantes traitées. |
| 6. Évolutions | Recherche multicaméra et spin optique, capture mobile, fonctionnalités étendues | Réalisations conditionnées par une campagne de frappes réelles et l’analyse des biais. |

## Niveaux de preuve

1. **MVP logiciel fonctionnel.** Un utilisateur réalise le parcours de bout en bout avec le logiciel exécuté sous Windows.
2. **Validation synthétique.** La mesure est comparée à des valeurs de référence connues sur des scénarios prédéfinis. Les faux positifs, échecs et conditions d’essai apparaissent dans le rapport.
3. **Validation réelle.** Des frappes sont filmées en parallèle d’un système de référence. Les erreurs sont ventilées par club, vitesse et configuration, avec un suivi des clips non mesurés.
4. **Précision commerciale démontrée.** Des performances reproductibles sont établies sur des configurations et conditions suffisamment diverses pour justifier une revendication précise.

## Bilan du Practice 0.3.0

Le parcours automatique est fonctionnel sous Windows. Il regroupe les frappes par journée et origine. La référence synthétique vérifie le passage des positions vidéo au rendu 3D. Sur les deux exports réels examinés, seul le départ probable est exploitable. Le [rapport de test](TEST_REPORT.md) distingue ces résultats des essais sur le terrain encore nécessaires.

La prochaine campagne doit confronter les résultats automatiques aux résultats calibrés et à un appareil de référence sur des originaux à haute cadence. Elle devra compter les échecs de suivi, les départs probables sans trajectoire et les erreurs de projection, puis isoler l’effet de la rotation supposée sur le carry. La précision commerciale reste à établir.

## Bilan du prototype 0.1.0

### Phase 0 · Cadrage

L’environnement Windows a été vérifié avec Python 3.13 et Node.js 22. Le montage latéral a été retenu pour sa géométrie observable. Le téléchargement FFmpeg initial a expiré, puis le miroir officiel a fourni une archive vérifiée. Le risque dominant reste la profondeur non observée, suivi de la base temporelle des exports ralentis. L’architecture fixe les contrats, les axes et les limites de phase. [Architecture](ARCHITECTURE.md)

### Phase 1 · Fondations scientifiques

Le prototype calibre le damier, décode les conteneurs vidéo, reconstruit le mouvement projeté et conserve les diagnostics. Les 23 tests ciblés passent. Le benchmark détecte 8 frappes sur 11 et 0 faux positif sur 2 témoins. Les erreurs des huit détections et les trois absences de résultat sont détaillées dans le rapport. La prochaine mesure probante exige des captures physiques avec une référence indépendante. [Benchmarks](BENCHMARKS.md)

### Phase 2 · Physique

Le moteur calcule les trajectoires dans l’air et au sol à partir des hypothèses indiquées. Les 16 tests du moteur passent, dont la convergence, la balistique analytique et l’énergie au rebond. Le temps médian de calcul de trois scénarios est de 47,9 ms dans l’essai local. La calibration physique des paramètres de balle et de surface demeure ouverte. [Modèle physique](PHYSICS_MODEL.md)

### Phase 3 · Application

Le service local gère sessions, clubs, calibrations, fichiers, corrections auditées et exports. Les cinq tests d’intégration couvrent les révisions, la persistance, le fichier corrompu et l’annulation. Le même contrat sert au navigateur et aux essais. Les limites de capture et les sorties partielles restent documentées avec leurs motifs. [Rapport de test](TEST_REPORT.md)

### Phase 4 · Practice

Le terrain procédural charge cinq caméras, le traceur et le replay. Les captures sur ordinateur et mobile montrent le parcours synthétique exécuté dans le logiciel. Un défaut de fin de curseur identifié pendant la validation a été corrigé. Le coût du rendu logiciel a été mesuré et la lecture sur GPU matériel reste à caractériser. [Benchmarks](BENCHMARKS.md)

### Phase 5 · Validation locale

Le script complet a terminé avec 44 tests Python et trois scénarios Playwright réussis. Une relance navigateur a vérifié la comparaison et la largeur tablette. Le registre conserve les défauts observés. Le benchmark garde les échecs de détection et fournit une base de régression. La campagne sur des frappes réelles reste la prochaine étape expérimentale. [Rapport de test](TEST_REPORT.md) · [Registre](BUG_REGISTER.md) · [Protocole](VALIDATION_PROTOCOL.md)

## Priorités d’expérimentation

- Recueillir une première série avec un montage latéral stable et une cadence physique connue. Filmer des départs lents puis rapides, avec plusieurs positions et environnements de lumière.
- Estimer la composante d’erreur attribuable à l’échelle de temps, à la calibration, à la localisation du centre de la balle et aux écarts hors du plan.
- Comparer l’échelle issue du diamètre apparent à celle du damier. Étudier l’apport d’une deuxième caméra synchronisée pour les biais liés à la profondeur, puis l’optique du spin sur des balles marquées avec une référence indépendante.

## Destinations futures

Sous réserve de résultats de mesure suffisants, étudier la capture iOS et Android, le traitement embarqué, la liaison locale avec l’ordinateur et l’affichage sur télévision. Les parcours 18 trous, le multijoueur, les tournois, les classements, les abonnements et l’analyse avancée du swing restent des évolutions distinctes.
