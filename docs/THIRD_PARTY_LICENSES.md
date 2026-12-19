# Dépendances et licences

Les versions résolues figurent dans [le verrou Python](../requirements.lock.txt) et [le verrou npm](../apps/web/package-lock.json). Les avis upstream et les licences des dépendances transitives restent dans leurs distributions.

| Dépendance directe | Licence indiquée par le projet |
|---|---|
| FastAPI, Uvicorn, Pydantic | MIT pour FastAPI et Pydantic, BSD-3-Clause pour Uvicorn |
| OpenCV / paquet Python headless | Apache-2.0 pour OpenCV, MIT pour les scripts d’empaquetage |
| NumPy, SciPy, httpx | BSD-3-Clause |
| Pillow | MIT-CMU |
| python-multipart | Apache-2.0 |
| Pytest | MIT |
| React, React DOM, React Router, Zustand | MIT |
| Three.js, React Three Fiber, Recharts | MIT |
| Vite et plugin React | MIT |
| Lucide | ISC, avec des icônes héritées sous MIT |
| TypeScript et Playwright | Apache-2.0 |
| Inter, Barlow Condensed | SIL Open Font License 1.1 |

FFmpeg et FFprobe sont des exécutables externes, utilisés en sous-processus. Le script de développement Windows récupère **Gyan Essentials 9.1**, vérifié par SHA‑256. Sa sortie `-L` indique GPL v3 ou ultérieure, avec `--enable-gpl --enable-version3` et les encodeurs libx264/libx265. Les binaires ne sont pas inclus dans le code source. Le bilan d’un produit distribué devra inventorier la compilation FFmpeg choisie, les options de traitement H.264/HEVC, les avis de licence et les bibliothèques liées des roues OpenCV. [Téléchargements FFmpeg](https://ffmpeg.org/download.html) · [Conditions FFmpeg](https://ffmpeg.org/legal.html)

Le terrain, les objets du practice et les séquences de validation sont produits par le projet. Les polices sont livrées localement via npm. Le rendu et le fonctionnement courant ne contactent aucun CDN.

Le [fond du Practice](PRACTICE_VISUAL.md) est une image originale générée pour l’interface. Les sources des valeurs numériques sont citées dans la [table des références de rotation](AUTOMATIC_ANALYSIS.md). Aucune nouvelle bibliothèque n’est nécessaire pour le parcours automatique.
