# Mesure optique latérale

Le moteur `engines/vision` transforme des positions observées dans une vidéo en une vitesse et un angle **projetés** dans le plan de frappe. Le plan (z = 0) doit contenir l’axe vers la cible et la verticale. La reconstruction exprime (x) vers la cible et (y) vers le haut, avec l’origine au centre de la balle immobile. Le moteur fonctionne sans estimation de profondeur libre et sans mesure de rotation.

## Temps d’acquisition

FFprobe lit le conteneur, le codec, les dimensions codées, la rotation d’affichage, la durée, les cadences déclarées, la base de temps et le PTS de chaque image présentée. Le moteur compare le nombre d’images à celui décodé par FFmpeg en mode passthrough. Les images du laboratoire portent le même index, dans la même orientation. Les PTS absents restent nuls. Le suivi passe alors aux indices d’image. Le calcul du temps d’acquisition exige des PTS source strictement croissants, une unité temporelle connue et une chronologie justifiée. [Documentation FFprobe](https://ffmpeg.org/ffprobe.html) · [Documentation FFmpeg](https://ffmpeg.org/ffmpeg.html)

En mode natif, (t_i = PTS_i - PTS_0) après conversion en secondes. L’utilisateur atteste que cette chronologie représente le temps d’acquisition lorsqu’un fichier externe laisse cette information incertaine. Ce mode conserve les écarts d’une cadence variable. En mode export uniforme, (t_i = i/f_{capture}) après confirmation d’une cadence d’acquisition uniforme et d’une correspondance image pour image. Une cadence variable ou des horodatages incohérents empêchent la correction uniforme. La cadence de présentation médiane, les indices d’export et un éventuel réglage de cadence Android sont présentés comme diagnostics. Un réglage déclaré par le téléphone ne garantit pas la cadence effectivement enregistrée. L’essai synthétique interne connaît sa chronologie par construction. [Cadence de capture Android](https://developer.android.com/reference/android/media/MediaRecorder#setCaptureRate(double)) · [Métadonnée MPEG4Writer](https://android.googlesource.com/platform/frameworks/av/+/eff2f387a3/media/libstagefright/MPEG4Writer.cpp)

Le prototype accepte H.264 et H.265 dans MP4 ou MOV lorsque FFmpeg prend en charge le codec. Les limites sont de 20 secondes, 5 000 images, 400 Mio et 8,5 mégapixels. La rotation d’affichage est prise en compte par pas de 90 degrés. Les pixels vidéo doivent être carrés. Une cadence physique inférieure à 27 i/s est déclarée insuffisante. À 30 i/s, une balle à 70 m/s parcourt environ 2,33 m entre deux images. Une analyse valable dépend du nombre d’images où la balle est visible, même lorsque la lecture et le décodage aboutissent.

## Géométrie mesurée

OpenCV détecte les coins intérieurs du damier en résolution affichée. La calibration demande cinq vues distinctes au minimum avec des positions et inclinaisons variées. Elle ajuste une caméra sténopé avec les coefficients radiaux (k_1, k_2) et tangentiels (p_1, p_2). Le terme (k_3) est fixé à zéro dans cette version. Les résultats incluent la matrice intrinsèque, l’erreur RMS en pixels par vue et les vues écartées. [Documentation OpenCV calib3d](https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html).

Une photo dédiée d’un damier vertical dans le plan de capture établit la pose ((R, t)) à l’aide de la longueur mesurée des cases et de `solvePnP`. La photo et la vidéo gardent le même mode optique, le même cadrage et la même orientation. Le point cliqué pour la balle immobile définit l’origine locale. Le choix du côté cible détermine le sens de (x). Le moteur vérifie l’erreur de reprojection du damier de pose et l’angle de vue du plan.

Après correction de la distorsion, un pixel définit un rayon normalisé (r_c = (u', v', 1)). Son origine dans le repère du damier est (o = -R^T t) et sa direction (d = R^T r_c). L’intersection avec (z = 0) est (o - (o_z / d_z)d). Les rayons rasants ou intersectant derrière la caméra sont écartés. Le diamètre connu de la balle, par défaut 42,67 mm, dimensionne la zone de détection. L’échelle métrique est déterminée par le damier.

Le profil simplifié utilise une homographie issue de quatre coins d’un rectangle mesuré dans le même plan. Le modèle établit l’échelle et la perspective locales. La distorsion reste hors modèle et l’incertitude de géométrie globale demeure inconnue. Les mesures de ce profil gardent une qualité limitée. [Guide et limites de la calibration](CALIBRATION_GUIDE.md)

## Suivi préliminaire en pixels

Le moteur `pixel-track/1.2` utilise une médiane des cinq premières images et recherche de petits motifs circulaires clairs ou sombres à plusieurs échelles. Il cherche une disparition persistante près d’un motif stationnaire puis associe les composantes mobiles par continuité spatiale et cohérence avec ce départ. Une trace retenue exige au moins trois positions et un déplacement supérieur à 1,8 diamètre apparent. Des traces concurrentes de support semblable empêchent de publier une trajectoire. La recherche travaille jusqu’à 960 pixels sur le plus grand côté, puis convertit les coordonnées vers les pixels de l’image originale.

Quand aucune trace mobile n’est sûre, une vérification indépendante recherche un centre clair, compact, parfois masqué en partie par le club. Le seuil de segmentation est 205/255, avec un cœur ≥ 220 et un contraste ≥ 45 niveaux. Le petit axe doit atteindre 7 pixels, le grand axe rester sous 12 % de la petite dimension, le rapport des axes atteindre 0,58 et le remplissage rester entre 60 et 91 %. Une baisse d’au moins 40 niveaux et 55 % du contraste doit persister sur six images après six images de présence. Le contrôle exige au moins 90 % de présence avant et 90 % d’absence après. Il rejette une scène instable ou plusieurs événements possibles. Une disparition peut être une occultation. Le résultat indique donc un départ probable et conserve le dernier centre stationnaire séparément, sans le compter comme point de vol.

Le diagnostic expose chaque centre retenu, les candidats, le déplacement depuis le centre stationnaire, et la distance depuis le dernier centre. Un changement de contenu important, une image sombre ou un nombre de points faible produit un conseil. Le tracé se limite à la portion suivie. Un départ trop rapide, une trace floue, une caméra mobile, une balle très petite ou un départ en dehors du début filmé peuvent rendre la détection insuffisante. La qualité est heuristique.

Les indices d’image et les écarts de présentation valides permettent l’association sans fixer une cadence physique. [L’estimation automatique](AUTOMATIC_ANALYSIS.md) contrôle la taille de la balle au repos, la cohérence du mouvement initial et les indices de cadence. Le moteur calibré peut ensuite relire la vidéo archivée. La trace en pixels reste consultable après une tentative d’ajustement métrique infructueuse.

## Détection et ajustement

La vidéo commence avec une balle immobile suffisamment contrastée. La médiane de 3 à 10 images initiales sert de référence. Une correction par médiane compense un changement global d’exposition. Trois méthodes sont disponibles dans le laboratoire et le benchmark.

| Méthode | Signal utilisé |
|---|---|
| `background` | Différence absolue avec le fond initial |
| `interframe` | Différence entre images et contrôle avec le fond initial |
| `hybrid` | Différence avec le fond dans une zone de mouvement dilatée |

Une fermeture morphologique rassemble les composantes. Les dimensions, la surface et l’élongation filtrent les objets trop petits ou trop grands. Le contraste local permet de traiter aussi des balles sombres. Un changement persistant près du départ ouvre une fenêtre de suivi. Des paires de candidats produisent des hypothèses déterministes de déplacement. Le suivi sélectionne les approximations compatibles avec le point de départ, le temps physique, la vitesse, le sens de progression et les images manquantes. Deux traces concurrentes de qualité similaire donnent un résultat indisponible.

L’ajustement des points utilise la position métrique et les PTS physiques sur une fenêtre de 160 ms au maximum. Il exige au moins quatre points et écarte les grands résidus. Une courbure verticale de (-g) est appliquée aux arcs ascendants compatibles avec ce modèle. Les trajectoires courtes près du sol utilisent un ajustement linéaire local. L’angle projeté est `atan2(vy, vx)` et la vitesse projetée la norme du vecteur dans le plan. L’instant de départ estimé provient du passage de la trace près de l’origine. Le résultat conserve un intervalle encadré par le dernier état immobile trouvé et la première position exploitable. Le contact avec le club peut se produire entre deux images.

L’indication d’incertitude locale propage la dispersion des résidus et un plancher d’erreur de localisation calculé avec la géométrie du damier. Quand le modèle de courbure est retenu, elle inclut également l’écart avec l’ajustement linéaire. Les erreurs systématiques comme l’échelle réelle du damier, le mouvement hors plan, le rolling shutter, le flou asymétrique et la dérive du cadrage sont hors de cette indication. Le niveau de qualité `usable` ou `limited` est une heuristique. L’indice `usable` demande au moins six images retenues et une incertitude locale de vitesse de 5 % ou moins.

Chaque image conserve les candidats détectés, la zone de recherche, le point retenu ou rejeté, le résidu lorsqu’il est calculable, le PTS et le temps physique. Un ajustement manuel utilise les coordonnées affichées et recalcule la trajectoire à partir d’une copie des observations. L’API conserve les révisions et les corrections.

## Validation et limites optiques

Le générateur `tools.synthetic.generator` fixe une caméra, des vues de damier et les valeurs physiques exactes dans un manifeste. Les graines déterminent la texture et le bruit du jeu de données. Le flou d’exposition est produit en intégrant plusieurs positions durant la prise de vue. La matrice de benchmark combine des angles, vitesses, cadences, perspectives, occultations, images manquantes, flou, objets concurrents et une erreur d’échelle contrôlée. Les témoins comprennent une balle immobile et une vidéo sans balle.

Le rapport `tools.synthetic.benchmark` conserve tous les cas, y compris les détections échouées et les erreurs de calibration. Les statistiques d’erreur sont calculées sur les mesures retournées et accompagnées du taux d’échec. La reproductibilité logicielle sur ce jeu permet de contrôler le traitement. Les vidéos réelles doivent couvrir les mouvements hors plan, reflets, ombres, changements de cadrage, passages de club devant la balle, stabilisation électronique et réglages d’exposition propres au téléphone.

Les méthodes étudiées pour une suite expérimentale comprennent l’association spatiale plus longue, un filtre de Kalman à horodatages variables, une estimation de taille apparente avec contrôle de flou, un deuxième angle synchronisé et une mesure optique de rotation. Un jeu annoté sur des frappes réelles permettra de comparer leur apport.
