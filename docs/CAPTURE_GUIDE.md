# Capture latérale avec un smartphone

## Préparer l’installation

1. Installez un filet de golf et suivez les distances de recul du fabricant. Dégagez la zone de swing et les zones de rebond. Placez le téléphone et le trépied hors du swing et du couloir de la balle. Vérifiez le cadrage avant d’amener un joueur dans la zone de frappe.
2. Cadrez de profil. Commencez à environ deux à trois mètres sur le côté, objectif à hauteur de la zone de vol initiale, souvent autour de 0,7 m. Ajustez selon l’objectif et la taille de l’image de la balle. Orientez l’axe optique vers le plan vertical de la frappe, avec peu d’obliquité.
3. Cadrez la balle immobile et autant de trajectoire libre que le filet le permet. Laissez de la marge verticale. À 60 m/s, 1,5 m de vol dure 25 ms, soit six intervalles à 240 i/s. Une zone courte à cadence faible peut fournir trop peu d’images.
4. Fixez la mise au point, l’exposition, le zoom et l’orientation quand le téléphone le permet. Désactivez les modes de recadrage ou stabilisation électronique qui changent la géométrie entre images. Laissez le trépied en place après la calibration.

## Inspecter une prise d’essai

- Préférez 120 ou 240 i/s pour les balles rapides et utilisez 30 ou 60 i/s sur les mouvements lents lorsque le nombre d’images reste suffisant. Les différences de cadence ne sont pas corrigées par un changement de vitesse de lecture.
- Éclairez la balle sans contre-jour ni scintillement. À 60 m/s, une exposition de 1/3000 s produit une traînée théorique de 20 mm. Si les contours disparaissent, augmentez la lumière ou raccourcissez l’exposition si le mode le permet.
- Enregistrez plusieurs dixièmes de seconde avec la balle immobile avant le swing. Limitez le clip aux secondes qui encadrent la frappe. Gardez libre la vue du départ et utilisez un fond mat où le contraste local permet de distinguer la balle.
- Importez l’original MP4 ou MOV. H.264 est le premier choix et HEVC/H.265 dépend du décodeur installé. Les limites du prototype sont 20 s de présentation lorsqu’elle est déterminable, 5 000 images, 400 Mio et environ 8,5 mégapixels. Pour réutiliser un profil métrique, la vidéo doit conserver sa résolution affichée et sa configuration optique.

## Analyser automatiquement

Importez le fichier original dans le Practice, choisissez le club et cliquez sur **Analyser ma frappe**. Une vidéo originale du téléphone à 120 ou 240 i/s, prise de côté, offre plus de chances de conserver assez d’images nettes et des indices de capture. Un export à 30 i/s peut perdre les images de vol et la cadence d’origine. Un départ probable seul ne permet pas de calculer une distance. [Conditions de l’estimation automatique](AUTOMATIC_ANALYSIS.md)

## Préciser le temps dans le mode expert

Après le suivi en pixels, sélectionnez **Original enregistré en temps réel** si vous savez que les horodatages du fichier évoluent au rythme physique. Le moteur utilise les intervalles image par image, y compris à cadence variable. Il indique si les horodatages permettent d’établir cette chronologie. La cadence nominale et la cadence de présentation servent au diagnostic du fichier. [Documentation FFprobe](https://ffmpeg.org/ffprobe.html)

Sélectionnez **Export ralenti uniformément** seulement si la cadence d’acquisition est connue et si chaque image source existe exactement une fois dans l’export dans le même ordre. En présence de segments ralentis différemment, d’images interpolées ou de montage temporel inconnu, récupérez l’original. Apple distingue le réglage de la cadence de capture de la lecture au ralenti. [Formats de capture AVFoundation](https://developer.apple.com/documentation/avfoundation/capture-device-formats)

Au laboratoire, vérifiez l’intervalle entre les images retenues, les candidats rejetés et les résidus. Une balle hors du plan, une pose caméra modifiée ou une balle confondue avec le club peuvent biaiser le résultat même quand la vidéo est lisible.
