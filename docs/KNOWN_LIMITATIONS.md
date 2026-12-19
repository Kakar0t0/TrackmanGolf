# Limites connues

## Observabilité de la frappe

- Le [mode automatique](AUTOMATIC_ANALYSIS.md) utilise 42,67 mm comme diamètre supposé. La taille apparente fournit une échelle locale. La profondeur, l’horizontalité de l’appareil et la configuration optique ne sont pas établies par cette seule observation. Une balle plus grande ou un départ en biais peuvent produire une vitesse erronée.
- Les fichiers sans information de capture exploitable, les exports montés ou les vidéos trop courtes peuvent rester sans vitesse ni simulation. Une disparition après plusieurs images stables autorise un départ probable. Une occultation prolongée peut provoquer la même observation. Ces cas restent séparés du suivi confirmé.
- Un smartphone en vue latérale mesure des positions dans un plan vertical supposé connu. Une balle qui s’en écarte produit un biais d’échelle ou d’angle difficile à déceler. La direction horizontale réelle, la profondeur, l’axe de rotation et le backspin nécessitent une observation supplémentaire.
- Le départ se situe entre des images. Sa résolution et son incertitude dépendent des PTS, de la visibilité et de la précision du modèle utilisé pour l’inférer.
- L’intrinsèque et la pose peuvent changer avec le zoom, l’objectif, la stabilisation, le mode d’enregistrement, le recadrage ou la position du trépied. Le prototype vérifie les dimensions affichées. La stabilité du montage et l’alignement du damier avec le plan de vol se vérifient pendant l’installation.
- Exposition longue, club dans le champ, reflets, ombres, compression, occultations et textures peuvent réduire la qualité du suivi. Le nombre de points dépend aussi de la vitesse, de la zone filmée et de la cadence physique.
- Une cadence nominale ou une moyenne de FPS peut être compatible avec plusieurs rythmes physiques. Même si ses PTS sont uniformes, un fichier réencodé peut contenir des images supprimées, dupliquées ou interpolées. Le mode export uniforme dépend de la connaissance de la cadence physique et du processus d’export.
- L’incertitude indiquée sur la vitesse et l’angle couvre le bruit local du suivi et de l’ajustement. Les biais possibles de synchronisation, de profondeur, de lecture progressive du capteur ou d’échelle du damier restent à caractériser. L’indice de qualité repose sur des seuils heuristiques.
- Le suivi en pixels recherche une balle immobile au début, puis une trace cohérente au départ. Le contraste insuffisant, les petits diamètres, le mouvement de caméra et les départs très courts peuvent rendre le suivi insuffisant. Avec des PTS incomplets ou incohérents, seuls les indices d’image peuvent servir à l’association.
- La calibration par repères établit une perspective locale à partir de quatre points. L’erreur globale d’échelle et les effets optiques restent à caractériser. Le damier complet corrige la distorsion et permet un contrôle de reprojection sur plusieurs vues.

## Modèle de vol

- La simulation part de la vitesse et de l’angle estimés dans le plan, au niveau du sol par défaut ou à la hauteur du profil appliqué. Elle fixe l’azimut et l’inclinaison de l’axe à zéro. La dérive simulée sous vent de travers reste distincte d’une mesure de déviation réelle.
- La rotation issue du club est une hypothèse proportionnelle à la vitesse projetée inspirée de moyennes professionnelles. Un coup partiel, le loft réel, une mauvaise frappe et les différences de joueur ou de balle peuvent l’invalider. Les variantes de spin et les indices de fiabilité restent heuristiques. Aucune rotation automatique pour un putter ou une catégorie inconnue.
- Les alvéoles, le modèle et l’état de la balle affectent les coefficients aérodynamiques. Les lois simplifiées et leur domaine d’emploi sont décrits dans [le modèle physique](PHYSICS_MODEL.md). L’écart entre les trois hypothèses de rotation quantifie la sensibilité à leur choix. L’incertitude du carry réel devra être évaluée expérimentalement.
- Un terrain homogène permet de tester le rebond et le roulement. En jeu réel, pente, humidité et état du gazon changent la distance totale.
- Les cibles, obstacles décoratifs et reliefs du practice sont visuels. Consulter le modèle physique pour la surface qui intervient dans les calculs.

## Validation et déploiement

- Le premier terminal supervise les services locaux. Une nouvelle invocation de `start.ps1` peut retrouver une application active, mais ne reprend pas sa supervision. En cas de port occupé par un autre service ou de démarrage partiel, le script indique les ports à vérifier et laisse les processus existants en place.
- Les références synthétiques contrôlent séparément la géométrie, le temps, le flou, le bruit et des cas d’occultation. Elles laissent de côté plusieurs caractéristiques d’un capteur de téléphone et des conditions de frappe réelles.
- Les tests analytiques de la simulation vérifient le calcul des équations. Une campagne instrumentée est nécessaire pour comparer vitesse, angle et carry réels au protocole et aux objectifs du projet.
- Le Practice reconnaît le marqueur synthétique du générateur. Un fichier tiers ou privé de son marqueur est classé réel par défaut. Utilisez une séance de validation dans le mode expert pour les tests externes.
- Le stockage est local à un poste. Après une interruption, la reprise d’une analyse passe par un nouvel import. Les analyses archivées restent consultables dans l’historique, avec des vues récentes dans le tableau de bord et le practice.
- L’application native et la capture en direct sont reportées après la première validation Windows. La lecture H.265 dépend du décodeur installé.
