# bios-settings

*[English version](README.md)*

Lire, sauvegarder et changer les réglages d'un BIOS UEFI **depuis Linux**, sans entrer
dans l'écran du BIOS. Écrit pour un mini-PC Dinson DS2501 (Ryzen 7 5825U, BIOS AMI)
dont l'écran de réglage reste noir ; utilisable sur toute machine UEFI dont les réglages
sont des variables accessibles au système.

Python 3.7 ou plus, bibliothèque standard seulement ; pour écrire, la commande `chattr`.
Rien n'est installé : on lance le script du dépôt, en root.

```
./bios-settings               # l'interface au clavier, en lecture seule
./bios-settings --write       # la même, où F10 peut écrire après confirmation
./bios-settings --help        # les commandes
./bios-settings --version
```

Sans commande, l'outil ouvre son **accueil** : il propose de **lire le BIOS de la carte
mère** (la puce, par la mémoire, puis le décodage de ses menus : une dizaine de secondes,
rien n'est écrit) ou d'**ouvrir un fichier**, image du BIOS (`.bin`, `.rom`) ou catalogue
(`.json`). On parcourt ensuite les menus comme dans l'écran du BIOS (voir « Naviguer au
clavier »). Sans terminal, l'outil affiche l'aide et sort en erreur.

Les messages sont en anglais, ou en français quand la langue du système l'est
(`LANG=fr_FR.UTF-8`), quand `BIOS_SETTINGS_LANG=fr`, ou avec `--lang fr`. Les commandes et
leurs options, elles, restent en anglais.

## Principe

Un réglage du BIOS est un octet (ou quelques octets) dans une **variable UEFI**, que
Linux expose sous `/sys/firmware/efi/efivars`. Encore faut-il savoir **quelle variable,
quel décalage, quelle largeur, quelles valeurs** : c'est la description des menus du
BIOS (l'IFR, *Internal Forms Representation*) qui le dit. Elle est dans l'image du BIOS,
compressée.

D'où ces étapes :

1. **Lire l'image du BIOS** (`read-chip`). Le processeur recopie les 16 derniers Mio de
   la puce sous 4 Gio, aux adresses `ff000000` à `ffffffff`. On les lit par `/dev/mem`,
   deux fois, et on refuse si les deux lectures diffèrent.
2. **Décoder les menus** (`catalog`) : décompression des volumes LZMA, puis lecture des
   paquets HII de chaînes et de formulaires. Le résultat est un catalogue JSON de toutes
   les questions : intitulé, aide, menu, variable, GUID, décalage, largeur, options,
   valeur par défaut et drapeaux.
3. **Lire et sauvegarder** (`search`, `get`, `backup`, `export`).
4. **Écrire** (`set`, `restore`, `import`), en simulation tant qu'on n'ajoute pas
   `--apply`.
5. **Ou tout faire au clavier** (l'interface), dans les menus du BIOS, comme dans son
   écran de réglage.

Pourquoi pas `flashrom` ? Sur la DS2501, le BIOS ferme au système l'accès direct à la
puce (`SpiAccessMacRomEn=0, SpiHostAccessRomEn=0`). La fenêtre mémoire, elle, reste
lisible. Pourquoi pas UEFIExtract et IFRExtractor ? Ce sont des binaires téléchargés,
et le décodage nécessaire tient en quelques centaines de lignes qu'on peut relire.

## Utilisation

```
D=/var/lib/bios-settings

# 1. Image du BIOS et catalogue des menus (une fois par version du BIOS, sur la machine)
./bios-settings read-chip $D/bios.bin                       # --reads N : N lectures (2 par défaut)
./bios-settings catalog $D/bios.bin $D/catalog.json

# 2. Chercher et lire
./bios-settings search $D/catalog.json uma -d               # -d : options, aide, menu, drapeaux
./bios-settings get $D/catalog.json "UMA Frame buffer Size"
./bios-settings get $D/catalog.json AmdSetup:0xc4

# 3. Sauvegarder (toutes les variables, sauf les rapports de plantage dump-type*)
./bios-settings backup
./bios-settings backup --catalog $D/catalog.json            # seulement celles des menus

# 4. Écrire : d'abord en simulation, puis pour de bon
./bios-settings set $D/catalog.json "UMA Frame buffer Size" 4G
./bios-settings set $D/catalog.json "UMA Frame buffer Size" 4G --apply

# Revenir en arrière
./bios-settings restore $D/backups/<date> AmdSetup --apply

# 5. Exporter les réglages par leur nom, et les réappliquer (voir plus bas)
./bios-settings export $D/catalog.json $D/settings.json
./bios-settings export $D/catalog.json --non-default      # à l'écran, ceux qui diffèrent du défaut
./bios-settings import $D/catalog.json $D/settings.json             # simulation
./bios-settings import $D/catalog.json $D/settings.json --apply

# DS2501 seulement : faire recopier AmdSetup dans l'APCB (voir plus bas)
./bios-settings apcb-checksum --catalog $D/catalog.json
./bios-settings apcb-checksum --update                     # simulation
./bios-settings apcb-checksum --update --apply
```

`read-chip` et `catalog` refusent d'écraser un fichier existant ; `catalog` refuse aussi
une entrée où il ne trouve aucun volume UEFI, qui n'est donc pas une image de BIOS.

L'option `--efivars DOSSIER`, placée avant la commande, fait travailler sur une copie du
dossier efivarfs, pour les essais. Sur une copie, l'outil ne compare pas l'identité de la
machine (voir les garde-fous).

Une question se désigne par son intitulé exact, ou par son identifiant
`Variable:0xdécalage` quand plusieurs questions portent le même nom. Une valeur se donne
par le libellé de l'option (`4G`) ou par un nombre (`0x1000`).

**Les sauvegardes** vont dans `/var/lib/bios-settings/backups`, ou dans le dossier donné
par `--backups` ou par la variable d'environnement `BIOS_SETTINGS_BACKUPS`. Chacune est un
dossier daté : les fichiers bruts de efivarfs (attributs et données) et un
`manifest.json` avec l'empreinte de chaque variable et l'identité de la machine. Sur un
système dont la racine vit en mémoire (unRAID, systèmes live), `/var/lib` ne survit pas à
un redémarrage : l'outil le dit après chaque sauvegarde, et dans le récapitulatif de F10.
Fais pointer `BIOS_SETTINGS_BACKUPS` vers un disque.

## Naviguer au clavier

```
./bios-settings                                         # accueil : puce ou fichier
./bios-settings browse $D/catalog.json                  # directement un catalogue, lecture seule
./bios-settings browse $D/bios.bin --write              # ou une image ; F10 peut écrire
```

L'accueil montre la machine (carte, version du BIOS) et le mode, lecture seule ou
écriture. « Ouvrir un fichier » parcourt les dossiers, en partant de celui qui contient
les sauvegardes, et ne montre que les images et les catalogues (`.` montre tout, `/` fait
taper un chemin). Quitter les menus par `q` ramène à l'accueil.

Les menus à gauche, la fiche du réglage sélectionné à droite, en cinq parties :

- **l'aide du BIOS**, avec ses retours à la ligne ;
- **Valeur** : actuelle, en attente, par défaut, bornes d'un nombre, et si le réglage est
  modifiable — sinon pourquoi (lecture seule, grisé, caché, variable invisible) ;
- **À savoir**, en mots simples : réglage à rappel, redémarrage demandé, recopie dans
  l'APCB, liste rouge et son retour possible, condition non évaluable ;
- **Choix possibles**, en colonnes quand ils sont nombreux : le choisi plein, l'actuel et le
  défaut nommés, les valeurs de la liste rouge marquées `!` ;
- **Détails techniques** : identifiant, variable et décalage, type, drapeaux, menu.

Une fiche trop longue pour le panneau se lit en entier avec `i`. Les couleurs s'adaptent au
terminal : 256 couleurs, 8, ou aucune (gras et inverse).

Les lignes de texte que le BIOS ne remplit qu'au démarrage (version et date du BIOS,
mémoire installée, TPM…) valent `N/A` ou sont vides dans l'image de la puce. Sur la
machine, l'interface les reprend dans la base des menus que le BIOS laisse en mémoire :
la variable `HiiDB` des BIOS AMI en donne l'adresse et la taille, et l'outil ne la lit,
en lecture seule, que si `/proc/iomem` la place dans une zone réservée au firmware. Le
message du bas dit combien de lignes sont reprises, ou pourquoi aucune. Le catalogue sur
le disque ne change pas. Restent telles quelles, affichées « (au démarrage) », les lignes
que le BIOS ne remplit qu'à l'ouverture de leur écran, et les menus absents de cette base
ou présents plusieurs fois (une carte réseau par port).

| Touche | Effet |
| --- | --- |
| ↑ ↓ (ou j k), Page ↑ ↓, Début, Fin | se déplacer |
| Entrée, → | ouvrir un menu, ou choisir la valeur d'un réglage |
| Échap, ←, Retour arrière | revenir au menu précédent |
| / | chercher un réglage par son intitulé, son aide ou son identifiant |
| i | lire en entier la fiche du réglage sélectionné |
| ?, F1 | toutes les touches |
| c | afficher aussi les réglages que le BIOS cache (marqués `c`) |
| u | annuler le changement en attente du réglage sélectionné |
| F10 ou s | récapituler les changements, et les écrire avec `--write` |
| q | revenir à l'accueil, ou quitter (confirmation si des changements sont en attente) |

**Rien n'est écrit pendant la navigation.** Un réglage changé est marqué `●` et reste en
attente. F10 en affiche le récapitulatif, avant et après ; en écriture, il demande
confirmation (`o` en français, `y` en anglais, ou le mot `risque` pour la liste rouge),
sauvegarde toutes les variables lisibles du catalogue, puis vérifie chaque variable à
écrire : contenu inchangé depuis l'ouverture, attributs NV et RT. Une seule en défaut, et
rien n'est écrit. Il écrit ensuite chaque variable une seule fois et la relit. Si une
écriture échoue malgré tout en cours de route, il dit quelles variables sont écrites,
retire leurs changements de l'attente, relit tout et rappelle où est la sauvegarde.

**Comme dans le BIOS, un réglage grisé ne se modifie pas**, ni un réglage en lecture
seule, ni un réglage caché, sauf quand la touche `c` affiche les réglages cachés. Un
élément que le BIOS désactive (`DISABLE_IF`) est caché et jamais modifiable. Un réglage
dont la variable n'est pas modifiable depuis le système (sans NV ou sans RT) est refusé
de même, avant toute mise en attente. Une condition que l'outil ne peut pas évaluer
(marquée `?`) ne bloque rien. Seules comptent les conditions du réglage lui-même, pas
celles du lien qui mène à son menu : par la recherche (`/`), un réglage d'un menu caché
reste modifiable sans la touche `c`.

**Les conditions d'affichage sont évaluées avec les valeurs en attente** : choisir
`UMA_AUTO` dans « iGPU Configuration » fait disparaître « UMA Frame buffer Size »,
comme dans le BIOS. Quand une condition dépend d'une variable que le système ne voit
pas (sur la DS2501, `Setup`), l'outil ne peut pas trancher : le réglage reste affiché,
marqué `?`.

## Exporter et importer

`backup` garde des octets bruts : de quoi revenir en arrière, mais rien de lisible.
`export` écrit les réglages **par leur nom**, dans un JSON d'un réglage par ligne, pour
qu'un `diff` entre deux exports se lise d'un coup d'œil :

```
{"id": "AmdSetup:0xc1", "prompt": "iGPU Configuration", "value": "UMA_GAME_OPTIMIZED", "default": "UMA_SPECIFIED", "menu": "AMD CBS > GFX Configuration", ...}
```

L'en-tête porte l'identité de la machine (carte, produit, version du BIOS). Une valeur
s'écrit par le libellé de son option, ou par un nombre quand le libellé manque ou est
ambigu. Pour changer un réglage à la main, on change sa `value`. `-` à la place du
fichier : la sortie standard pour `export`, l'entrée standard pour `import`. Les
variables invisibles du système ne sont pas exportées ; l'outil dit combien, et nomme
celles qu'il ne lit pas pour une autre raison.

`import` ne change que les réglages qui diffèrent de l'état actuel, en simulation tant
qu'on n'ajoute pas `--apply`, avec les garde-fous de `set` (liste rouge et
`--accept-risk`, rappels, recopie dans l'APCB) et une seule sauvegarde avant d'écrire.
C'est **tout ou rien** : un réglage absent du catalogue, d'intitulé différent, de valeur
non permise, en lecture seule ou grisé, et rien n'est écrit. **La version du BIOS est
imposée** : l'export doit venir de la machine et du BIOS du catalogue (carte, produit,
version), sinon il est refusé ; ses décalages ne vaudraient plus. Les conditions
d'affichage sont évaluées avec les valeurs en attente, quel que soit l'ordre du fichier ;
un réglage caché est accepté, comme par `set`.

Usages : garder l'état du BIOS dans un dépôt et le comparer d'une fois sur l'autre ; le
réappliquer après un *clear CMOS* ou une remise aux valeurs par défaut. Après une mise à
jour du BIOS, l'export de l'ancienne version est refusé : il sert alors de liste à
reprendre à la main.

## L'empreinte AMD CBS (DS2501)

Sur les cartes AMD, certains réglages — dont la mémoire réservée à la carte graphique —
ne sont pas lus dans la variable `AmdSetup` mais dans l'**APCB**, un bloc rangé sur la
puce que lit le processeur de sécurité AMD. Le BIOS de la DS2501 le recopie depuis la
variable à l'enregistrement dans son écran, ou au démarrage quand l'empreinte rangée au
décalage 8 de la variable diffère de celle de l'APCB. Écrire un réglage sans changer
l'empreinte ne recopie rien : le réglage reste sans effet.

`apcb-checksum` recalcule cette empreinte (`bios_settings/cbs.py`) et liste les réglages
recopiés qui diffèrent du défaut. Avec `--update --apply`, elle range l'empreinte
calculée : au démarrage suivant, **le BIOS réécrit l'APCB sur la puce**, et le processeur
de sécurité le lit au démarrage d'après. Ce qu'il en applique reste à vérifier réglage par
réglage : sur la DS2501, il applique le mode de la mémoire vidéo mais écarte la taille
imposée. UMA_GAME_OPTIMIZED y donne 4 Gio ; UMA_SPECIFIED est resté à 2 Gio avec 16G comme
avec 4G, les deux tailles essayées. La commande refuse tout autre BIOS que
`DS2501.A..002` et toute variable dont la structure n'est pas celle attendue. Le
mécanisme, ce qui en est vérifié et ce qui ne l'est pas : `doc/ds2501.md` (en anglais).

Avec `--apply`, la commande refuse d'écrire l'empreinte si des champs autres que ceux
déjà essayés sur la machine, le mode et la taille de la mémoire vidéo (`0xc1`, `0xc4`),
diffèrent du défaut, sauf s'ils sont acceptés un par un (`--accept 0x4b,0x52`, en
hexadécimal avec `0x`) : le BIOS les recopierait dans l'APCB, que le processeur de
sécurité lit avant lui, et un mauvais réglage peut empêcher le démarrage. Elle liste les
champs qui diffèrent du défaut, marque ceux qui n'ont jamais été essayés, et les nomme si
on lui donne `--catalog` ; sans lui, elle dit qu'elle ne les désigne que par leur
décalage.

« À jour » dit seulement que la variable est cohérente avec son empreinte : l'outil ne lit
pas l'APCB, et ne sait donc pas s'il contient ces réglages. La sauvegarde que prend
`apcb-checksum --update --apply` contient déjà les nouveaux réglages : la restaurer ne
défait que l'empreinte, et seulement avant le redémarrage. Pour revenir sur les réglages
eux-mêmes, restaure la sauvegarde que `set` ou F10 a prise avant de les changer.

Pour un réglage recopié dans l'APCB, `set`, `import` et l'interface le disent : il reste
sans effet jusqu'à `apcb-checksum --update --apply`.

## Garde-fous de l'écriture

- **Simulation par défaut** : sans `--apply`, rien n'est écrit ; l'outil montre
  l'ancienne et la nouvelle valeur, octets compris.
- **Seules les valeurs que le BIOS propose** sont acceptées : une option de la liste,
  ou un nombre dans les bornes d'un champ numérique. Champ par champ : ce que les rappels
  du BIOS changeraient avec lui n'est pas reproduit (voir les risques).
- **Un réglage en lecture seule n'est pas écrit** : `set`, `import` et l'interface
  refusent une question que le BIOS déclare en lecture seule (drapeau `READ_ONLY`).
- **Une liste rouge pour la DS2501** (`bios_settings/ds2501.py`) : les réglages dont
  l'écriture peut empêcher le démarrage ou couper l'accès à la machine. Contrôleur SATA
  désactivé ; contrôleurs USB (XHCI0, XHCI1) et ports USB désactivés, et « USB Port0
  Disable » ; dans `AMD_PBS_SETUP`, mode RAID des NVMe, alimentation des emplacements SSD,
  DT, LAN et EVAL, horloges des ports PCIe (« Unused GPP Clocks Off », `CLK_REQ0` à
  `CLK_REQ6`) et tension VDDIO ; « Custom Pstate0 » sur Custom ; `Timeout` à 65535,
  l'attente sans fin. Chaque entrée donne la raison et le retour qui reste possible.
  `set` et `import` les affichent, en simulation comme à l'écriture, et n'écrivent pas
  sans `--accept-risk`. F10, dans l'interface, marque ces changements d'un `!`, en donne
  raison et retour, et demande de taper `risque` au lieu de `o`. Après l'écriture, `set`
  et F10 préviennent que restaurer la sauvegarde suppose que la machine démarre et reste
  joignable, et donnent l'autre retour. La liste ne vaut que pour un catalogue construit
  sous `DS2501.A..002`, et pour la variable de même nom et de même GUID. Sous un autre
  BIOS, `set` et F10 préviennent qu'elle ne signale plus rien.
- **Les pannes sont dites, pas en trace Python** : un `chattr` qui échoue, une écriture
  que le système refuse, une sauvegarde tronquée ou un manifeste illisible donnent une
  ligne `Erreur :` et un code de sortie non nul. Si `chattr +i` échoue après l'écriture,
  le message dit que la variable est écrite et relue. Les sauvegardes sont forcées sur le
  disque (`fsync`) avant toute écriture dans le BIOS.
- **Un avertissement pour les réglages à rappel** (drapeau `CALLBACK`) : la simulation et
  le message de réussite de `set`, et le récapitulatif de F10, rappellent que l'écran du
  BIOS exécuterait du code du pilote, qui peut changer d'autres réglages, et que l'outil
  n'écrit que celui-ci. Ce n'est pas un refus.
- **`apcb-checksum --update --apply` refuse si des champs jamais essayés diffèrent du
  défaut** (essayés : `0xc1`, `0xc4`), sauf ceux acceptés un par un par `--accept`
  (voir plus haut).
- **Le catalogue doit venir de cette machine** : sur les vraies variables, `set`,
  `import`, `export` et `browse --write` comparent la carte, le produit et la version du
  BIOS relevés à la construction du catalogue (`built_on`) à ceux de la machine en marche,
  et refusent au moindre écart, ou si le catalogue ne les porte pas ; la navigation en
  lecture seule avertit seulement. Un catalogue construit sous une autre version du BIOS
  est donc refusé. Le contrôle porte sur la machine où le catalogue a été construit ; pour
  l'image décodée, l'outil n'a qu'un indice : une image venue d'un fichier doit contenir,
  en clair, la version du BIOS en marche (sur la DS2501, `DS2501.A..002` y figure une
  fois). Sinon `catalog` prévient, et le catalogue, comme l'image ouverte depuis l'accueil,
  ne sert qu'à lire. L'indice ne prouve rien pour une version courte ou commune : le plus
  sûr reste de lire la puce de la machine, depuis l'accueil ou par `read-chip`.
- **La variable doit avoir la taille que le catalogue attend.**
- **Elle doit être modifiable depuis le système** (attributs NV et RT).
- **`restore` refuse une sauvegarde d'une autre machine** : sur les vraies variables,
  l'identité enregistrée dans son manifeste (carte, produit, version du BIOS) doit être
  celle de la machine en marche. Les sauvegardes prises par l'ancienne version française
  de l'outil (`reglages-bios`, manifeste `manifeste.json`) se restaurent toujours.
- **Sauvegarde automatique** avant d'écrire : toutes les variables lisibles du catalogue
  pour `set`, `import` et l'interface, la variable visée pour `restore` et
  `apcb-checksum` ; pas de sauvegarde, pas d'écriture.
- **Juste avant d'écrire, l'outil relit la variable** : si elle a changé depuis la lecture
  sur laquelle il a calculé son écriture, il n'écrit rien.
- **Une seule écriture**, avec les attributs d'origine, puis **relecture** : l'outil
  vérifie que seuls les octets du réglage ont changé, et sort en erreur sinon.
- **Un seul écrivain à la fois** : toute commande lancée avec `--apply`, et F10 dans
  l'interface, prennent un verrou (`/run/lock/bios-settings-efivars.lock` ; pour une copie
  donnée par `--efivars`, dans la copie) avant la sauvegarde. S'il est déjà pris —
  l'interface d'un autre terminal, un script —, l'outil refuse sans attendre et n'écrit
  rien, pas même la sauvegarde.

## Ce que l'outil ne sait pas, et les risques

- **Le BIOS peut ignorer une valeur écrite.** Sur la DS2501, `AmdSetup` contenait déjà
  16G pour la mémoire réservée à la carte graphique, alors que le système n'en voyait
  que 2 Gio : ce réglage passe par l'APCB, et même recopiée, la taille imposée y est
  écartée (voir plus haut et `doc/ds2501.md`). Après une écriture, vérifie l'effet réel
  au redémarrage, pas seulement la variable.
- **Une valeur que le matériel ne supporte pas peut empêcher le démarrage**, même si
  elle figure au menu. Le recours est alors le *clear CMOS* de la carte mère — dont
  rien ne garantit qu'il remette aussi les variables UEFI à zéro.
- **Les rappels du BIOS ne sont pas reproduits.** Dans l'écran du BIOS, changer un
  réglage marqué `CALLBACK` exécute du code du pilote, qui peut en modifier d'autres. Sur
  la DS2501 : « DT Slot Power Enable » sur x4 coupe aussi LAN, WLAN et WWAN ; « SATA
  Controller » sur Auto remet « SATA Mode » sur AHCI ; « Custom Pstate0 » sur Custom
  remplit la tension et la fréquence. L'outil n'écrit que le réglage demandé, et peut donc
  produire une combinaison que l'écran ne produirait pas : il avertit, sans refuser, et la
  liste rouge couvre les cas dangereux connus.
- **Un catalogue construit avant le relevé des drapeaux ne les a pas.** L'outil le dit
  (`search -d`, interface, `set`, F10) ; il ne peut alors ni refuser un réglage en lecture
  seule ni avertir d'un rappel. Refais-le avec la commande `catalog`.
- **La liste rouge n'est ni complète ni démontrée.** Ses entrées viennent du code et des
  menus du BIOS ; leur effet n'a pas été essayé. Les réglages d'`AMD_PBS_SETUP` portent
  les intitulés de la carte de référence AMD, et leur effet sur la DS2501 n'est pas
  établi : la liste les retient parce que des NVMe et la carte réseau peuvent être
  derrière ces ports PCIe. Elle ne couvre pas les champs recopiés dans l'APCB, que garde
  la liste blanche d'`apcb-checksum`.
- **Les conditions d'affichage ne sont évaluées que par l'interface et par `import`**, et
  seulement pour les opérations courantes (comparaisons, ET, OU, NON). Les commandes
  `search`, `get` et `set` listent et acceptent aussi des réglages que le BIOS cache ou
  grise dans l'état actuel.
- **Seule la compression LZMA est prise en charge.** Un BIOS compressé autrement (Tiano,
  LZMA avec filtre x86) donnera un catalogue incomplet.
- **Les intitulés viennent d'une association** entre paquets de chaînes et paquets de
  formulaires, que l'image ne déclare pas toujours. L'outil prend le paquet de chaînes
  de la même liste de paquets HII ; à défaut, celui de la même image PE ; à défaut, le
  plus proche en octets. Quand la liste ou l'image en contient plusieurs, il prend celui
  qui retrouve le plus de chaînes citées. Le catalogue note pour chaque question comment
  le paquet a été choisi (`source.strings_choice` : `same-hii-list`, `same-pe-image` ou
  `nearest`) et la proportion de chaînes retrouvées (`source.strings_coverage`). Une
  proportion de 1 ne prouve rien : un gros paquet d'un autre module peut tout couvrir (sur
  la DS2501, les questions du RAID ont porté, avec une couverture de 1, les intitulés
  d'AMD Overclocking), et le bon paquet perd des points sur les chaînes que le pilote
  remplit à l'exécution. Ces chaînes restent vides dans le catalogue : une question sans
  intitulé apparaît dans l'interface sous son identifiant. Restent des suppositions :
  `nearest`, et le choix entre plusieurs paquets d'une même image. Vérifie toujours l'aide
  et les options d'une question avant d'y écrire.
- **Certaines variables sont invisibles du système** (sans l'attribut RT) : le
  catalogue les décrit, mais on ne peut ni les lire ni les écrire. Sur la DS2501, c'est le
  cas de la variable principale `Setup`.

## Tests

```
python3 -m unittest discover -s tests
```

Ils fabriquent leurs propres images, paquets HII et dossier efivarfs : ils ne touchent
ni à la puce ni aux vraies variables. Un test vérifie que chaque message a sa traduction
française.

## Traduire

Les messages sont écrits en anglais dans le code, passés par `_()` ; les traductions
françaises sont dans `bios_settings/fr.py`, indexées par le texte anglais. Voir
`AGENTS.md`.

## Licence

MIT, voir `LICENSE`.
