# Journal des versions

## 0.3.0 · Practice automatique

- Relancer `scripts/start.ps1` affiche le lien du Practice déjà actif. Les conflits de ports sont indiqués avant le démarrage de l’API et de l’interface.
- Import ou dépôt d’une vidéo, choix du club et lancement en un clic. Les séances sont créées par jour et par origine, la frappe est enregistrée automatiquement.
- Écran de progression, conseils sur les séquences difficiles, résultats partiels et démarrage du rejeu 3D à partir des points du moteur. L’historique permet de rouvrir le résultat.
- Estimation conditionnelle de l’angle, du temps et de l’échelle optique. Un départ probable peut être conservé sans valider une trajectoire.
- Références de rotation pour le driver, les bois, l’hybride, les fers 3 à 9 et le pitching wedge. Déviation latérale indisponible par défaut.
- Mode expert pour les analyses, le laboratoire, les calibrations, les réglages de détection et la simulation personnalisée. Ajout du coefficient de traînée et de la pente de portance.
- [Méthode et limites](AUTOMATIC_ANALYSIS.md) · [Rapport des essais](TEST_REPORT.md)

## Import vidéo progressif

- Inspection du MP4/MOV et suivi en pixels accessibles directement après la sélection de la vidéo, du club et de la session.
- Diagnostic dans le Practice sur les images d’origine, avec trajectoire observée, déplacement en pixels et navigation image par image.
- Calibration par quatre repères mesurés dans le plan du vol, profil réutilisable et accès au damier complet.
- Confirmation de la chronologie au moment du calcul physique. La vidéo reste enregistrée et les nouvelles mesures créent une révision.
- Migration des historiques existants et régressions Python et Playwright pour les vidéos ralenties, la cadence variable et les données manquantes.

## 0.1.0 · Prototype Windows

- Spécification du prototype Windows local, des contrats scientifiques et des conditions de validation du MVP.
- Montage de référence en vue latérale, avec reconstruction planaire et distinction entre observations, estimations, simulations et données indisponibles.
- Séparation de la provenance expérimentale et synthétique, et trajectoires du moteur physique comme source des données du practice.
- Calibration damier, ingestion H.264 et H.265, méthodes de détection comparées et correction auditée dans le laboratoire vidéo.
- Intégration RK4, trois scénarios explicites de rotation, vent configurable et dissipation au sol.
- Application locale avec sept vues, stockage SQLite, historique filtré et export CSV/JSON.
- Practice procédural avec cinq vues, lecture et comparaison des points physiques et profil 2D de repli.
- Générateur déterministe, scripts d’installation et de test Windows, benchmark synthétique et protocole d’expérimentation réelle.

Les [tests exécutés](TEST_REPORT.md) et le [registre d’anomalies](BUG_REGISTER.md) documentent la validation et les corrections au fil des phases.
