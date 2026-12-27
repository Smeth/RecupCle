# RécupClé

Récupère les fichiers d'une clé USB sans rien écrire dessus.

## Démarrer

1. Installe Python 3.10 ou plus récent (python.org, case « Add Python to PATH »).
2. Décompresse tout le dossier sur le PC, pas sur la clé à récupérer.
3. Double-clique sur `lancer.bat`. Le premier lancement installe PySide6 et demande Internet.

Pour obtenir un programme autonome, lance `creer_exe.bat` : il crée `dist\RecupCle.exe`.

## Quelle analyse choisir ?

- **Clé vide ou fichiers cachés** : fichiers `.CHK` d'un dossier `FOUND.000`, fichiers masqués ou rangés dans des dossiers aux noms invisibles.
- **Fichiers supprimés ou clé formatée** : lit toute la clé. Windows demande les droits administrateur.

## Ce qui est possible

| Situation | Contenu | Noms et dossiers |
|---|---|---|
| Fichiers `.CHK` d'une clé FAT32 | Oui | Oui, sauf les dossiers principaux |
| Fichier supprimé, clé FAT32 | Oui, s'il n'a pas été écrasé | Oui le plus souvent |
| Formatage rapide d'une clé FAT32 | Oui, s'il n'a pas été écrasé | Oui dans les sous-dossiers |
| Clé exFAT ou NTFS | Types reconnus seulement | Non |
| Formatage complet | Non | Non |

Types reconnus sans leur nom : Word, Excel, PowerPoint, LibreOffice, PDF, ZIP, 7z, JPG, PNG, GIF, WebP, MP4, MOV, AVI, WAV, MP3.
Un fichier supprimé au nom très court (8 lettres au plus) peut perdre sa première lettre : `_ote.txt` pour `note.txt`.
Un fichier enregistré en plusieurs morceaux peut être abîmé après une suppression ou un formatage.
Sur une clé exFAT ou NTFS, les fichiers encore présents apparaissent aussi dans les résultats.

L'application signale les programmes suspects, mais ne remplace pas un antivirus.

## Fichiers

- `moteur.py` : analyse, copie et contrôle, sans interface.
- `lecteurs.py` : liste des disques et droits administrateur.
- `main.py` : interface.
- `tests/` : tests sur de fausses clés (`python -m unittest discover -s tests`).
