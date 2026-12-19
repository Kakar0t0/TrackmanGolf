# Analyse automatique du Practice · 0.3.0

## Ce que voit le joueur

Le Practice attend un MP4 ou MOV et un club. **Analyser ma frappe** envoie uniquement ces deux champs. L’API archive le fichier et l’analyse dans la même file locale que les imports experts. Le lecteur ouvre le vol intermédiaire dès que le rendu est disponible. **Nouvelle frappe** efface la sélection à l’écran et conserve le résultat dans l’historique.

Une vue de côté ne permet pas de retrouver la profondeur, l’azimut, la rotation réelle ni la déviation du coup. L’application montre les résultats disponibles même si le calcul s’arrête à la trajectoire dans l’image ou à l’angle. La caméra du practice 3D peut tourner autour d’un vol calculé sous hypothèses. Cette liberté de point de vue ne fournit aucune observation supplémentaire du coup.

## Temps de capture

Le décodage conserve les PTS originaux, l’orientation et les métadonnées. Le suivi en pixels peut utiliser l’ordre des images. Pour la vitesse, `lateral-ball/1.0` évalue une horloge conditionnelle distincte. Les champs `t_s`, `physical_fps` et l’attestation de l’utilisateur restent vides ou faux pendant l’estimation automatique. Les champs `estimated_t_s` et `automatic.estimated_fps` portent les estimations. Les CSV du diagnostic séparent les trois chronologies.

Les contrôles communs refusent les horodatages manquants, non croissants ou répétés, les marqueurs de montage reconnus et les intervalles non compatibles à 10 % d’une période près avec une, deux ou trois périodes médianes de présentation. Les intervalles doubles ou triples sont conservés quand les PTS servent d’horloge. Les seuils ci-dessous sont des choix heuristiques du prototype.

| Cas | Indices nécessaires | Horloge utilisée |
|---|---|---|
| `configured_native` | Cadence configurée Android à 2 % près des PTS médians, sans indice de ralenti ou de changement de cadence. | PTS soustraits du PTS initial. |
| `camera_high_rate` | Marque et modèle du téléphone, cadence médiane ≥ 99 i/s, moyenne et cadence du flux concordantes à moins de 2 %, sans indice détecté de réencodage ou de ralenti. | Mêmes intervalles que les PTS. |
| `configured_slow` | Cadence configurée et rapport entier de 2 à 16 avec la lecture, tolérance de 1 %, présentation uniforme à 3 % près, sans indice de réencodage. | Index divisé par la cadence configurée. Chaque image de capture est supposée présente une seule fois. |
| Autres fichiers | Informations insuffisantes ou contradictoires. | L’angle apparent et les positions en pixels peuvent rester disponibles. |

Un réglage de capture ne prouve ni la cadence réellement atteinte ni la conservation de chaque image. Un montage discret, des images dupliquées à PTS distincts ou des métadonnées héritées peuvent tromper ces contrôles. Un encodeur standard peut aussi être présent sur un original. Pour une cadence configurée directement compatible, la simple mention d’une bibliothèque d’encodage est conservée au diagnostic. Un éditeur reconnu exclut l’estimation. Les vidéos sans indice de capture indépendant restent sans vitesse même si la lecture est parfaitement régulière. [Android MediaFormat, cadence d’acquisition](https://developer.android.com/reference/android/media/MediaFormat#KEY_CAPTURE_RATE) · [Android, profils haute cadence](https://developer.android.com/reference/android/media/CamcorderProfile) · [FFprobe](https://ffmpeg.org/ffprobe.html)

## Échelle et angle

Le détecteur `pixel-track/1.2` cherche un objet compact stationnaire sur les cinq premières images, puis son départ et un mouvement cohérent. Il conserve les centres, les largeurs apparentes et les déplacements en pixels de l’image orientée. Une forte instabilité du fond empêche l’estimation physique. Une [disparition durable isolée](COMPUTER_VISION.md#suivi-préliminaire-en-pixels) autorise un départ probable. Dans ce cas, le Practice marque la dernière image de présence et laisse la vitesse et la trajectoire indisponibles.

- **Direction**. Les six premiers centres mobiles au maximum sont rapportés au centre immobile. Le signe du déplacement fixe le sens de jeu. Le calcul demande au moins trois positions, une progression horizontale monotone d’au moins deux diamètres et un déplacement d’au moins trois diamètres. La pente est ajustée en passant par le départ. Une direction hors de −5° à 65° ou un résidu perpendiculaire supérieur à 0,4 diamètre bloque la projection. L’angle reste une estimation sous hypothèse de vue de côté et de téléphone de niveau.
- **Diamètre**. À chaque image de référence, la composante connexe autour du centre est découpée à mi-contraste. Le diamètre équivalent est `sqrt(4 × aire / π)`. Le contrôle impose une médiane d’au moins 8 pixels dans l’image de recherche, un contraste de référence ≥ 32 niveaux, un rapport des axes ≥ 0,82, un taux de remplissage de 64 à 91 %, un centre stable et une étendue des diamètres ≤ 12 % de la médiane. Le profil est ramené aux pixels de la résolution d’origine. Les largeurs mobiles peuvent s’écarter au maximum de 55 % du diamètre et leur étendue reste ≤ 40 % de celui-ci.
- **Échelle**. La valeur de référence de 0,04267 m est le minimum réglementaire. Une balle plus grande crée un biais. La division par le diamètre médian donne une échelle en m/px près de la position de départ. Le modèle suppose des pixels carrés, un plan de vol presque parallèle au capteur et une profondeur quasi constante. Le zoom, le recadrage, le grand-angle et la perspective peuvent fausser cette approximation. Une focale nominale seule ne détermine ni la pose ni la distorsion. Les profils optiques du mode expert corrigent explicitement la perspective ou la distorsion selon la méthode. [Règles de matériel USGA, taille de la balle](https://www.usga.org/equipment-standards/equipment-rules-2019/equipment-rules/part-4-rule-4.html)
- **Vitesse**. Avec au moins quatre centres, une cadence d’au moins 50 i/s et une horloge admissible, le moteur réutilise `fit_track` sur les six premières positions au maximum. Il vérifie la fenêtre du départ, le résidu et la vitesse. Il écarte une incertitude locale d’ajustement au-delà de 12 % de la vitesse, un désaccord angulaire supérieur à 4° ou un départ non ascendant. L’incertitude locale de vitesse combine en quadrature celle de l’ajustement et la sensibilité au diamètre, avec une erreur de diamètre au moins égale à un pixel de recherche. Les biais de temps, de pose et de perspective restent inconnus. La projection automatique garde une qualité limitée. Les indicateurs `accepted` et `fit_accepted` distinguent l’observation et l’ajustement.

## Rotation par club

Les paramètres de `club-spin/1.0` reprennent deux grandeurs des moyennes PGA 2023 publiées en 2024. Ce sont des repères de plein swing professionnel. Le modèle ne connaît pas la rotation individuelle d’un joueur amateur. La table de référence est locale et ne contient aucune distance. [Trackman, provenance de l’étude](https://www.trackman.com/blog/introducing-updated-tour-averages) · [Table de vitesses et rotations](https://carryandspin.com/learn/trackman-pga-tour-averages/) · [Trackman, variations du spin](https://www.trackman.com/blog/spin-rate)

| Club | Vitesse de balle de référence (mph) | Rotation de référence (tr/min) |
|---|---:|---:|
| Driver | 171 | 2 545 |
| Bois 3 | 162 | 3 663 |
| Bois 5 | 156 | 4 322 |
| Hybride | 149 | 4 587 |
| Fer 3 | 145 | 4 404 |
| Fer 4 | 140 | 4 782 |
| Fer 5 | 135 | 5 280 |
| Fer 6 | 130 | 6 204 |
| Fer 7 | 123 | 7 124 |
| Fer 8 | 118 | 8 078 |
| Fer 9 | 112 | 8 793 |
| Pitching wedge | 104 | 9 316 |

La conversion des références en m/s et rad/s précède le calcul. Pour une vitesse de balle issue de l’image `v`, l’hypothèse centrale vaut `ω_ref × v / v_ref`. Cette proportionnalité est une heuristique du projet. Les variantes à 70 % et 130 % explorent la sensibilité du vol. Les trois vitesses sont arrondies à 50 tr/min à l’interface du simulateur. Elles ne constituent pas un intervalle de confiance.

L’estimation est limitée aux vitesses comprises entre 45 % et 135 % de la référence et aux angles de 1° à 55°, avec une borne de 14 000 tr/min pour les variantes. Un club ajouté au sac utilise le représentant de sa catégorie, soit driver, bois 3, hybride, fer 7 ou pitching wedge. Le putter et la catégorie personnalisée sans type connu restent sans hypothèse automatique. Les contrôles hors domaine conservent les observations et les paramètres de lancement disponibles.

## Lecture des résultats

L’API affecte le statut `MEASURED` aux observations directes, `ESTIMATED` à l’échelle, l’angle, la vitesse, la cadence déduite et la rotation conditionnelle, `SIMULATED` aux résultats du [moteur de vol](PHYSICS_MODEL.md) et `UNAVAILABLE` aux valeurs absentes. Une rotation saisie manuellement sert d’entrée de simulation et laisse le spin observé indisponible. Le vol automatique suppose un départ au sol et un axe sans inclinaison. La déviation latérale reste indisponible avec le vent par défaut. Un vent de travers explicite peut produire une dérive simulée.

L’indicateur de fiabilité de la version 0.3.0 vaut **insuffisante pour le vol** sans trajectoire, **limitée** pour les estimations automatiques, les repères ou un ajustement limité, et **modérée** pour un ajustement calibré exploitable au damier (au moins six points et incertitude locale de vitesse ≤ 5 %). Ces indications heuristiques n’expriment aucune probabilité. Les valeurs grand public sont arrondies pour la lecture. Le mode expert expose les unités, hypothèses, incertitudes locales, versions, diagnostics et valeurs plus détaillées.
