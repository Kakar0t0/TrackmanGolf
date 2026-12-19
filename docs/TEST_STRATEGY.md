# Stratégie de vérification

Vérifier sous Windows avec `./scripts/test.ps1`. Le script enchaîne Pytest, TypeScript, la compilation Vite et Playwright. Exécuter `./scripts/test.ps1 -SkipE2E` pour les suites Python et la compilation web. Les résultats d’une exécution figurent dans le [rapport de tests](TEST_REPORT.md).

## Vérifications numériques et optiques

| Suite | Vérifications observables |
|---|---|
| `tests/unit/test_automatic.py` | Départ probable isolé, chronologie conditionnelle, cadence variable, ralentis, diamètre incertain, références de spin et refus hors domaine. |
| `tests/unit/test_vision_timing.py` | Ordre des PTS, cadences de 30, 60, 120 et 240 i/s, cadence variable, déclaration d’un export ralenti et refus d’une chronologie incohérente. |
| `tests/unit/test_vision_geometry.py` | Projection et déprojection métriques, distorsion, lecture de l’orientation EXIF. |
| `tests/scientific/test_vision_pipeline.py` | Calibration à partir du damier, H.264 et HEVC, rotation, écart à la vérité synthétique, absence de départ, extraction PNG, refus des entrées invalides, correction et annulation. |
| `tests/scientific/test_physics.py` | Solution analytique sans air, énergie, forces, dissipation au rebond et au roulement, densité, vent, symétrie, raffinement du pas d’intégration. |
| `tests/integration/test_api_workflows.py` | FastAPI, SQLite à la réouverture, fichiers et formats invalides, annulation, simulation et révisions, séparation des origines et exports. |

Les tests optiques héritent des paramètres et de la vérité enregistrés par le générateur. La graine fixe permet de reproduire les entrées. Le [benchmark](BENCHMARKS.md) compte aussi les détections manquées sur les clips positifs. Les erreurs de vitesse et d’angle s’appliquent aux détections exploitables. Les essais photographiques sur des frappes réelles suivent le [protocole expérimental](VALIDATION_PROTOCOL.md).

## Vérifications dans le navigateur

`apps/web/playwright.config.ts` démarre une API et un serveur web sur deux ports locaux dédiés. Chaque exécution crée ses propres acquisitions synthétiques et sa propre base SQLite dans `.run/e2e/`. Le bouton doit indiquer les éléments manquants et devenir disponible avec une vidéo valide et un club. Seul l’import en mode expert demande une séance explicite. Les tests contrôlent le suivi initial, les métadonnées, les points d’origine, la calibration par damier ou par repères, puis la mesure de la vidéo déjà enregistrée. Ils comparent le dernier temps du replay au dernier point du moteur et contrôlent les révisions, la provenance et les exports. La préparation ferme Vite en mémoire et demande l’arrêt de son processus d’API via le fichier de contrôle de l’exécution.

Le Practice direct est vérifié sur un espace neuf. Le test fournit un MP4 synthétique avec un indice de cadence configurée, sélectionne un fer puis un driver, contrôle le lancement automatique du rendu et rouvre la première frappe depuis l’historique. Une vidéo ralentie sans cadence exploitable, une balle immobile et un fichier cassé vérifient les résultats partiels et les erreurs. Le test tactile contrôle un départ probable avec trop peu de points.

Chromium sans interface visible exécute le rendu WebGL via SwiftShader. Les tests contrôlent le débordement à 360, 390, 412 et 768 px de large et produisent les captures du practice et du laboratoire dans `.run/validation/`. L’inspection des captures porte sur les alignements, la lisibilité, les superpositions, le contraste et l’espace occupé par les contrôles. Les traces et images d’échec restent attachées au dossier de l’exécution. Ces essais de navigateur ne qualifient pas les appareils iOS et Android physiques.

## Préparation des prochaines campagnes

Rejouer les tests avant tout changement de contrat, de calibration, de décodage, d’ajustement ou de rendu. Conserver un jeu réel de validation indépendant des réglages de l’algorithme. Mesurer la latence et la mémoire sur les machines et téléphones cibles, puis documenter les cas de perte du suivi, les faux départs et les biais entre configurations. Une qualification commerciale exige les essais de précision et de reproductibilité du protocole réel.
