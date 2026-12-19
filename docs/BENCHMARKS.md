# Benchmarks

## Mesure optique synthétique

```powershell
.\scripts\benchmark.ps1
```

Le benchmark génère 13 clips à partir de graines fixées, avec leurs damiers et valeurs de référence. Onze clips contiennent une frappe et deux sont des témoins sans frappe. Chaque clip est analysé avec trois méthodes. L’agrégation conserve les rejets et la ventilation par catégorie et montage. Les erreurs numériques portent sur les détections appariées.

| Méthode | Détections | Faux positifs | MAE vitesse relative | MAE angle |
|---|---:|---:|---:|---:|
| Fond fixe | 8/11 | 0/2 | 1,47 % | 0,034° |
| Entre images | 8/11 | 0/2 | 1,49 % | 0,033° |
| Hybride | 8/11 | 0/2 | 1,47 % | 0,034° |

| Indicateur hybride | n | MAE | RMSE | Biais | Médiane absolue | P95 absolu |
|---|---:|---:|---:|---:|---:|---:|
| Vitesse, m/s | 8 | 0,427 | 0,973 | +0,337 | 0,091 | 1,837 |
| Vitesse relative | 8 | 1,47 % | 2,55 % | +1,30 % | 0,28 % | 5,13 % |
| Angle vertical | 8 | 0,034° | 0,041° | −0,007° | 0,028° | 0,074° |
| Temps de départ, ms | 8 | 0,855 | 2,156 | +0,841 | 0,021 | 4,080 |

Le mode hybride présente 27,3 % de frappes manquées. Les cas conservés dans le dénominateur sont un driver sorti du champ à 30 i/s, un driver à 120 i/s sombre et fortement flou et un cas à 20 i/s. Sur le poste Windows, la médiane d’analyse était de 2,81 s lors du premier passage et de 3,07 s lors du passage avec les autres vérifications locales en cours, hors génération et calibration. [Rapport JSON du passage standard](../datasets/synthetic/generated/benchmark/report.json)

La géométrie et les accélérations nominales sont connues du générateur. Certains cas partagent des hypothèses avec l’ajustement, notamment la gravité et le plan de frappe. Le faible effectif et l’absence de données réelles limitent la portée des erreurs constatées sur les huit cas réussis.

## Simulation numérique

Sur un tir à 68 m/s, 12°, 2 300 tr/min et vent latéral de 4 m/s, le carry était de 205,655722 m avec un pas de 100 ms et de 205,655727 m avec des pas de 25 et 1 ms. Il s’agit d’un contrôle de convergence du calcul à paramètres fixes. Sur 25 appels de trois scénarios complets à 65 m/s et 13°, la médiane mesurée est de 47,9 ms et le 95e percentile de 66,1 ms dans le runtime Python local. Les paramètres et leur domaine d’emploi sont décrits dans le [modèle physique](PHYSICS_MODEL.md).

## Replay graphique

Sur 45 intervalles pendant un replay Chromium Headless à 1 440 × 980 px sous SwiftShader, le preset équilibré a donné une médiane de 100,0 ms et un P95 de 116,7 ms par image. Le preset léger a donné 50,0 ms et 66,6 ms. Ces mesures décrivent le rendu logiciel du navigateur de test et laissent les performances GPU matérielles à caractériser.

## Validation réelle

La mesure de vitesses réelles, la reproductibilité entre captures de smartphone et l’erreur de carry face à une référence instrumentée restent à établir. [Protocole de validation](VALIDATION_PROTOCOL.md)
