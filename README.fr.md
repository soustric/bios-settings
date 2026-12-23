[English version](README.md)

<h1 align="center">bios-settings</h1>

<p align="center">
  <b>Lire, sauvegarder et modifier les réglages d'un BIOS UEFI depuis Linux — dans ses propres menus, au terminal.</b>
</p>

<p align="center">
  <a href="LICENSE"><img alt="Licence : MIT" src="https://img.shields.io/badge/licence-MIT-blue"></a>
  <img alt="Python 3.7 ou plus" src="https://img.shields.io/badge/python-3.7%2B-informational">
  <img alt="Bibliothèque standard seulement" src="https://img.shields.io/badge/d%C3%A9pendances-aucune-success">
  <img alt="Linux, UEFI" src="https://img.shields.io/badge/plateforme-Linux%20%C2%B7%20UEFI-lightgrey">
</p>

<p align="center">
  <img src="doc/images/browse-fr.svg" width="820"
       alt="L'interface au clavier ouverte sur AMD CBS, GFX Configuration. À gauche, iGPU Configuration passe à UMA_SPECIFIED, marqué en attente, ce qui fait apparaître UMA Frame buffer Size. À droite, la fiche du réglage : valeurs actuelle, en attente et par défaut, un avertissement sur la recopie dans l'APCB, les cinq choix possibles, puis la variable, le décalage et les drapeaux.">
  <br>
  <sub>Les menus AMD CBS d'un mini-PC Dinson DS2501. Un changement est en attente : rien n'est écrit avant F10, et jamais en lecture seule.</sub>
</p>

bios-settings lit les menus du BIOS dans sa puce et les affiche comme le ferait l'écran de
configuration du BIOS, avec la valeur actuelle de chaque réglage, lue dans les variables UEFI.
Il a été écrit pour un mini-PC Dinson DS2501 (Ryzen 7 5825U, BIOS AMI) dont l'écran de
configuration reste noir, et il fonctionne sur toute machine UEFI dont les réglages sont des
variables accessibles au système.

- **Les vrais menus du BIOS**, décodés depuis la puce : intitulés, aide, choix, valeurs par
  défaut, conditions d'affichage, réglages cachés et grisés.
- **Rien n'est écrit sans le demander** : l'interface s'ouvre en lecture seule, et chaque
  commande reste une simulation tant que `--apply` n'est pas ajouté.
- **Une sauvegarde vérifiée avant chaque écriture**, la variable relue juste avant d'écrire, et
  encore juste après.
- **Python 3.7 ou plus, bibliothèque standard seulement** : rien à installer, rien à
  télécharger.

## Démarrage rapide

```
git clone https://github.com/soustric/bios-settings.git
cd bios-settings
sudo ./bios-settings               # l'interface au clavier, en lecture seule
sudo ./bios-settings --write       # la même, où F10 peut écrire après confirmation
./bios-settings --help             # les commandes
```

Pour écrire, il faut aussi la commande `chattr`. Les messages sont en anglais, ou en français
quand la langue du système l'est (`LANG=fr_FR.UTF-8`), quand `BIOS_SETTINGS_LANG=fr`, ou avec
`--lang fr`. Les commandes et leurs options, elles, restent en anglais. Les fichiers que l'outil
écrit (catalogue, export, manifeste d'une sauvegarde) sont en UTF-8 quelle que soit la langue
du système ; sur un terminal qui ne l'est pas, un caractère qu'il ne sait pas afficher est
remplacé par `?`.

<p align="center">
  <img src="doc/images/home-fr.svg" width="700"
       alt="L'accueil : la carte (Dinson DS2501), la version du BIOS (DS2501.A..002 du 12/12/2012, AMI), le mode lecture seule, et trois choix : lire le BIOS de cette carte mère, ouvrir un fichier, quitter.">
  <br>
  <sub>L'accueil propose de lire le BIOS de la carte mère (une dizaine de secondes, rien n'est écrit) ou d'ouvrir une image du BIOS ou un catalogue.</sub>
</p>

## Principe

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="doc/images/how-it-works-fr-dark.svg">
  <img src="doc/images/how-it-works-fr-light.svg" width="100%"
       alt="La puce du BIOS est lue par /dev/mem dans une image du BIOS (read-chip). L'image est décodée en un catalogue des menus (catalog). Le catalogue désigne les octets des variables UEFI que set et import modifient. Avant toute écriture : une sauvegarde vérifiée, la variable relue, une seule écriture relue, rien sans --apply.">
</picture>

Un réglage du BIOS est un octet (ou quelques octets) dans une **variable UEFI**, que Linux
expose sous `/sys/firmware/efi/efivars`. Encore faut-il savoir **quelle variable, à quel
décalage, sur quelle largeur, avec quelles valeurs** : c'est la description des menus du BIOS
qui le dit (l'IFR, *Internal Forms Representation*). Elle se trouve dans l'image du BIOS,
compressée.

1. **Lire l'image du BIOS** (`read-chip`). Le processeur projette les 16 derniers Mio de la
   puce juste sous la barre des 4 Gio, aux adresses `ff000000` à `ffffffff`. L'outil les lit
   par `/dev/mem`, deux fois, et refuse de continuer si les deux lectures diffèrent.
2. **Décoder les menus** (`catalog`) : décompression des volumes LZMA, puis lecture des paquets
   HII de chaînes et de formulaires. Le résultat est un catalogue JSON de toutes les questions :
   intitulé, aide, menu, variable, GUID, décalage, largeur, choix, valeur par défaut et
   drapeaux.
3. **Lire et sauvegarder** (`search`, `get`, `backup`, `export`).
4. **Écrire** (`set`, `restore`, `import`), en simulation tant que `--apply` n'est pas ajouté.
5. **Ou tout faire au clavier** (l'interface), dans les menus du BIOS, comme dans son écran de
   configuration.

Pourquoi pas `flashrom` ? Sur la DS2501, le BIOS interdit au système l'accès direct à la puce
(`SpiAccessMacRomEn=0, SpiHostAccessRomEn=0`). La fenêtre mémoire, elle, reste lisible.
Pourquoi pas UEFIExtract et IFRExtractor ? Ce sont des binaires à télécharger, alors que le
décodage nécessaire tient en quelques centaines de lignes qu'on peut relire.

## Utilisation

```
D=/var/lib/bios-settings

# 1. Image du BIOS et catalogue des menus (une fois par version du BIOS, sur la machine)
./bios-settings read-chip $D/bios.bin                       # --reads N : N lectures (2 par défaut, au moins 2)
./bios-settings catalog $D/bios.bin $D/catalog.json

# 2. Chercher et lire
./bios-settings search $D/catalog.json uma -d               # -d : choix, aide, menu, drapeaux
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

# DS2501 seulement : faire recopier AmdSetup dans l'APCB par le BIOS (voir plus bas)
./bios-settings apcb-checksum --catalog $D/catalog.json
./bios-settings apcb-checksum --update                     # simulation
./bios-settings apcb-checksum --update --apply
```

`read-chip` et `catalog` refusent d'écraser un fichier existant ; `catalog` refuse aussi un
fichier où il ne trouve aucun volume UEFI, qui n'est donc pas une image de BIOS.

L'option `--efivars DOSSIER`, placée avant la commande, fait travailler l'outil sur une copie
du dossier efivarfs, pour les essais. Sur une copie, l'outil ne vérifie pas l'identité de la
machine (voir les garde-fous). Un dossier monté en efivarfs, dans un conteneur par exemple,
compte comme les vraies variables, où qu'il soit.

Une question se désigne par son intitulé exact, ou par son identifiant `Variable:0xdécalage`
quand plusieurs questions portent le même nom. Quand deux variables portent le même nom sous
deux GUID, l'identifiant porte le début du GUID : `Setup-80e1202e:0x0`. Une valeur se donne par le libellé du choix
(`4G`) ou par un nombre (`0x1000`).

**Les sauvegardes** vont dans `/var/lib/bios-settings/backups`, ou dans le dossier indiqué par
`--backups` ou par la variable d'environnement `BIOS_SETTINGS_BACKUPS`. Chacune est un dossier
daté : les fichiers bruts d'efivarfs (attributs et données) et un `manifest.json` qui donne
l'empreinte de chaque variable, l'identité de la machine et le dossier où les variables ont été
lues (un essai sur une copie arrive ici aussi). Sur un système dont la racine vit
en mémoire (unRAID, systèmes live), `/var/lib` ne survit pas à un redémarrage : l'outil le
signale après chaque sauvegarde, et dans le récapitulatif de F10. Faites alors pointer
`BIOS_SETTINGS_BACKUPS` vers un disque.

`restore` prend le nom de la variable. Quand la sauvegarde contient deux variables du même
nom, sous deux GUID, donnez `NOM-GUID`, le nom de son fichier sans `.var` ; c'est ce que fait
déjà le chemin de retour qu'affichent `set`, `import` et `apcb-checksum`.

## Naviguer au clavier

```
./bios-settings                                         # accueil : puce ou fichier
./bios-settings browse $D/catalog.json                  # directement un catalogue, en lecture seule
./bios-settings browse $D/bios.bin --write              # ou une image ; F10 peut écrire
```

L'accueil indique la machine (carte, version du BIOS) et le mode, lecture seule ou écriture.
« Ouvrir un fichier » parcourt les dossiers, en partant de celui des sauvegardes, et n'affiche
que les images et les catalogues (`.` affiche tout, `/` permet de taper un chemin). Quitter
les menus par `q` ramène à l'accueil.

<p align="center">
  <img src="doc/images/search-fr.svg" width="820"
       alt="Une recherche sur uma : trois résultats. UMA Frame buffer Size est sélectionné, marqué c parce que le BIOS le cache dans l'état actuel ; sa fiche présente quinze tailles sur trois colonnes, 4G actuelle et 2G par défaut.">
  <br>
  <sub>La recherche (<code>/</code>) trouve un réglage par son intitulé, son aide ou son identifiant, même dans un menu que le BIOS cache.</sub>
</p>

Les menus à gauche, la fiche du réglage sélectionné à droite, en cinq parties :

- **l'aide du BIOS**, avec ses retours à la ligne ;
- **Valeur** : actuelle, en attente, par défaut, bornes d'un nombre, et si le réglage est
  modifiable — sinon, pourquoi (lecture seule, grisé, caché, variable invisible) ;
- **À savoir**, en termes simples : réglage à *callback*, redémarrage demandé, recopie dans
  l'APCB, liste rouge et moyen de revenir en arrière, condition impossible à évaluer ;
- **Choix possibles**, en colonnes quand ils sont nombreux : le choix retenu en plein, la
  valeur actuelle et celle par défaut signalées, les valeurs de la liste rouge marquées `!` ;
- **Détails techniques** : identifiant, variable et décalage, type, drapeaux, menu.

Une fiche trop longue pour le panneau se lit en entier avec `i`. Les couleurs s'adaptent au
terminal : 256 couleurs, 8, ou aucune (gras et vidéo inverse).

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

**Rien n'est écrit pendant la navigation.** Un réglage modifié est marqué `●` et reste en
attente. F10 en affiche le récapitulatif, avant et après ; en mode écriture, il demande
confirmation (`o` en français, `y` en anglais, ou le mot `risque` pour la liste rouge),
puis vérifie chaque variable à écrire : contenu inchangé depuis l'ouverture, attributs NV et
RT ; et les variables que lisent les conditions d'affichage des changements, inchangées elles
aussi. Qu'une seule pose problème, et rien n'est écrit, pas même la sauvegarde ; si l'une a
changé, les valeurs sont relues, et les changements que le nouvel état refuse (grisés, par
exemple) sont abandonnés, pour que le F10 suivant parte d'elles. Il sauvegarde ensuite toutes
les variables lisibles du catalogue, écrit chaque variable une seule fois et la relit. Si une écriture
échoue malgré tout en cours de route, il indique les variables déjà écrites, retire leurs
changements de l'attente, relit tout et rappelle où se trouve la sauvegarde.

<p align="center">
  <img src="doc/images/summary-fr.svg" width="820"
       alt="Le récapitulatif de F10 en lecture seule : iGPU Configuration, de UMA_GAME_OPTIMIZED à UMA_SPECIFIED, AmdSetup:0xc1. Lancé en lecture seule : relancez avec --write pour écrire.">
  <br>
  <sub>F10 récapitule les changements, avant et après. Lancée en lecture seule, l'interface explique comment écrire au lieu d'écrire.</sub>
</p>

**Comme dans le BIOS, un réglage grisé ne se modifie pas**, pas plus qu'un réglage en lecture
seule, ni qu'un réglage caché, sauf quand la touche `c` affiche les réglages cachés. Un
élément que le BIOS désactive (`DISABLE_IF`) est caché et n'est jamais modifiable. Un réglage
dont la variable n'est pas modifiable depuis le système (sans NV ou sans RT) est refusé de
même, avant toute mise en attente. Une condition que l'outil ne sait pas évaluer (marquée
`?`) ne bloque rien. Seules comptent les conditions du réglage lui-même, pas celles du lien qui
mène à son menu : par la recherche (`/`), un réglage d'un menu caché reste modifiable sans la
touche `c`.

**Les conditions d'affichage sont évaluées avec les valeurs en attente** : choisir `UMA_AUTO`
dans « iGPU Configuration » fait disparaître « UMA Frame buffer Size », comme dans le BIOS.
Quand une condition dépend d'une variable que le système ne voit pas (sur la DS2501, `Setup`),
l'outil ne peut pas trancher : le réglage reste affiché, marqué `?`.

<details>
<summary><b>Les textes que le BIOS ne remplit qu'au démarrage</b></summary>

Les lignes de texte que le BIOS ne remplit qu'au démarrage (version et date du BIOS, mémoire
installée, TPM…) valent `N/A` ou sont vides dans l'image de la puce. Sur la machine,
l'interface les reprend dans la base des menus que le BIOS laisse en mémoire : la variable
`HiiDB` des BIOS AMI en donne l'adresse et la taille, et l'outil ne la lit, en lecture seule,
que si `/proc/iomem` la situe dans une zone réservée au firmware. Le message du bas indique
combien de lignes ont été reprises, ou pourquoi aucune ne l'a été. Le catalogue sur le disque
ne change pas. Restent telles quelles, affichées « (au démarrage) », les lignes que le BIOS ne
remplit qu'à l'ouverture de leur écran, ainsi que les menus absents de cette base ou présents
plusieurs fois (une carte réseau par port).

</details>

## Exporter et importer

`backup` conserve des octets bruts : de quoi revenir en arrière, mais rien de lisible.
`export` écrit les réglages **par leur nom**, dans un fichier JSON à raison d'un réglage par
ligne, pour qu'un `diff` entre deux exports se lise d'un coup d'œil :

```
{"id": "AmdSetup:0xc1", "prompt": "iGPU Configuration", "value": "UMA_GAME_OPTIMIZED", "default": "UMA_SPECIFIED", "menu": "AMD CBS > GFX Configuration", ...}
```

L'en-tête porte l'identité de la machine (carte, produit, version du BIOS). Une valeur
s'écrit par le libellé de son choix, ou par un nombre quand le libellé manque ou est ambigu.
Pour modifier un réglage à la main, changez sa `value`. `-` à la place du fichier désigne la
sortie standard pour `export`, l'entrée standard pour `import`. Les variables invisibles pour
le système ne sont pas exportées ; l'outil indique combien, et nomme celles qu'il ne lit pas
pour une autre raison.

`import` ne change que les réglages qui diffèrent de l'état actuel, en simulation tant que
`--apply` n'est pas ajouté, avec les garde-fous de `set` (liste rouge et `--accept-risk`,
*callbacks*, recopie dans l'APCB) et une seule sauvegarde avant d'écrire. C'est **tout ou
rien** : qu'un réglage soit absent du catalogue, porte un autre intitulé, ait une valeur non
permise, soit en lecture seule ou grisé, et rien n'est écrit. **La version du BIOS est
imposée** : l'export doit venir de la machine et du BIOS du catalogue (carte, produit,
version), sinon il est refusé, car ses décalages ne seraient plus valables. Les conditions
d'affichage sont évaluées avec les valeurs en attente, quel que soit l'ordre du fichier ; un
réglage caché est accepté, comme par `set`.

Usages : conserver l'état du BIOS dans un dépôt et le comparer d'une fois sur l'autre ; le
réappliquer après un *clear CMOS* ou une remise aux valeurs par défaut. Après une mise à jour
du BIOS, l'export de l'ancienne version est refusé : il sert alors de liste de réglages à
refaire à la main.

## Sécurité

> [!WARNING]
> Une valeur que le matériel ne supporte pas peut empêcher la machine de démarrer, même si
> elle figure au menu, et rien ne garantit que le *clear CMOS* remette les variables UEFI à
> zéro. Essayez d'abord une écriture sur une copie d'efivarfs (`--efivars`), gardez une image
> de la puce hors de la machine, et lisez les risques ci-dessous.

Toute écriture passe par les mêmes étapes, qu'elle vienne de `set`, d'`import`, de
`restore`, d'`apcb-checksum` ou de F10 :

1. **une simulation par défaut** : sans `--apply` (ou F10 dans une interface lancée avec
   `--write`), rien n'est écrit ;
2. **des vérifications** sur la valeur (un choix que propose le BIOS, dans les bornes), sur
   le réglage (ni en lecture seule, ni grisé), sur la variable (taille attendue, modifiable
   depuis le système) et sur la machine (le catalogue, ou la sauvegarde, doit venir de cette
   machine et de ce BIOS) ;
3. **un verrou**, pour qu'un seul écrivain à la fois travaille sur les variables ;
4. **la variable relue** : si elle a changé depuis sa lecture, ou l'une de celles que lisent
   les conditions d'affichage du changement, rien n'est écrit, pas même la sauvegarde ;
5. **une sauvegarde**, forcée sur le disque et relue, qui doit contenir la variable telle
   qu'elle a été lue : toutes les variables lisibles du catalogue, ou la variable visée pour
   `restore` et `apcb-checksum` ;
6. **la variable relue juste avant d'écrire**, puis **une seule écriture**, avec les attributs d'origine, **puis une relecture** : seuls les
   octets du réglage peuvent avoir changé.

<details>
<summary><b>Tous les garde-fous de l'écriture</b></summary>

- **Simulation par défaut** : sans `--apply`, rien n'est écrit ; l'outil montre l'ancienne et
  la nouvelle valeur, octets compris.
- **Seules les valeurs que propose le BIOS** sont acceptées : un choix de la liste, ou un
  nombre dans les bornes d'un champ numérique. Le contrôle se fait champ par champ : ce que les
  *callbacks* du BIOS changeraient en même temps n'est pas reproduit (voir les risques).
- **Un réglage en lecture seule n'est pas écrit** : `set`, `import` et l'interface refusent
  une question que le BIOS déclare en lecture seule (drapeau `READ_ONLY`).
- **Une liste rouge pour la DS2501** (`bios_settings/ds2501.py`) : les réglages dont
  l'écriture peut empêcher le démarrage ou couper l'accès à la machine. Contrôleur SATA
  désactivé ; contrôleurs USB (XHCI0, XHCI1) et ports USB désactivés, ainsi que « USB Port0
  Disable » ; dans `AMD_PBS_SETUP`, mode RAID des NVMe, alimentation des connecteurs SSD, DT,
  LAN et EVAL, horloges des ports PCIe (« Unused GPP Clocks Off », `CLK_REQ0` à `CLK_REQ6`) et
  tension VDDIO ; « Custom Pstate0 » sur Custom ; `Timeout` à 65535, l'attente sans fin.
  Chaque entrée donne la raison et le moyen de revenir en arrière qui reste. `set` et `import`
  les signalent, en simulation comme à l'écriture, et n'écrivent pas sans `--accept-risk`.
  Dans l'interface, F10 marque ces changements d'un `!`, en donne la raison et le moyen de
  revenir en arrière, et demande de taper `risque` au lieu de `o`. Après l'écriture, `set` et
  F10 rappellent que restaurer la sauvegarde suppose que la machine démarre et reste
  joignable, et indiquent l'autre moyen de revenir en arrière. La liste ne vaut que pour un
  catalogue construit sous `DS2501.A..002`, et pour la variable de même nom et de même GUID.
  Sous un autre BIOS, `set` et F10 préviennent qu'elle ne signale plus rien.
- **Les erreurs sont expliquées, jamais sous forme de trace Python** : un `chattr` qui
  échoue, une écriture que le système refuse, une sauvegarde tronquée ou un manifeste illisible
  donnent une ligne `Erreur :` et un code de sortie non nul. Si `chattr +i` échoue après
  l'écriture, le message précise que la variable est écrite et relue. Les sauvegardes sont
  forcées sur le disque (`fsync`) avant toute écriture dans le BIOS.
- **Un avertissement pour les réglages à *callback*** (drapeau `CALLBACK`) : la simulation et
  le message de réussite de `set`, ainsi que le récapitulatif de F10, rappellent que l'écran du
  BIOS exécuterait du code du pilote, qui peut modifier d'autres réglages, et que l'outil
  n'écrit que celui-ci. Ce n'est pas un refus.
- **`apcb-checksum --update --apply` refuse si des champs jamais essayés diffèrent du défaut**
  (essayés : `0xc1`, `0xc4`), sauf ceux acceptés un par un avec `--accept` (voir plus bas).
- **Le catalogue doit venir de cette machine** : sur les vraies variables, `set`, `import`,
  `export` et `browse --write` comparent la carte, le produit et la version du BIOS relevés à
  la construction du catalogue (`built_on`) avec ceux de la machine en marche, et refusent au
  moindre écart, ou si le catalogue ne les porte pas ; la navigation en lecture seule se
  contente d'avertir. Un catalogue construit sous une autre version du BIOS est donc refusé.
  Ce contrôle porte sur la machine où le catalogue a été construit ; pour l'image décodée,
  l'outil n'a qu'un indice : une image venue d'un fichier doit contenir, en clair, la version
  du BIOS en marche (sur la DS2501, `DS2501.A..002` y figure une fois). Sinon, `catalog`
  avertit, et le catalogue, comme l'image ouverte depuis l'accueil, ne sert qu'à lire. Cet
  indice ne prouve rien pour une version courte ou répandue : le plus sûr reste de lire la
  puce de la machine, depuis l'accueil ou avec `read-chip`.
- **Un catalogue ou une sauvegarde modifiés à la main sont vérifiés avant usage** : format et
  version du catalogue, champs de ses questions, menus et conditions d'affichage ; un nom de
  variable, un GUID ou un fichier de sauvegarde qui mènerait hors du dossier efivarfs ou hors
  de la sauvegarde est refusé. La décompression d'une image s'arrête au-delà de 256 volumes ou
  de 256 Mio (le DS2501 donne 15 blocs, 25 Mio), et `catalog` refuse une image de plus de
  64 Mio.
- **Deux changements sur les mêmes octets sont refusés.** Quand deux questions décrivent les
  mêmes octets d'une variable avec deux largeurs, le second changement est refusé tant que le
  premier n'est pas annulé : écrits ensemble, l'un déferait une partie de l'autre.
- **La variable doit avoir la taille qu'attend le catalogue.**
- **Elle doit être modifiable depuis le système** (attributs NV et RT).
- **`restore` refuse une sauvegarde d'une autre machine** : sur les vraies variables,
  l'identité enregistrée dans son manifeste (carte, produit, version du BIOS) doit être celle
  de la machine en marche. Les sauvegardes prises par l'ancienne version française de l'outil
  (`reglages-bios`, manifeste `manifeste.json`) se restaurent toujours.
- **`restore` refuse, sur les vraies variables, la sauvegarde d'une copie** : un essai avec
  `--efivars` laisse sa sauvegarde dans le même dossier que les autres, avec l'identité de la
  machine en marche. Depuis la 0.3.6, le manifeste enregistre où les variables ont été lues ;
  une sauvegarde antérieure ne le dit pas, et elle est acceptée.
- **Sauvegarde automatique** avant d'écrire : toutes les variables lisibles du catalogue pour
  `set`, `import` et l'interface, la variable visée pour `restore` et `apcb-checksum` ; pas de
  sauvegarde, pas d'écriture.
- **Juste avant d'écrire, l'outil relit la variable** : si elle a changé depuis la lecture qui
  a servi à calculer l'écriture, il n'écrit rien.
- **Une seule écriture**, avec les attributs d'origine, puis **une relecture** : l'outil
  vérifie que seuls les octets du réglage ont changé, et se termine sur une erreur sinon.
- **L'attribut immuable est laissé comme il était** : le noyau le pose sur la plupart des
  variables ; l'outil le lève le temps de l'écriture et le remet. Une variable qui ne le portait
  pas (`Timeout`, `BootOrder`) est écrite sans `chattr`, et reste sans.
- **Un seul écrivain à la fois** : toute commande lancée avec `--apply`, et F10 dans
  l'interface, prennent un verrou (`/run/lock/bios-settings-efivars.lock` ; pour une copie
  indiquée par `--efivars`, dans la copie) avant la sauvegarde. S'il est déjà pris — par
  l'interface dans un autre terminal, par un script —, l'outil refuse sans attendre et n'écrit
  rien, pas même la sauvegarde.

</details>

<details>
<summary><b>Ce que l'outil ne sait pas, et les risques</b></summary>

- **Le BIOS peut ignorer une valeur écrite.** Sur la DS2501, `AmdSetup` contenait déjà 16G
  pour la mémoire réservée à la carte graphique, alors que le système n'en voyait que 2 Gio :
  ce réglage passe par l'APCB, et même une fois recopiée, la taille imposée y est écartée
  (voir plus bas et `doc/ds2501.md`). Après une écriture, vérifiez l'effet réel au
  redémarrage, pas seulement la variable.
- **Une valeur que le matériel ne supporte pas peut empêcher le démarrage**, même si elle
  figure au menu. Le recours est alors le *clear CMOS* de la carte mère — dont rien ne garantit
  qu'il remette aussi les variables UEFI à zéro.
- **Les *callbacks* du BIOS ne sont pas reproduits.** Dans l'écran du BIOS, modifier un
  réglage marqué `CALLBACK` exécute du code du pilote, qui peut en modifier d'autres. Sur la
  DS2501 : « DT Slot Power Enable » sur x4 coupe aussi LAN, WLAN et WWAN ; « SATA Controller »
  sur Auto remet « SATA Mode » sur AHCI ; « Custom Pstate0 » sur Custom remplit la tension et
  la fréquence. L'outil n'écrit que le réglage demandé, et peut donc produire une combinaison
  que l'écran ne produirait pas : il avertit sans refuser, et la liste rouge couvre les cas
  dangereux connus.
- **Un catalogue construit avant le relevé des drapeaux ne les contient pas.** L'outil le
  signale (`search -d`, interface, `set`, F10) ; il ne peut alors ni refuser un réglage en
  lecture seule, ni avertir d'un *callback*. Refaites-le avec la commande `catalog`.
- **La liste rouge n'est ni complète ni démontrée.** Ses entrées viennent du code et des
  menus du BIOS ; leur effet n'a pas été essayé. Les réglages d'`AMD_PBS_SETUP` portent les
  intitulés de la carte de référence AMD, et leur effet sur la DS2501 n'est pas établi : la
  liste les retient parce que des NVMe et la carte réseau peuvent se trouver derrière ces ports
  PCIe. Elle ne couvre pas les champs recopiés dans l'APCB, que protège la liste blanche
  d'`apcb-checksum`.
- **Les conditions d'affichage ne sont évaluées que par l'interface, `set` et `import`**, et
  seulement pour les opérations courantes (comparaisons, ET, OU, NON). `search` et `get`
  listent aussi des réglages que le BIOS cache ou grise dans l'état actuel ; `set` accepte un
  réglage caché, nommé exprès, pas un réglage grisé. Il en va de même d'une option que le BIOS
  cache dans l'état actuel : l'interface ne la propose que si les réglages cachés sont montrés
  (touche `c`), `set` et `import` l'acceptent sans avertir.
- **Seule la compression LZMA est prise en charge.** Un BIOS compressé autrement (Tiano, LZMA
  avec filtre x86) donnera un catalogue incomplet.
- **Les intitulés viennent d'une association** entre paquets de chaînes et paquets de
  formulaires, que l'image ne déclare pas toujours. L'outil prend le paquet de chaînes de la
  même liste de paquets HII ; à défaut, celui de la même image PE ; à défaut, le plus proche
  en octets. Quand la liste ou l'image en contient plusieurs, il prend celui qui retrouve le
  plus de chaînes citées. Le catalogue note pour chaque question comment le paquet a été
  choisi (`source.strings_choice` : `same-hii-list`, `same-pe-image` ou `nearest`) et la
  proportion de chaînes retrouvées (`source.strings_coverage`). Une proportion de 1 ne prouve
  rien : un gros paquet d'un autre module peut tout couvrir (sur la DS2501, les questions du
  RAID ont un temps porté, avec une couverture de 1, les intitulés d'AMD Overclocking), et le
  bon paquet perd des points sur les chaînes que le pilote remplit à l'exécution. Ces chaînes
  restent vides dans le catalogue : une question sans intitulé apparaît dans l'interface sous
  son identifiant. Restent des suppositions : `nearest`, et le choix entre plusieurs paquets
  d'une même image. Vérifiez toujours l'aide et les choix d'une question avant d'y écrire.
- **Certaines variables sont invisibles pour le système** (sans l'attribut RT) : le catalogue
  les décrit, mais on ne peut ni les lire ni les écrire. Sur la DS2501, c'est le cas de la
  variable principale `Setup`.
- **Les réglages stockés au bit près sont laissés de côté.** EDK2 peut ranger plusieurs
  réglages dans un même octet (une structure à champs de bits) : l'outil lit et écrit des
  octets entiers, une écriture changerait donc les réglages voisins. La commande `catalog` les
  compte ; l'interface les montre comme du texte, « champ de bits : non pris en charge ». La
  DS2501 n'en a pas.
- **Une valeur par défaut calculée par une expression n'est pas affichée.** Le BIOS la calcule
  quand il charge ses valeurs par défaut (sur la DS2501, trois réglages de la carte réseau
  Intel reprennent la valeur d'une autre question) ; l'outil ne le reproduit pas.
- **Un catalogue construit avant la 0.3.4** garde les anciens identifiants des deux variables
  `Setup`, et peut contenir des réglages stockés au bit près : reconstruisez-le avec la
  commande `catalog`.

</details>

## La somme de contrôle AMD CBS (DS2501)

Sur les cartes AMD, certains réglages — dont la mémoire réservée à la carte graphique — ne
sont pas lus dans la variable `AmdSetup`, mais dans l'**APCB**, un bloc stocké sur la puce et
lu par le processeur de sécurité AMD. Le BIOS de la DS2501 le recopie depuis la variable
quand on enregistre les réglages dans son écran, ou au démarrage quand la somme de contrôle
enregistrée au décalage 8 de la variable diffère de celle de l'APCB. Écrire un réglage sans
changer la somme de contrôle ne recopie rien : le réglage reste sans effet.

`apcb-checksum` recalcule cette somme de contrôle (`bios_settings/cbs.py`) et liste les
réglages recopiés qui diffèrent du défaut. Avec `--update --apply`, la commande enregistre la
somme calculée : au démarrage suivant, **le BIOS réécrit l'APCB sur la puce**, et le
processeur de sécurité le lit au démarrage d'après. Sur la DS2501, il applique le mode de la
mémoire vidéo mais écarte la taille imposée : UMA_GAME_OPTIMIZED y donne 4 Gio, UMA_SPECIFIED
est resté à 2 Gio. Le mécanisme, ce qui en est vérifié et ce qui ne l'est pas :
`doc/ds2501.md` (en anglais).

<details>
<summary><b>La commande en détail</b></summary>

Ce que le processeur de sécurité applique reste à vérifier réglage par réglage : sur la
DS2501, UMA_SPECIFIED est resté à 2 Gio avec 16G comme avec 4G, les deux tailles essayées. La
commande refuse tout autre BIOS que `DS2501.A..002` et toute variable dont la structure n'est
pas celle attendue.

Avec `--apply`, la commande refuse d'enregistrer la somme de contrôle si des champs autres que
ceux déjà essayés sur la machine, le mode et la taille de la mémoire vidéo (`0xc1`, `0xc4`),
diffèrent du défaut, sauf s'ils sont acceptés un par un (`--accept 0x4b,0x52`, en
hexadécimal avec `0x`) : le BIOS les recopierait dans l'APCB, que le processeur de sécurité
lit avant lui, et un mauvais réglage peut empêcher le démarrage. Elle liste les champs qui
diffèrent du défaut, signale ceux qui n'ont jamais été essayés, et les nomme si on lui donne
`--catalog` ; sinon, elle précise qu'elle ne les désigne que par leur décalage. `--accept`
refuse un décalage qui n'est pas l'un des champs copiés.

« À jour » signifie seulement que la variable est cohérente avec sa somme de contrôle :
l'outil ne lit pas l'APCB, et ne sait donc pas s'il contient ces réglages. La sauvegarde que
prend `apcb-checksum --update --apply` contient déjà les nouveaux réglages : la restaurer ne
défait que la somme de contrôle, et seulement avant le redémarrage. Pour revenir sur les
réglages eux-mêmes, restaurez la sauvegarde que `set` ou F10 a prise avant de les modifier.

Pour un réglage recopié dans l'APCB, `set`, `import` et l'interface le signalent : il reste
sans effet jusqu'à `apcb-checksum --update --apply`.

</details>

## Tests

```
python3 -m unittest discover -s tests
```

Ils fabriquent leurs propres images, paquets HII et dossier efivarfs : ils ne touchent ni à la
puce ni aux vraies variables. Un test vérifie que chaque message a sa traduction française.

Les captures d'écran viennent de `doc/screenshots.py`, qui pilote l'interface en lecture seule
dans tmux et convertit chaque écran en SVG (`python3 doc/screenshots.py CATALOGUE`, avec le
catalogue de la DS2501) ; le schéma vient de `doc/diagram.py`.

## Traduire

Les messages sont écrits en anglais dans le code et passent par `_()` ; les traductions
françaises se trouvent dans `bios_settings/fr.py`, indexées par le texte anglais. Voir
`AGENTS.md`.

## Licence

MIT, voir `LICENSE`.
