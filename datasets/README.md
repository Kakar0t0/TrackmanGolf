# Jeux de données

Les scripts produisent les séquences et leurs vérités de référence dans `synthetic/generated/`. Chaque génération conserve la graine, les paramètres physiques et les fichiers utilisés. Le benchmark garde les rejets et les contrôles sans frappe.

Pour une campagne réelle, utiliser un dossier `experimental/private/<campagne>/<identifiant-tentative>/` par tentative. Y conserver l’original, sa somme SHA‑256, les photos et paramètres de calibration, les paramètres de capture, les annotations et la sortie brute versionnée. Conserver les exports d’appareils de référence dans `reference/private/<campagne>/` et les appairer par identifiant de tentative. Les sous-dossiers `private` sont ignorés par le contrôle de version.

```text
experimental/private/<campagne>/<tentative>/
  manifest.json
  original.mov
  calibration/
  timing.csv
  annotations.json
  result.json
reference/private/<campagne>/
  export-original.csv
  paired-reference.csv
```

Le manifeste contient l’identifiant de tentative, le type de club, le résultat de référence de présence de frappe, la configuration, les empreintes des fichiers, le modèle de balle, les conditions d’acquisition, la référence d’appairage et les versions des algorithmes. Représenter les valeurs indisponibles par `null` avec leur motif. Les résultats d’un launch monitor qui simule le carry portent ce statut dans la référence.

Les fichiers du simulateur de validation restent dans `synthetic`. Pour les importer, créez une session de validation synthétique et une calibration d’origine synthétique. Le parcours **Essai synthétique** crée ces deux enregistrements automatiquement, puis génère et analyse la séquence. Pour isoler une campagne du stockage de travail, définissez `GOLF_DATA_DIR` sur un dossier local dédié.
