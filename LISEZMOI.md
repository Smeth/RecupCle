# RécupClé

Récupère les fichiers d'une clé USB ou d'un disque externe sans rien écrire dessus.
Seule la réparation d'un disque RAW, toujours facultative et confirmée, écrit sur le disque.

## Démarrer

1. Installe Python 3.10 ou plus récent (python.org, case « Add Python to PATH »).
2. Décompresse tout le dossier sur le PC, pas sur la clé à récupérer.
3. Double-clique sur `lancer.bat`. Le premier lancement installe PySide6 et demande Internet.

Pour obtenir un programme autonome, lance `creer_exe.bat` : il crée `dist\RecupCle.exe`.

## Quelle analyse choisir ?

- **Mes fichiers ont disparu ou sont cachés** : fichiers `.CHK` d'un dossier `FOUND.000`, fichiers masqués ou rangés dans des dossiers aux noms invisibles.
- **J'ai supprimé des fichiers ou formaté** : lit toute la clé. Windows demande les droits administrateur.
- **Windows demande de formater, ou mes fichiers ne s'ouvrent plus** : Windows demande de formater le disque. Relit directement les dossiers FAT, exFAT ou NTFS,
  avec les noms. Si les contenus ne correspondent plus aux noms (mémoire défaillante), les cherche sur tout le disque.

## Clé lente ou qui se déconnecte

Utilise « Créer une image d'abord… » : toute la clé est copiée dans un fichier `.img` sur le PC (il faut autant de
place libre que la taille de la clé), puis l'analyse se fait sur cette copie. Les zones saines sont copiées en premier,
les zones illisibles sont réessayées à la fin. Windows demande les droits administrateur.

## Disque RAW

1. **Ne formate pas le disque**, même si Windows le propose. Si le disque est lent ou se déconnecte, crée d'abord une image.
2. Choisis « Windows demande de formater, ou mes fichiers ne s'ouvrent plus » et récupère tes fichiers sur le PC.
3. Si l'application propose « Réparer le disque… », elle peut remettre le secteur de démarrage à partir de sa copie de
   secours (FAT32, exFAT, NTFS). Les secteurs d'origine sont d'abord gardés sur le PC.

Si le bouton n'apparaît pas, les dégâts sont ailleurs : récupère les fichiers, puis formate le disque.
Non pris en charge : fichiers compressés ou chiffrés par NTFS, disques BitLocker verrouillés, disques sans lettre dans Windows.

## Ce qui est possible

| Situation | Contenu | Noms et dossiers |
|---|---|---|
| Fichiers `.CHK` d'une clé FAT32 | Oui | Oui, sauf les dossiers principaux |
| Fichier supprimé, clé FAT32 | Oui, s'il n'a pas été écrasé | Oui le plus souvent |
| Formatage rapide d'une clé FAT32 | Oui, s'il n'a pas été écrasé | Oui dans les sous-dossiers |
| Clé NTFS | Types reconnus seulement | Souvent, si la table des fichiers les garde |
| Clé exFAT | Types reconnus seulement | Non |
| Formatage complet | Non | Non |

Types reconnus sans leur nom : Word, Excel, PowerPoint, LibreOffice, PDF, ZIP, 7z, JPG, PNG, GIF, WebP, MP4, MOV, AVI, WAV, MP3.
Un fichier supprimé au nom très court (8 lettres au plus) peut perdre sa première lettre : `_ote.txt` pour `note.txt`.
Un fichier enregistré en plusieurs morceaux peut être abîmé après une suppression ou un formatage.
Sur une clé exFAT ou NTFS, les fichiers encore présents apparaissent aussi dans les résultats.

L'application signale les programmes suspects, mais ne remplace pas un antivirus.

## Fichiers

- `moteur.py` : analyse, copie et contrôle, sans interface.
- `systemes.py` : lecture directe de FAT, exFAT et NTFS pour les disques RAW.
- `reparation.py` : réparation du secteur de démarrage, seul fichier qui écrit sur le disque.
- `lecteurs.py` : liste des disques et droits administrateur.
- `main.py` : interface.
- `tests/` : tests sur de fausses clés (`python -m unittest discover -s tests`).
