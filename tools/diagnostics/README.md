# Scripts historiques de diagnostic UndA

Sources récupérées sur la clé USB PINOS, dossier `UndA-diagnostic`, le 18 décembre 2026. Les quatre scripts et les deux notices d'origine sont conservés octet pour octet, comme référence de développement. Les instructions des anciennes notices correspondent à leur contexte historique. La compatibilité avec UndA 1.5.1 n'a pas été testée en exécution.

## Inventaire et effets

| Script | Fonction et sorties | Effets sur le profil UGS |
| --- | --- | --- |
| `diagnostic-palpage.sh` | Collecte détaillée des sessions, mesures XYZ (coordonnées des points), rapports, journaux, fichiers G-code et ZIP de retour. Produit un rapport texte et un ZIP de traces CNC (commande numérique). | Lecture du profil. |
| `diagnostic-palpage-complet.sh` | Version améliorée (23 décembre 2026) : sélection des sessions par dernière activité (mtime) et non par nom — l'horloge du HP peut retarder le nom ; jusqu'à 50 sessions et 30 retours ; 20 sessions dans le ZIP avec mesures, `GRAVURE_ADAPTATIVE`, `PALPAGES`, contrôles qualité ; collecte des kits extraits dans `~/Documents` (Bureau, Desktop, Téléchargements), contexte, profils et résultats ; budget ZIP 160 Mio ; repli d'écriture dans `~/unda-diagnostic` si la clé est en lecture seule. | Lecture du profil, aucun accès machine. |
| `diagnostic-gravure.sh` | 25 décembre 2026 : lance `diagnostic-palpage-complet.sh` inchangé, puis compare le fichier réellement préparé par UGS (`/tmp`, perdu au redémarrage) au fichier corrigé ; relevés, journaux et réglage Apply. `--seul` saute l'ancien. | Lecture du profil, aucun accès machine. |
| `diagnostic-palpage-avant-recuperation.sh` | Version antérieure de la collecte. Inventaire des relevés, sessions, résultats et journaux. Produit un rapport texte. | Lecture du profil. |
| `unda-diagnostic.sh` | Diagnostic d'installation, versions, empreintes, lanceurs, verrou et préparation. Produit `unda-diagnostic.txt`. | **Appelle automatiquement le script de correction de sonde ci-dessous.** |
| `corriger-epaisseur-sonde.sh` | Sauvegarde le profil Universal Gcode Sender (UGS), impose `touchPlateThickness = 0.0`, retire le champ hérité `autoLevelProbeZeroHeight` si sa valeur est zéro, puis relit le résultat. | **Modification du profil réel** avec remplacement du fichier JSON. |

Les deux collecteurs Python lisent des fichiers existants et produisent leurs rapports dans le dossier des scripts. Le diagnostic général exécute aussi le `--doctor` du lanceur installé et importe les modules de la version active. Les scripts d'origine ne contiennent aucune commande directe de palpage ni d'usinage.

Le commentaire initial de `unda-diagnostic.sh` présente la collecte comme sans modification. En réalité, l'appel à `corriger-epaisseur-sonde.sh` peut modifier le profil UGS. Cette incohérence historique est importante à prendre en compte avant toute réutilisation. Le réglage à zéro correspond au montage historique de la sonde sur outil. Toute modification du réglage exige une validation du montage, l'accord explicite de l'opérateur et l'exclusion des accès concurrents au profil.

## Pour une future intégration graphique

- Réutiliser les lecteurs de configuration, états de sessions et journaux d'UndA, en isolant les collectes des fonctions de modification.
- Présenter les résultats en lecture seule dans l'interface et laisser l'utilisateur choisir les fichiers à exporter. Les rapports peuvent contenir des chemins locaux, des mesures, des parcours et des états machine.
- Rendre les contrôles spécifiques à un point de départ paramétrables. Le collecteur historique contient des coordonnées et une profondeur attendue propres à un essai FIKA.
- Valider les grilles incomplètes, modes G-code et unités, valeurs numériques, limites de taille et erreurs de fichiers. L'interpolation actuelle suppose une grille rectangulaire complète. Les extraits de G-code et les journaux ne suffisent pas à établir la position physique de la machine.
- Tester les fonctions sur des profils et des journaux synthétiques isolés, puis faire une validation indépendante avant tout usage matériel.

## Provenance et contrôle

Les notices d'origine sont [LISEZMOI.md](LISEZMOI.md) et [PALPAGE-LISEZMOI.md](PALPAGE-LISEZMOI.md). Elles contiennent les procédures historiques de dépannage. Les empreintes SHA-256 (identifiants d'intégrité du contenu) des scripts historiques sont listées dans `SHA256SUMS`. Le collecteur `diagnostic-palpage-complet.sh` et son test `tests_diagnostic_palpage.py` (HOME temporaire, aucun matériel) sont ajoutés en décembre 2026 ; test : `/usr/bin/python3 -B tests_diagnostic_palpage.py`.

Les rapports, journaux, archives de traces, kits et mesures récupérés lors des anciens essais restent sur leur support local. Aucun script de ce répertoire n'est lancé automatiquement par UndA. Les collecteurs ne sont pas inclus dans le paquet applicatif courant.
