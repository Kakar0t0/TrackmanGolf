# Architecture du launch monitor

## Faisabilité et choix de cadrage

La configuration de référence place le smartphone sur trépied, en vue latérale d’un départ vers un filet. Une calibration détermine comment intersecter les rayons de la caméra avec le plan vertical de la frappe. Les premières positions observables permettent d’ajuster une vitesse et un angle **projetés dans ce plan**. L’écart entre le trajet réel et le plan reste inconnu tant qu’une deuxième information de profondeur fait défaut.

Le débit vidéo détermine le nombre d’observations disponibles. Avec une zone visible de 1,5 m et une vitesse projetée de 60 m/s, la balle traverse cette zone en 25 ms. Cette durée correspond à environ six périodes à 240 i/s, trois à 120 i/s et moins de deux à 60 i/s. La garantie temporelle et la netteté comptent autant que la cadence nominale. L’application peut accepter les formats et cadences pris en charge puis refuser une mesure lorsque la séquence contient trop peu de points.

Le moteur de vol exploite les conditions initiales observables et des paramètres explicites de l’air, du spin et du terrain. Le résultat est une simulation conditionnelle. La validation de la mesure vidéo et la validation du modèle de vol sont deux expériences avec des références distinctes.

## Composants et responsabilités

| Composant | Emplacement | Responsabilité |
| --- | --- | --- |
| Acquisition et vision | `engines/vision` | Décoder le média, associer les PTS aux images, calibrer, détecter, suivre et reconstruire la portion initiale. Conserver les diagnostics de décision. |
| Physique | `engines/physics` | Calculer le vol et le mouvement au sol en unités SI, avec les paramètres explicites de la balle, de l’air et du terrain. |
| Contrats | `packages/contracts` | Décrire la provenance, les unités, les statuts et les structures échangées par l’API et ses consommateurs. |
| API et persistance | `apps/api/golf_api` | Orchestrer les moteurs, stocker les configurations et sessions, versionner les résultats, servir les diagnostics et exports. |
| Interface locale | `apps/web` | Assistant de calibration, import, laboratoire, practice Three.js, sac, historique et paramètres. |
| Jeux et tests | `datasets`, `tests` et `tools` | Générer les références synthétiques, préparer les essais physiques et isoler la validation scientifique de l’implémentation. |

FastAPI publie les routes et les schémas de requête dans OpenAPI. Pydantic valide les entrées et le contrat TypeScript décrit les réponses consommées par l’interface. SQLite et les fichiers locaux constituent le stockage du prototype Windows. L’API coordonne les écritures. Les moteurs scientifiques reçoivent leurs paramètres et calculent leurs résultats sans accès à la base de données. Le navigateur superpose les observations aux images et relit les points de vol calculés. Le fonctionnement principal est local.

## Coordonnées, unités et horloges

- Repère physique droit. `x` pointe vers la cible, `y` vers le haut et `z` vers la droite en regardant la cible. Les observations dans le plan sont exprimées en mètres relativement au centre immobile de la balle. Le vol simulé part de `x=z=0` avec une garde au sol fournie par la configuration de calibration. Le champ `y_m` du vol est la garde au sol au-dessus du terrain physique plan. Le rendu ajoute le rayon pour placer le centre de la balle.
- Le repère vidéo utilise les pixels de l’image décodée et un axe vertical qui pointe vers le bas. La calibration s’applique à cette image et à son orientation exacte. La résolution, l’orientation, l’objectif, le zoom et la position du trépied font partie de la configuration à contrôler.
- FFprobe lit les PTS en unités du flux. Le moteur conserve `pts_s` pour le temps de présentation et `t_s` pour le temps physique depuis la première image. Le mode natif garde les intervalles réels après attestation de leur correspondance avec le temps de capture. Pour le mode export uniforme, l’utilisateur indique la cadence d’acquisition et atteste que l’export conserve chaque image une fois. Le moteur vérifie l’uniformité de la chronologie de présentation.
- Un départ détecté entre deux images a une résolution bornée par cet intervalle. Si une valeur affinée vient de l’ajustement, elle doit rester identifiée comme estimation.
- Les sorties scientifiques conservent les mètres, secondes, kilogrammes, m/s et pascals. Les angles et le spin peuvent être présentés en degrés et tr/min à une frontière dont l’unité est explicite.

## Données, révisions et export

Une session associe une origine à un ensemble de frappes. Chaque frappe référence un club, sa vidéo source, ses paramètres de détection et ses versions d’algorithmes. La calibration est nullable à l’import. Lorsqu’un profil est appliqué, son origine doit correspondre à celle de la session. Le marqueur du générateur synthétique protège les sessions réelles de ses clips. Le choix de la session qualifie la provenance d’un fichier dépourvu de ce marqueur. Un profil complet conserve les paramètres optiques et son contrôle de reprojection. Un profil par repères conserve la correspondance planaire, l’image d’origine et les dimensions saisies.

Par défaut, `data/golf.sqlite3` contient les sessions, les clubs, les calibrations, les traitements et leurs révisions. Les images de calibration et les vidéos sources sont conservées dans `data/calibrations` et `data/shots` sous des identifiants générés. Les analyses terminées enregistrent les métadonnées et les observations par image dans leur révision initiale. Le laboratoire redécode l’image originale à la demande. Les analyses qui échouent avant l’enregistrement d’une révision conservent leur état, leur motif d’échec et leur vidéo source.

Dans le Practice, `POST /api/shots` attend uniquement `file` et `club_id`. Si `session_id` est absent, l’API vérifie le club et analyse le marqueur de provenance du fichier sauvegardé. Une création de séance idempotente et l’insertion de la frappe partagent une transaction SQLite. L’identifiant UUIDv5 regroupe les imports par jour local du poste et origine. Un fichier sans marqueur du générateur est classé réel. Le mode expert accepte les séances explicites, notamment pour déclarer une vidéo de validation externe. Une vidéo marquée synthétique ne peut pas entrer dans une séance réelle.

Le worker archive l’inspection FFprobe avant le suivi OpenCV. La progression distingue l’import, le suivi dès 15 %, les paramètres à 80 % et la préparation du vol à 92 % si le départ est exploitable. Seule la révision écrite fait passer la tâche à 100 %. La page `/practice/:id` relit l’état par identifiant, y compris au rechargement. L’historique ouvre cette même page et le mode expert conserve la sélection.

Sans profil, `engines/vision/automatic.py` complète les observations de `pixel-track/1.2` et conserve séparément les temps estimés. Les champs `vision.automatic`, `quality.departure_candidate` et `vision.club_reference` sont optionnels afin de relire les analyses antérieures. Le moteur de vol reçoit une condition initiale estimée et des variantes de rotation issues de `engines/physics/clubs.py`, ou les paramètres manuels du mode expert. Le lecteur démarre après initialisation du rendu, interpole les points horodatés et conserve un profil 2D de repli. [Décisions, seuils et références](AUTOMATIC_ANALYSIS.md)

`POST /api/shots/{id}/calibrations/plane` crée un profil à partir d’une image décodée de cette prise. `POST /api/shots/{id}/measure` applique un profil sauvegardé et un mode temporel choisi à la vidéo archivée. Le suivi existant est conservé si l’échelle ou le temps reste manquant. Quand les deux sont disponibles, le moteur relance l’ajustement calibré et ouvre une révision. La simulation et l’association au profil sont publiées dans la même transaction. Une tentative d’ajustement peut garder la trace en pixels avec un motif de mesure indisponible.

Au démarrage, une migration transactionnelle rend la référence de calibration optionnelle dans les bases antérieures et ajoute le champ d’inspection. Les identifiants, fichiers et révisions existants sont conservés. Une vérification des clés étrangères précède la validation de la transaction.

La file locale exécute un import à la fois. Une demande annulée reste dans l’historique et la base bloque la publication ultérieure de ses résultats. Après un redémarrage, les analyses interrompues sont marquées en échec. La correction manuelle rejoue les annotations depuis la dernière révision de suivi calibré, puis recalcule le départ et le vol. Les révisions antérieures restent disponibles. L’action datée conserve le motif et l’état précédent du point. Chaque correction et chaque nouvelle simulation produisent une révision. La transaction SQLite vérifie la révision de départ avant la mise à jour.

Chaque métrique expose une valeur nullable, une unité, un statut, une méthode et une version. Les champs d’incertitude, de qualité et d’hypothèses indiquent ce qui a été calculé. `MEASURED` convient aux observations directes comme le nombre de points exploitables. `ESTIMATED` couvre les paramètres inférés à partir des points et de la géométrie. `SIMULATED` couvre les sorties du moteur physique et `UNAVAILABLE` conserve une valeur nulle et un motif. Une analyse peut être terminée alors que les images restent insuffisantes pour une estimation. L’historique présente des groupes d’origine distincts et les exports conservent le statut de chaque métrique. Les métriques de vol de l’historique correspondent au scénario de rotation intermédiaire enregistré. Le manifeste du générateur porte les références synthétiques.

## Limites de confiance, risques et réponses

| Risque | Conséquence | Réponse du prototype |
| --- | --- | --- |
| Vidéo ralentie, cadence variable ou PTS incomplets | Échelle de temps arbitraire | Exiger des PTS cohérents, distinguer chronologie native et export uniforme, et conserver les conditions d’acquisition déclarées. |
| Caméra déplacée ou chaîne d’image modifiée | Biais métrique malgré une trajectoire plausible | Vérifier les propriétés accessibles, afficher la configuration à confirmer et recalibrer si le montage change. |
| Hors-plan et distorsion résiduelle | Vitesse et angle biaisés | Restreindre la méthode au montage latéral contrôlé, publier les résidus et identifier les valeurs comme projetées. |
| Flou, bruit, occultation ou club dans la zone de départ | Manque de points ou faux départ | Filtrer géométriquement et temporellement, exposer les diagnostics, déclarer l’échec lorsque la trajectoire ne tient pas. |
| Coefficients aérodynamiques et spin inconnus | Dispersion des prévisions de carry | Scénarios de spin explicites et paramètres conservés. Comparaison terrain à préparer par modèle de balle et conditions de capture. |
| Vidéo malformée ou volumineuse | Débordement du temps, de la mémoire ou du disque | Limites d’import et de traitement, décodage sans shell, stockage sous identifiants internes, détection des erreurs et annulation. |
| Correction ou annulation pendant le traitement | Résultat incohérent ou calcul périmé | Publier seulement les analyses terminées, associer les résultats à une révision et refuser les mises à jour concurrentes incompatibles. |
| Dépendance ou codec différent selon le poste | Import imprévisible | Vérifier localement les versions et décodeurs. Identifier un format indisponible par une erreur d’import claire. |

## Contrats futurs pour le mobile

La capture native future pourra retourner un média, l’orientation, les dimensions, le temps monotone par image ou les paramètres d’export, l’identifiant de caméra et l’intrinsèque si disponible. Ces champs resteront compatibles avec le stockage des captures de bureau. Une source iOS AVFoundation ou Android Camera2 pourra compléter l’acquisition sans redéfinir la persistance des mesures. La première validation de la capture sous Windows fixe le seuil d’entrée de cet effort. Une machine de compilation distante pourra être étudiée pour la livraison iOS.

## Références techniques

- [Documentation FFprobe](https://ffmpeg.org/ffprobe.html) pour les flux, images et horodatages.
- [OpenCV calib3d](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html) pour la projection, la pose, l’intrinsèque et la distorsion.
- [SQL SQLite et transactions](https://www.sqlite.org/lang_transaction.html) pour l’atomicité de la persistance locale.
