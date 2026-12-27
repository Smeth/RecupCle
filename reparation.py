"""Réparation du secteur de démarrage d'un disque « RAW ».

C'est le seul fichier du projet qui écrit sur le disque de l'utilisateur, et seulement les quelques
secteurs de démarrage, recopiés depuis la copie de secours présente sur ce même disque.
"""
import os
import time

import moteur
import systemes
from moteur import ErreurRecup


class EcrivainVolume(moteur.LecteurVolume):
    """Volume Windows verrouillé : aucun autre programme ne peut s'en servir pendant la réparation."""
    ACCES = 0xC0000000                           # lecture et écriture

    def __init__(self, lettre):
        if lettre[:1].upper() == os.environ.get("SystemDrive", "C:")[:1].upper():
            raise ErreurRecup("Le disque de Windows ne peut pas être réparé ici.")
        super().__init__(lettre)
        c, w = self._c, self._w
        self._k.WriteFile.argtypes = [w.HANDLE, w.LPVOID, w.DWORD, c.POINTER(w.DWORD), w.LPVOID]
        self._k.WriteFile.restype = w.BOOL
        self._k.FlushFileBuffers.argtypes = [w.HANDLE]
        FSCTL_LOCK_VOLUME, FSCTL_DISMOUNT_VOLUME = 0x90018, 0x90020
        for essai in range(5):
            if self._commande(FSCTL_LOCK_VOLUME):
                break
            time.sleep(.4)
        else:
            self.fermer()
            raise ErreurRecup("Un autre programme utilise ce disque. Ferme l'Explorateur et les autres fenêtres "
                              "ouvertes sur ce disque, puis réessaie. Rien n'a été modifié.")
        if not self._commande(FSCTL_DISMOUNT_VOLUME):
            self.fermer()
            raise ErreurRecup("Windows refuse de libérer ce disque. Rien n'a été modifié.")

    def _commande(self, code):
        lu = self._w.DWORD(0)
        return self._k.DeviceIoControl(self._h, code, None, 0, None, 0, self._c.byref(lu), None)

    def ecrire(self, pos, d):
        n = self._w.DWORD(0)
        if not self._k.SetFilePointerEx(self._h, pos, None, 0) or \
           not self._k.WriteFile(self._h, d, len(d), self._c.byref(n), None) or n.value != len(d) or \
           not self._k.FlushFileBuffers(self._h):
            raise OSError(self._c.get_last_error(), "écriture impossible")
        self._cache.clear()


def reparer(e, attendu, sauvegarde: str) -> str:
    """Applique la réparation prévue par le diagnostic, la contrôle, et annule tout en cas de problème.

    e : EcrivainVolume (ou équivalent avec « ecrire ») ; attendu : Diagnostic montré à l'utilisateur ;
    sauvegarde : fichier du PC où garder les secteurs d'origine. Renvoie le format retrouvé.
    """
    _, diag = systemes.diagnostiquer(e)
    if not attendu.reparation or diag.reparation != attendu.reparation:
        raise ErreurRecup("Le disque a changé depuis l'analyse. Rien n'a été modifié : relance l'analyse.")
    anciens = [(p, e.lire(p, len(d))) for p, d in diag.reparation]
    if e.illisibles or any(len(a) != len(d) for (_, a), (_, d) in zip(anciens, diag.reparation)):
        raise ErreurRecup("Le début du disque ne se lit plus : le disque est en panne et une réparation risquerait "
                          "de l'aggraver. Rien n'a été modifié.")
    os.makedirs(os.path.dirname(os.path.abspath(sauvegarde)), exist_ok=True)
    with open(sauvegarde, "xb") as f:            # les secteurs réparés se suivent depuis le début du disque
        for p, a in anciens:
            f.seek(p)
            f.write(a)
        f.flush()
        os.fsync(f.fileno())
    try:
        for p, d in diag.reparation:
            e.ecrire(p, d)
        relus = all(e.lire(p, len(d)) == d for p, d in diag.reparation)
        volume, apres = systemes.diagnostiquer(e)
        if not relus or not volume or not volume.sain or apres.reparation or apres.systeme != diag.systeme:
            raise OSError(0, "le contrôle après écriture a échoué")
    except (OSError, ErreurRecup) as err:
        try:
            for p, a in anciens:
                e.ecrire(p, a)
            suite = "Le disque a été remis dans son état d'origine."
        except (OSError, ErreurRecup):
            suite = f"Le disque n'a pas pu être remis dans son état d'origine. Les secteurs sont gardés dans :\n{sauvegarde}"
        raise ErreurRecup(f"La réparation a échoué. {suite}") from err
    return diag.systeme
