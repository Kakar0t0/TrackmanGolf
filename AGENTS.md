# Travailler sur Golf Launch Monitor

## Avant de modifier le code

- Partir du [README](README.md) et de l’[architecture](docs/ARCHITECTURE.md). Le développement et les vérifications se font sous Windows avec PowerShell.
- Respecter les interfaces entre acquisition, calibration, vision, physique, persistance et rendu. Faire évoluer les contrats et leurs consommateurs ensemble.
- Utiliser des dépendances locales et documenter les licences. L’installation peut demander un téléchargement initial. L’analyse, le rendu et le stockage restent locaux.
- Ne pas ajouter de télémétrie, de partage des vidéos ou de dépendance à un compte externe dans le parcours principal.

## Qualité scientifique

- Conserver les horodatages vidéo, les métadonnées et les réglages nécessaires à la reproduction d’une analyse. Distinguer le temps de présentation du temps d’acquisition.
- Employer le SI dans les moteurs et la persistance. Convertir les unités à l’affichage ou à l’export lorsque les unités sont indiquées.
- Indiquer pour chaque métrique son statut, son unité, sa méthode, sa version, ses hypothèses, sa qualité et l’incertitude si elle est calculable. Les statuts sont `MEASURED`, `ESTIMATED`, `SIMULATED` et `UNAVAILABLE`.
- Conserver une provenance de séance distincte du statut de chaque métrique. Séparer résultats synthétiques et sessions réelles dans les statistiques et les exports.
- En présence d’informations insuffisantes, rendre le motif visible. Une absence de valeur reste une donnée manquante. Les indices de qualité heuristiques portent une description et des seuils versionnés.
- Préserver les observations originales lorsque l’utilisateur corrige un point. Tracer les corrections et identifier la révision du résultat qu’elles produisent.
- Exposer au rendu les points horodatés du moteur physique. Le rendu peut interpoler à l’écran et déplacer la caméra sans changer la trajectoire.

## Vérification

- Tester le parcours affecté et conserver les cas échoués dans les rapports de validation. Décrire la configuration, les jeux de données, la version, les commandes et les résultats effectivement obtenus.
- Ajouter une régression ciblée lorsque la correction couvre un cas laissé sans vérification. Examiner les captures issues de l’application lorsqu’un changement modifie l’interface.
- Tenir à jour le [registre d’anomalies](docs/BUG_REGISTER.md), les [limites](docs/KNOWN_LIMITATIONS.md) et le [journal des versions](docs/CHANGELOG.md). Les captures de joueurs, traces et résultats volumineux restent dans le stockage local ignoré par le contrôle de version.
