# Calibrer la caméra et le plan de frappe

L’import et l’analyse automatique sont accessibles sans profil. Pour affiner la projection, ouvrez **Détails en mode expert** sur le résultat puis **Compléter les mesures**. Le profil provient du montage de la caméra et du point de départ. Conservez le même objectif, le même zoom, la même position et le même départ pour le réutiliser. [Échelle automatique et hypothèses](AUTOMATIC_ANALYSIS.md)

## Repères dans la vidéo

1. Ouvrez **Calibrer avec des repères** et choisissez une image montrant un rectangle mesuré, par exemple quatre marques disposées sur un support rigide. Les marques doivent être dans le plan vertical passant par le centre initial de la balle et la ligne vers la cible. Alignez les côtés horizontaux avec cette ligne et les côtés verticaux avec la pesanteur. Le support doit rester hors de la zone de frappe au moment du swing.
2. Pointez les coins dans l’ordre indiqué et vérifiez le centre de départ. L’assistant propose le centre trouvé pendant le suivi s’il est disponible. La saisie au clavier des coordonnées reste possible.
3. Renseignez la largeur et la hauteur mesurées, la direction vers la cible et la hauteur du bas de la balle si elle repose sur un tee. Enregistrez le profil, puis appliquez-le à la vidéo.

Les quatre correspondances déterminent une homographie du plan vers l’image. Leur ajustement exact ne fournit aucun contrôle indépendant de reprojection. Le moteur vérifie l’étendue des points et la stabilité de la perspective, puis affiche une qualité limitée. L’incertitude locale de l’ajustement utilise un plancher de localisation de deux pixels. Les erreurs de dimension, de clic, de distorsion et de non-coplanarité demandent un contrôle séparé. Pour évaluer l’échelle, utilisez une seconde longueur mesurée entre des repères distincts. [Homographies planaires OpenCV](https://docs.opencv.org/4.x/d9/dab/tutorial_homography.html)

Une référence existante dans la vidéo convient si ses deux dimensions sont mesurables, si ses coins sont identifiables et si son plan coïncide avec celui de la frappe. Une balle visible seule ou une seule longueur ne suffit pas à déterminer cette homographie. Le profil enregistre l’image d’origine des repères, leurs coordonnées et leurs dimensions.

## Damier complet

1. Dans **Calibration**, renseignez le nombre de coins intérieurs du damier en colonnes et rangées. Le modèle proposé a 9 × 6 coins intérieurs. Utilisez le bouton de téléchargement si nécessaire.
2. Imprimez le damier à taille réelle, sans ajustement automatique à la page. Collez-le sur un support rigide et plat. Mesurez une case au milieu et près des bords, puis renseignez la longueur effectivement imprimée en millimètres.
3. Avec le même objectif, zoom, mise au point, orientation et cadrage que la vidéo, capturez entre 5 et 18 images fixes. Inclinez le damier, placez-le au centre et vers différents bords et conservez sa bordure visible. Plusieurs vues quasi identiques ou floues ne produisent pas une géométrie exploitable.

L’estimation utilise les coins intérieurs, le modèle de distorsion OpenCV et l’erreur RMS de reprojection par vue. Des images fixes de résolution ou de recadrage différents du flux vidéo doivent être converties au même cadrage par une méthode connue, ou remplacées par des images extraites de ce mode vidéo. [Calibration OpenCV](https://docs.opencv.org/4.x/dc/dbb/tutorial_py_calibration.html)

## Estimer la pose latérale

Placez le damier debout dans le plan vertical défini par le centre initial de la balle et la ligne vers le filet. Alignez son bord long avec cette ligne. Photographiez le damier et la balle avec le téléphone déjà immobilisé sur son trépied. Sélectionnez le centre de la balle dans la photo et indiquez si le filet se trouve à gauche ou à droite de l’image. Retirez le damier avant toute frappe.

Le diamètre par défaut est 42,67 mm, diamètre minimal réglementaire. Saisissez le diamètre réel si vous l’avez mesuré. La hauteur du bas de la balle sert à établir sa position initiale au-dessus du sol dans la simulation. À ras du sol cette hauteur vaut zéro. [Règles d’équipement de l’USGA](https://www.usga.org/content/dam/usga/pdf/Equipment/Equipment%20Rules%20Final.pdf#page=70)

## Vérifier et réutiliser

- Vérifiez que le nombre de vues acceptées et les erreurs RMS sont plausibles, puis contrôlez la photo de pose et les notes de configuration. Le moteur limite chacune des erreurs globales à 1,5 px et vérifie l’étendue des vues et l’orientation de la pose.
- Filmez un repère de longueur connue dans le plan pour contrôler l’échelle indépendamment des points utilisés par le damier. Un résidu bas caractérise l’ajustement des points de calibration. Ce contrôle indépendant aide à détecter une erreur de taille imprimée ou un déplacement du trépied.
- Dans le laboratoire, inspectez la superposition sur une première capture. Une trajectoire hors du plan produit une erreur géométrique que la calibration monoculaire ne peut pas quantifier à partir des seuls centres observés.
- Recalibrez après déplacement du téléphone, changement du mode, de l’objectif, du zoom ou du recadrage. Chaque frappe conserve l’identifiant et la version de sa calibration.

## Variante ChArUco étudiée

ChArUco associe des coins de damier et des marqueurs identifiables. Les identifiants facilitent la calibration avec des vues partielles. Cette méthode nécessite quand même plusieurs positions et inclinaisons, des dimensions mesurées et une pose dans le plan du vol. Les incertitudes du montage et des mesures de dimensions persistent. Le parcours de calibration complète utilise actuellement le damier standard. [Calibration ChArUco OpenCV](https://docs.opencv.org/4.x/da/d13/tutorial_aruco_calibration.html)
