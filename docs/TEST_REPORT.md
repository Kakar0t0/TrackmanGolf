# Rapport de test du prototype

## Relance du Practice sous Windows · 0.3.0

Le 17 décembre 2026, le [journal Vite](../.run/9e10ad02-53ab-475a-be2d-f1d483f69911/web.err.log) signale le port 5173 occupé et le [journal Uvicorn](../.run/9e10ad02-53ab-475a-be2d-f1d483f69911/api.err.log) signale WinError 10048 sur le port 8765. Le lanceur annonçait le succès en lisant la réponse de l’instance précédente, puis signalait un arrêt à la ligne 40.

- Après correction, une seconde invocation de `.\scripts\start.ps1` sous Windows PowerShell et sous PowerShell 7.6.9 a rendu le lien du Practice et le code 0. La page est restée accessible en HTTP 200.
- Le premier essai à froid via Windows PowerShell a échoué au contrôle AuthorizationManager du bac à sable. Sur le poste, `.\scripts\start.ps1 -ApiPort 18875 -WebPort 15273` a démarré avec une base temporaire isolée par `GOLF_DATA_DIR`. Le second appel a retrouvé la même instance. Un appel avec le seul port API occupé a signalé 18875 avant toute création de base. Les ports d’essai ont été libérés. Le contrôle final sur 5173 a donné HTTP 200 pour le Practice et le statut `ok` pour l’API.
- `.\.venv\Scripts\python.exe -m pytest -q tests/integration/test_start_script.py` a réussi les deux régressions en 2,05 s. Deux serveurs HTTP locaux simulent une instance compatible et une application tierce avec une réponse de santé similaire. Cette campagne ciblée porte sur le lanceur. La campagne complète ci-dessous précède cette correction.

## Practice automatique · 0.3.0

Le 17 décembre 2026 sous Windows 11 build 26300, `.\scripts\test.ps1` s’est terminé avec le code 0 après les dernières corrections mobiles. **63 tests Python réussis** en 113,31 s, dont 24 unitaires, 15 de vision, 16 de physique et 8 d’intégration. Le contrôle TypeScript et la compilation Vite ont réussi. **7 scénarios Playwright réussis** en 216,34 s, préparation incluse, avec zéro échec, zéro saut et zéro résultat instable. [Journal du passage final](../.run/validation/practice-0.3.0.log) · [Rapport Playwright final](../.run/e2e/44fe5186-9a76-40b0-b6d2-036a96d4ff77/playwright-results.json)

Le [premier passage complet](../.run/e2e/d37f08dc-8e40-49f4-a5d5-8e1997849b2b/playwright-results.json) avait déjà réussi les sept scénarios en 128,96 s. Le passage final ajoute la vérification que la légende du départ probable reste sous l’image au format tactile. Les estimations et simulations de référence sont identiques aux deux passages. Starlette signale la dépréciation de l’adaptateur de test httpx. Vite signale la taille du module Three.js chargé à la demande (732 ko minifiés).

La configuration comprend PowerShell 7.6.9, Python 3.13.6, Pytest 9.2.0, OpenCV 4.14.0, FFmpeg et FFprobe Gyan 9.1, Node.js 22.15.0, npm 11.4.1 et Playwright 1.65.2. Les scénarios utilisent Chromium Headless et SwiftShader pour WebGL, le serveur Vite et l’API FastAPI avec une base SQLite isolée. Les tests tactiles et les largeurs de 360, 390, 412 et 768 px couvrent l’adaptation de la mise en page. Les appareils physiques iOS et Android restent à qualifier.

Le démarrage via `.\scripts\start.ps1` dans le bac à sable a obtenu une première réponse de santé, puis les vérifications depuis un autre processus ont expiré. Après arrêt de cette instance et relance sur le poste Windows, `/practice` et `/api/health` ont répondu sur 127.0.0.1:5173. L’API annonce la version 0.3.0 et détecte FFmpeg et FFprobe. La comparaison en lecture seule des empreintes des lignes avant et après démarrage confirme la conservation des trois séances, des trois frappes, de leurs trois révisions et des deux calibrations. Le sac a été complété de six à treize clubs.

### Résultats observés

| Cas | Contrôle et résultat |
|---|---|
| Première utilisation | Le bouton explique le fichier ou le club manquant. Une extension incorrecte est refusée. L’envoi d’un MP4 et du club suffit pour créer la séance, lancer le calcul et enregistrer la frappe. |
| Deux frappes successives | Le même fichier passe au fer 7 puis au driver. Deux entrées distinctes apparaissent dans la même séance. Le premier résultat se rouvre dans l’historique et donne accès au diagnostic expert. |
| Vol et rejeu | Le canevas 3D démarre sans interaction. Le temps avance, la touche Fin atteint le dernier échantillon du moteur, puis le bouton de rejeu redémarre la trajectoire. |
| Chronologie | Les tests couvrent les PTS absents et incohérents, les indices de montage, un ralenti avec et sans information de capture, la rotation de 90° et un MOV à cadence variable. Les écarts réels entre les PTS sont conservés. |
| Résultats partiels | Un MOV présenté à 30 i/s sans indice de capture fiable donne sept points, un angle apparent et aucune vitesse. Une frappe à 73 m/s générée à 30 i/s donne un départ probable à l’image 11 et aucun vol. La balle immobile, la vidéo sans balle, l’ambiguïté du suivi et le fichier corrompu gardent un motif explicite. |
| Mode expert | Tests du damier complet, des repères sur le MOV, de la reprise du calcul sur la vidéo conservée, d’une correction auditée, des paramètres aérodynamiques, de la comparaison, des exports et de la séparation des origines. |

Le générateur local crée le MP4 de test avec `--capture-tag`, à 240 i/s, 43 m/s et 15°. Le moteur reçoit les images et les métadonnées du fichier. La vérité du manifeste sert uniquement à l’évaluation. Sur 13 centres mobiles, la version `pixel-track/1.2` avec `lateral-ball/1.0` estime 43,075 m/s et 16,50° pour les deux clubs. L’écart d’angle de +1,50° illustre la limite de la projection sans correction de la pose. L’horloge estimée reste distincte du temps attesté.

| Même lancement synthétique | Rotation estimée | Carry simulé | Distance totale simulée |
|---|---:|---:|---:|
| Fer 7 | 5 600 tr/min | 140,84 m | 155,96 m |
| Driver | 1 450 tr/min | 102,32 m | 127,43 m |

Ce contrôle isole l’effet des hypothèses de rotation pour des images strictement identiques. Il ne valide ni le spin ni la précision des distances sur le terrain. La déviation latérale reste indisponible dans ces deux essais.

### Deux vidéos locales hors campagne synthétique

Le décodage et le calcul ont été rejoués en mémoire sur les deux MP4 classés réels, la base ouverte en lecture seule. Les deux fichiers sont des exports Clipchamp H.264 en 1 920 × 1 080 à 30 i/s de présentation, sans cadence de capture établie. La recherche initiale concluait à des mouvements concurrents. L’examen de la zone de départ a motivé le contrôle supplémentaire de disparition du centre blanc. Après correction, la première image d’absence est la 58e sur 133 au bois 3 et la 57e sur 132 au driver, en comptant depuis 1. Dans les deux cas, aucun centre mobile n’est retenu. Le départ reste probable et les valeurs d’angle, de vitesse et de distance sont absentes. Une occultation peut donner le même signal. Ces deux clips ont guidé le développement et ne constituent pas une validation indépendante. L’historique et les vidéos n’ont pas été modifiés.

### Échecs conservés et corrections

- La commande `python -m pytest -q tests/unit/test_automatic.py tests/integration/test_api_workflows.py` a réussi les 16 cas alors disponibles en 51,51 s. La première compilation web est passée.
- Le [premier essai Playwright](../.run/e2e/96f0005d-0421-49b1-a30f-d85340ad15fb/playwright-results.json) a réussi trois scénarios et en a échoué trois. Les numéros des étapes changeaient le texte exact attendu, un lien du sac avait deux correspondances et le mode expert reprenait une séance réelle sans choix explicite. Les tests vérifient les quatre libellés, ciblent la navigation et contrôlent maintenant le choix de séance. La [relance ciblée](../.run/e2e/9cf60d0b-61c6-44d3-b568-fc3a1ca2e992/playwright-results.json) a réussi les trois cas.
- L’ajout de la disparition probable a donné 11 succès et un échec en 9,88 s dans la sélection Python. Le motif de test mesurait 13 pixels pour une hauteur de 100 pixels, au-delà de la limite de 12 %. Le cas hors limite reste testé comme refus et le cas positif utilise 120 pixels de hauteur. Les dix cas de `python -m pytest -q tests/unit/test_automatic.py` puis `npm run typecheck` ont réussi.
- L’examen visuel a conduit à retirer le double bouton de rejeu en fin de vol, à espacer les liens tactiles et à placer la légende sous l’image pour conserver visible le bas du cadre.

[Accueil sur ordinateur](../.run/validation/accueil-practice.png) · [Accueil mobile](../.run/validation/accueil-mobile.png) · [Vol sur ordinateur](../.run/validation/resultats-practice.png) · [Résultats mobiles](../.run/validation/resultats-mobile.png) · [Départ probable sur séquence synthétique](../.run/validation/depart-probable.png)

## Vérification de l’import progressif

Le passage final de `scripts/test.ps1` du 6 décembre 2026 a terminé avec le code 0 sous Windows. **51 tests Python** ont réussi en 90,25 s et le build TypeScript/Vite est passé. **4 scénarios Chromium** ont réussi en 92,37 s, préparation des références incluse. Le rapport Playwright compte zéro échec, zéro saut et zéro résultat instable. [Résultats Playwright](../.run/e2e/070f0d5f-80fa-4357-84f9-0e49afa5ff2f/playwright-results.json)

Les contrôles utilisent des séquences générées et marquées comme synthétiques. Le test de métadonnées manquantes retire quelques champs de la réponse FFprobe sur une vraie vidéo de test, puis laisse FFmpeg décoder ses images originales. Les résultats restent alors en pixels avec un temps physique indisponible.

| Cas | Vérification |
|---|---|
| MP4 sans calibration | Bouton disponible après choix du fichier et de la session, vérification de la superposition et du déplacement en pixels, métriques physiques nulles. |
| MOV HEVC à cadence variable | Cadence variable affichée, PTS conservés, mode d’export uniforme écarté. |
| MOV H.264 ralenti | Présentation à 30 i/s séparée de la capture déclarée à 120 i/s. La confirmation porte sur la correspondance image par image. |
| Calibration complète et repères | Création d’un profil au damier et d’un profil depuis les coins visibles, réutilisation et ajustement sur le même identifiant vidéo. |
| Données insuffisantes | Balle immobile, clip sans balle, déplacement trop court, fichier corrompu et horodatages absents. |
| Application et persistance | Motifs de blocage avant import, navigation image par image, replay et comparaison, révision initiale préservée, migration de la base historique avec contrôle des clés étrangères. |

Le premier passage a réussi les 50 tests Python alors présents et trois scénarios Playwright. Le quatrième scénario avait un sélecteur exact de libellé inadapté au menu de session. Le scénario MOV et calibration par repères a ensuite passé la relance ciblée. Le contrôle visuel a aussi révélé qu’une capture pouvait être prise pendant le chargement du PNG suivant. L’interface indique ce chargement et le test attend le décodage de l’image avant la capture.

Les captures finales vérifient l’image originale et sa trajectoire superposée, la distinction entre la présentation et l’acquisition et l’assistant de repères. [Suivi en pixels](../.run/validation/import-progressif-desktop.png) · [Calibration par repères](../.run/validation/calibration-reperes-desktop.png)

## Validation initiale de la version 0.1.0

### Environnement vérifié

Essais du 6 décembre 2026 sous Windows 11, build 26300. PowerShell 7.6.9, Python 3.13.6, Node.js 22.15.0, npm 11.4.1, OpenCV 4.14.0, FFmpeg et FFprobe Gyan 9.1. Le navigateur de test est Chromium Headless piloté par Playwright 1.65.2. SwiftShader fournit le rendu WebGL logiciel.

### Installation et démarrage

- `scripts/setup.ps1 -BrowserTests` a terminé avec le code 0. Il a vérifié FFmpeg et réinstallé les dépendances npm depuis le verrou local. Les dépendances Python et Chromium étaient déjà installées dans le projet.
- `scripts/start.ps1 -ApiPort 8875 -WebPort 5273` a démarré les services et vérifié `/api/health` à travers le proxy web.
- `scripts/generate.ps1` a produit le manifeste, les images de calibration et une vidéo synthétique horodatée. [Manifeste généré](../datasets/synthetic/generated/example/manifest.json)

### Tests scientifiques et intégration

Le passage complet de `scripts/test.ps1` a terminé avec 44 tests Python réussis, aucun échec et aucun saut, en 59,23 s. Le passage préalable sans navigateur avait également réussi les 44 cas.

| Suite | Réussis | Échoués | Résultat couvert |
|---|---:|---:|---|
| Unitaire optique et temps | 12 | 0 | Repère, distorsion, EXIF, horodatage, cadence variable et chronologie incohérente. |
| Pipeline optique | 11 | 0 | Reconstruction, MP4/MOV, H.264/HEVC, flou, contrôles négatifs, correction, annulation et refus de données insuffisantes. |
| Physique | 16 | 0 | Balistique analytique, forces, vent, symétrie, convergence et dissipation au sol. |
| Intégration API | 5 | 0 | Persistance, validation des données, provenance, image vidéo, lecture par plage, révision, filtres temporels et export. |

Starlette émet une dépréciation au chargement de son adaptateur de test `httpx`. Le build TypeScript et Vite se termine. Vite signale la taille du module Three.js, chargé avec la route du practice.

### Playwright et inspection visuelle

Le passage complet a réussi 3 scénarios Chromium en 49,3 s, génération des références et démarrage local compris.

| Scénario | Contrôles |
|---|---|
| Navigation | Sept pages, club personnalisé, choix des unités conservé après rechargement. |
| Import analyse | Calibration refusée si les vues manquent, calibration réussie, import synthétique, vitesse et angle comparés à la référence, simulation WebGL et durée finale égale au dernier point. Relecture de l’original, vérification des superpositions et révision auditée. Historique filtré, export JSON et affichage mobile à 390 px. |
| Refus | Essai synthétique automatique marqué, balle immobile sans estimation ni simulation, fichier corrompu avec erreur lisible. |

Le premier passage avait révélé un arrêt bloqué dans l’orchestration Windows de Playwright et un sélecteur de test ambigu pour la balle immobile. Le passage complet utilise le démarrage direct de Vite et l’arrêt coopératif de l’API par un fichier de contrôle. Le contrôle de la touche Fin confirme la correction du replay. [Registre des anomalies](BUG_REGISTER.md)

La relance de `npm run test:e2e` a réussi les trois scénarios en 56,1 s. Le parcours enrichi vérifie aussi la conversion de vitesse en km/h, l’affichage à 768 px, le tracé comparatif de deux frappes dans le practice et les deux courbes dans l’historique. `npm run typecheck` a réussi après ces ajouts. [Résultats Playwright](../.run/e2e/83cfac44-a44e-4916-a939-d92fb12a0d85/playwright-results.json)

Les captures ont été lues à leur taille de rendu pour vérifier le terrain, la lisibilité des valeurs et unités, les superpositions du diagnostic et l’agencement mobile. [Practice bureau](../.run/validation/practice-desktop.png) · [Laboratoire bureau](../.run/validation/laboratoire-desktop.png) · [Practice mobile](../.run/validation/practice-mobile.png)

### Benchmark optique

`scripts/benchmark.ps1` a analysé 13 clips avec trois méthodes. Sur les onze frappes du jeu, le mode hybride a détecté huit départs exploitables et manqué trois frappes. Les deux témoins sont restés sans faux positif. Les erreurs, les résultats ventilés et les durées sont disponibles dans le [rapport du benchmark](BENCHMARKS.md).

### Limites de validation

Les contrôles utilisent des références analytiques et des séquences générées. La précision sur des frappes réelles, la reproductibilité entre smartphones, l’écart de carry face à une référence instrumentée et les performances GPU matérielles restent à établir. [Protocole expérimental](VALIDATION_PROTOCOL.md) · [Limites connues](KNOWN_LIMITATIONS.md)
