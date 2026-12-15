# Contrat de capture unda.v1

Le poste de préparation produit un ZIP sans dossier parent, avec unda.json à
la racine et les fichiers bruts déclarés. Ne pas renommer un kit FIKA, un Gerber
ou un fichier déjà compensé. Exemple de structure illustrative, empreinte fictive,
aucune autorisation matérielle :

```json
{
  "schema": "unda.v1",
  "revision": "Exemple-01",
  "units": "mm",
  "mode": "capture",
  "boards": {"Exemple": {"a": {
    "orientation": "dessus",
    "steps": ["00 Préparation", "01 Inspection"],
    "origin": "repère décrit dans le dossier de fabrication",
    "raw": "A_RAW.ngc",
    "sha256": "empreinte réelle à fournir par le producteur",
    "points": 4,
    "settings": {
      "autoLevelProbeOffset": {"units":"MM","x":0,"y":0,"z":0,"a":null,"b":null,"c":null},
      "autoLevelProbeZeroHeight":0, "autoLevelArcSliceLength":0.01,
      "probeScanFeedRate":600, "probeSpeed":10, "stepResolution":10,
      "minX":0,"maxX":9,"minY":0,"maxY":8,"minZ":-1,"maxZ":1,
      "zRetract":1,"zSurface":0,"applyToGcode":true
    }
  }}}
}
```

Une ou plusieurs cartes nommées avec lettres latines simples, chiffres, espaces,
tirets ou traits de soulignement. Chaque carte a une face a et éventuellement b.
Chaque face possède son propre repère, sa propre fenêtre et son fichier RAW.
Nœuds par axe = plafond de (maximum − minimum) / pas, plus un. Dernier nœud
ramené au maximum. La limite est de 10 000 points. Le dessin à l’écran simplifie
les grandes grilles. Les valeurs d’exemple ne qualifient ni vitesses ni matériel.

## Origine et signature

L’aperçu est possible sans signature. L’activation exige une clé publique RSA de
confiance placée séparément dans ~/.local/share/unda/exporteur.pem. La clé privée
reste exclusivement sur le poste de préparation. Contrôler la provenance de la
clé publique par un canal indépendant. Signer uniquement des exports vérifiés.
Avec OpenSSL, la signature porte sur la ligne ASCII des 64 caractères hexadécimaux
minuscules du SHA-256 du ZIP suivie d’un saut de ligne. Exemple sur le poste de
préparation avec une clé existante et un nouveau nom de signature :

    sha256sum lot.zip | cut -d ' ' -f1 | openssl dgst -sha256 -sign cle-privee.pem -out lot.zip.sig

Transférer lot.zip.sig à côté de lot.zip. L’application mémorise localement
l’empreinte approuvée. Une rotation de clé n’invalide pas automatiquement les
approbations antérieures. Après compromission, suspendre les imports et examiner
les approbations dans ~/.local/share/unda/trust avant réutilisation.
Les deux kits historiques FIKA R4 ont des empreintes préenregistrées.
Le champ steps est facultatif par face. Il accepte jusqu’à 32 libellés distincts de 96 caractères maximum. Leur ordre détermine la liste des repères manuels. Aucun libellé ne déclenche une commande.
