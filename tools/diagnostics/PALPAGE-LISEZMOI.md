# Retrouver la gravure adaptative sur le HP

Ouvrir le dossier UndA-diagnostic de la clé PINOS dans le gestionnaire de fichiers, puis ouvrir un terminal dans ce dossier. Exécuter une seule commande.

```sh
sh ./diagnostic-palpage-complet.sh
```

Le rapport diagnostic-palpage-*.txt apparaît à côté du script. Si le workflow est dans un autre dossier du HP, ajouter son chemin entre guillemets après la commande. Renvoyer le rapport. Il contient des chemins locaux et des extraits ciblés du suivi.

Pour le Bus Reader V3 face A, chercher dans 02_FACE_A_FCU/GRAVURE_ADAPTATIVE, et dans 02_FACE_A_FCU/archives/GRAVURE_ADAPTATIVE si la correction a été archivée. Si UndA a travaillé uniquement dans sa session, les résultats restent dans ~/.local/share/unda/sessions et les ZIP dans ~/.local/share/unda/retours. Le suffixe -autoleveled.gcode correspond à l’export AutoLevel d’UGS.

Le script lit les fichiers disponibles et écrit le rapport et une archive de traces sur la clé. Il indique la version et l’empreinte du moteur UndA, les réglages UGS (dont Apply to G-code et l’épaisseur de sonde), l’état du verrou et des processus Java/UGS, l’espace disque, le RAW reconnu, le profil du workflow (nominal, ajout maximal, plafond), le chemin de publication et son archivage, les relevés XYZ avec leur SHA-256, le dernier contrôle qualité, la correction prudente, les audits de profondeur, les premières coupes du G-code et la profondeur calculée sous la carte mesurée. Aucune commande machine n’est lancée. L’ancien unda-diagnostic.sh garde son rôle séparé sur l’épaisseur de sonde.

## Récupérer le ZIP de retour et les traces CNC

La commande à utiliser est `sh ./diagnostic-palpage-complet.sh`. Exécuter d’abord la collecte sur le HP avec les données existantes. Elle produit le rapport texte et `traces-cnc-*.zip` dans `UndA-diagnostic`. L’archive contient les ZIP de retour récents (vérifiés par CRC, contrôle d’intégrité interne), le suivi UndA, les instantanés disponibles et les journaux Universal Gcode Sender (UGS). Les extraits sont bornés et les omissions figurent dans le rapport. Rapporter les deux nouveaux fichiers ensemble. Ils peuvent contenir des chemins locaux et des parcours propres au projet.

### Si les commandes envoyées manquent

1. Dans UGS, cliquer droit sur **Console** et activer **Verbose logging** (journal détaillé), avant de produire une nouvelle trace. Copier le texte de la console pendant qu’il est encore disponible, avant de fermer UGS, dans un fichier texte `console-ugs.txt` dans `UndA-diagnostic`. Un fichier enregistré ailleurs peut être transmis avec `sh ./diagnostic-palpage-complet.sh --console "/chemin/console-ugs.txt"`.
2. Pour un nouvel essai, utiliser un montage de contrôle hors matière, broche arrêtée et dégagement validé, avec l’opérateur présent. Ne pas lancer le parcours de gravure sur le circuit juste pour produire le journal. Vérifier la carte UGS effacée et **Apply to G-code** décoché avant de charger un fichier déjà compensé. Tout décalage appliqué à un montage de test doit être noté dans la console ou dans le retour.
3. Relancer la collection depuis la clé avec `sh ./diagnostic-palpage-complet.sh`. Le rapport cherche les blocs sortants explicites aux coordonnées du premier point connu, X32,5752 Y−13,1624. Une ligne peut hériter de coordonnées ou d’un mode défini sur une ligne précédente. Dans ce cas, lire la séquence dans le journal complet. Les positions annoncées par le contrôleur et la position physique mesurée sont deux vérifications distinctes.

Le diagnostic existant et une vérification hors matière peuvent se faire avec le relevé déjà sauvegardé. Pour une nouvelle correction utilisable sur le circuit, refaire le palpage de la face si le repère, le serrage, la plaque ou la référence de fraise ont changé, ou si leur continuité ne peut pas être confirmée. Aucune mise à jour d’UndA n’est nécessaire pour cette collecte.

### Retrouver la première plongée préparée par UGS

Relancer la même commande `sh ./diagnostic-palpage-complet.sh` sur le HP, sous le compte utilisé avec UGS et, si la fenêtre est encore ouverte, avant de la fermer. Le script relève les chemins temporaires des envois dans les journaux actuels et dans le dernier ZIP de traces sur la clé. Les fichiers encore présents sont copiés dans `ugs/pretraites/` du nouveau ZIP. Le rapport indique, lorsqu’elle est identifiable, la première plongée absolue en millimètres et son écart à Z−0,27640 mm au point de départ du Bus Reader V3 face A. Les fichiers disparus sont nommés dans le rapport.

La collecte se fait avec les fichiers existants, sans refaire le palpage ni relancer la gravure. Le fichier temporaire renseigne la consigne préparée par UGS. La console détaillée reste la source à récupérer pour vérifier la transmission.


## Collecteur complet (23 décembre 2026)

Utiliser `sh ./diagnostic-palpage-complet.sh` (ou copier une commande courte équivalente). Il corrige la collecte qui ne retrouvait plus les données récentes :

- sélection des sessions UndA par dernière activité (date de modification) et non plus par le nom, car l'horloge du HP peut retarder le nom (`20261002-...` alors que la session est du 3) ; jusqu'à 50 sessions ;
- collecte davantage de retours ZIP (30 au lieu de 6) et 20 sessions au lieu de 3 ;
- ajoute au ZIP les mesures (`mesures/`), `palpage-controle-*.json`, `palpage-incomplet-*.json`, et les dossiers `GRAVURE_ADAPTATIVE` et `PALPAGES` présents dans les kits extraits de `~/Documents` (Bureau, Desktop, Téléchargements) avec les profils et `WORKFLOW_CONTEXT.json` ;
- ajoute ces kits/résultats dans le rapport texte et le ZIP ;
- budget ZIP total 160 Mio ;
- si la clé est en lecture seule, le rapport et le ZIP sont écrits dans `~/unda-diagnostic/` au lieu d'échouer silencieusement.

Le rapport indique `Sessions retenues` et `Dossiers GRAVURE_ADAPTATIVE` pour vérifier. L'ancien `diagnostic-palpage.sh` reste conservé intact.

Le test isolé du collecteur est `tests_diagnostic_palpage.py` (HOME temporaire, aucun matériel).
