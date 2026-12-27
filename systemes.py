"""Lecture directe de FAT, exFAT et NTFS quand Windows n'y arrive plus (disque « RAW »).

Aucune fonction de ce fichier n'écrit sur la source : la réparation est dans reparation.py.
"""
from __future__ import annotations

import array
import datetime
import struct
import sys
from dataclasses import dataclass

import moteur
from moteur import ABIME, NON_LU, PROBABLE, Annule, Element

TAILLES_SECTEUR = (512, 1024, 2048, 4096)
ERREURS = (ValueError, struct.error, IndexError, OverflowError)
PIEGES = ("lnk", "vbs", "js", "scr", "pif")


@dataclass
class Diagnostic:
    systeme: str                # "FAT32", "exFAT", "NTFS"… ; vide si rien n'a été reconnu
    message: str
    reparation: tuple = ()      # ((position, octets à écrire), …) ; vide si rien à réparer ici


def _borner(morceaux, taille, valide=None):
    """Limite les morceaux (position ou None pour des zéros, longueur) à la taille du fichier."""
    valide, res, fait = taille if valide is None else valide, [], 0
    for p, n in morceaux:
        n = min(n, taille - fait)
        if n <= 0:
            break
        k = n if p is None else min(n, max(0, valide - fait))
        if k:
            res.append((p, k))
        if n > k:                                # réservé mais jamais écrit : vaut zéro
            res.append((None, n - k))
        fait += n
    return tuple(res), fait


class _Grappes:
    """Partie commune à FAT et exFAT : suit la table d'allocation."""

    def position(self, c):
        return self.donnees + (c - 2) * self.g

    def morceaux(self, c, taille, contigu=False):
        """Suite de grappes d'un fichier. Si la table est effacée, on suppose le fichier d'un seul tenant."""
        nb, res, vus = -(-taille // self.g), [], 0
        while vus < nb and 2 <= c < self.nb + 2:
            p = self.position(c)
            if res and res[-1][0] + res[-1][1] == p:
                res[-1][1] += self.g
            else:
                res.append([p, self.g])
            vus += 1
            v = None if contigu else self.fat[c] if c < len(self.fat) else 0
            c = c + 1 if contigu or not v else v & self.masque
        return res

    def fichiers(self, prog, annule):
        """Parcourt les dossiers à partir de la racine : (parties du chemin, taille, date, source, état)."""
        pile, vus, n = [((), self.racine)], set(), 0
        while pile:
            parties, contenu = pile.pop()
            if annule():
                raise Annule
            for nom, dossier, c, taille, date, contigu, valide in self.entrees(contenu):
                chemin = parties + (nom,)
                if dossier:
                    if c >= 2 and c not in vus and nom.lower() not in moteur.IGNORES:
                        vus.add(c)
                        pile.append((chemin, self.dossier(c, taille, contigu)))
                    continue
                n += 1
                if n % 200 == 0:
                    prog(None, f"Lecture des dossiers ({n} fichiers trouvés)")
                m, fait = _borner(self.morceaux(c, taille, contigu), taille, valide)
                yield chemin, taille, date, ("morceaux", m), PROBABLE if fait == taille else ABIME


class VolumeFat(_Grappes):
    def __init__(self, l, pos=0):
        f = self.f = moteur.Fat(l, pos)
        if not f.racine or (f.racine[0] and not moteur._ressemble_dossier(f.racine)):
            raise ValueError
        self.l, self.g, self.nb, self.donnees, self.fat, self.racine = l, f.g, f.nb, f.donnees, f.fat, f.racine
        self.masque = 0x0FFFFFFF if f.f32 else 0xFFFF
        self.nom, self.secteur, self.taille = "FAT32" if f.f32 else "FAT16", f.secteur, f.total
        self.sain = f.boot[0] in (0xEB, 0xE9)
        self.fiable = f.fat[0] & 0xFF >= 0xF0

    def dossier(self, c, _taille, _contigu):
        return self.f.chaine(c)

    def entrees(self, d):
        for e in moteur.lire_entrees(d):
            if not e.supprime:
                yield e.nom, e.dossier, e.grappe, e.taille, e.date, False, None

    def secours(self, pos):
        s = self.secteur
        res = [(0, self.l.lire(pos, s))]
        info = self.l.lire(pos + s, s)           # secteur d'information, seulement s'il est abîmé lui aussi
        if self.l.lire(s, 4) != b"RRaA" and info[:4] == b"RRaA":
            res.append((s, info))
        return tuple(res)


class VolumeExfat(_Grappes):
    nom, masque, fiable = "exFAT", 0xFFFFFFFF, True

    def __init__(self, l, pos=0):
        b = l.lire(pos, 512)
        if b[3:11] != b"EXFAT   " or b[510:512] != b"\x55\xaa":
            raise ValueError
        total, fat, nfat, tas, self.nb, racine = struct.unpack("<QIIIII", b[72:100])
        if not 9 <= b[108] <= 12 or b[108] + b[109] > 25:
            raise ValueError
        s = self.secteur = 1 << b[108]
        self.l, self.g, self.donnees, self.taille = l, s << b[109], tas * s, total * s
        self.sain = self._somme_ok(pos)
        brut = l.lire(fat * s, min(nfat * s, (self.nb + 2) * 4))
        self.fat = array.array("I", brut[:len(brut) // 4 * 4])
        if sys.byteorder == "big":
            self.fat.byteswap()
        self.racine = self.dossier(racine, None, False)
        if not any(self.racine[p] in (0x81, 0x82) for p in range(0, min(len(self.racine), self.g), 32)):
            raise ValueError                     # la racine contient toujours la carte des grappes

    def _somme_ok(self, pos):
        s, somme = self.secteur, 0
        d = self.l.lire(pos, 12 * s)
        for i, x in enumerate(d[:11 * s]):
            if i not in (106, 107, 112):
                somme = ((somme & 1) << 31 | somme >> 1) + x & 0xFFFFFFFF
        return d[11 * s:] == struct.pack("<I", somme) * (s // 4)

    def dossier(self, c, taille, contigu):
        if taille is None or not contigu:
            res, vus = [], set()
            while 2 <= c < self.nb + 2 and c not in vus and len(vus) * self.g < 1 << 28:
                vus.add(c)
                res.append(self.l.lire(self.position(c), self.g))
                c = self.fat[c] if c < len(self.fat) else 0
            return b"".join(res)
        return self.l.lire(self.position(c), min(taille, 1 << 28))

    def entrees(self, d):
        p = 0
        while p + 32 <= len(d) and d[p]:
            e, n = d[p:p + 32], d[p + 1]
            if e[0] != 0x85 or n < 2 or d[p + 32:p + 33] != b"\xc0":
                p += 32
                continue
            x = d[p + 32:p + 64]
            noms = b"".join(d[q + 2:q + 32] for q in range(p + 64, p + 32 * (n + 1), 32) if d[q:q + 1] == b"\xc1")
            nom = noms[:x[3] * 2].decode("utf-16le", "replace")
            valide, _, c, taille = struct.unpack("<QIIQ", x[8:32])
            p += 32 * (n + 1)
            if nom:
                yield nom, bool(e[4] & 0x10), c, taille, self._date(e), bool(x[1] & 2), valide

    @staticmethod
    def _date(e):
        t, d = struct.unpack("<HH", e[12:16])
        try:
            j = datetime.datetime(1980 + (d >> 9), d >> 5 & 15, d & 31, t >> 11, t >> 5 & 63, min((t & 31) * 2, 59))
            if e[23] & 0x80:                     # décalage horaire, par quarts d'heure
                q = (e[23] & 0x7F) - (128 if e[23] & 0x40 else 0)
                j = j.replace(tzinfo=datetime.timezone(datetime.timedelta(minutes=15 * q)))
            return j.timestamp()
        except (ValueError, OSError, OverflowError):
            return None

    def secours(self, pos):
        return ((0, self.l.lire(pos, 12 * self.secteur)),)


class VolumeNtfs:
    nom, sain, fiable = "NTFS", True, True

    def __init__(self, l, pos=0):
        b = l.lire(pos, 512)
        if b[3:11] != b"NTFS    " or b[510:512] != b"\x55\xaa":
            raise ValueError
        self.l, self.secteur = l, struct.unpack("<H", b[11:13])[0]
        if self.secteur not in TAILLES_SECTEUR or not b[13]:
            raise ValueError
        self.g = self.secteur * (b[13] if b[13] <= 128 else 1 << 256 - b[13])
        total, mft, miroir = struct.unpack("<QQQ", b[40:64])
        self.taille = (total + 1) * self.secteur
        r = b[64]
        self.r = r * self.g if r < 128 else 1 << 256 - r
        if not 512 <= self.r <= 65536:
            raise ValueError
        for c in (mft, miroir):
            e = self._fiche(l.lire(c * self.g, self.r))
            if e and any(n[2] == "$MFT" for n in e["noms"]) and e["donnees"]:
                break
        else:
            raise ValueError
        # La table des fichiers peut elle-même être décrite sur plusieurs fiches.
        parts = {d[0]: d for d in e["donnees"]}
        while True:
            self.mft, self.mft_taille = self._assembler(list(parts.values()))[:2]
            avant = len(parts)
            for _, x in self._fiches(limite=4096):
                if x["base"] == 0 and x["suite"]:
                    parts.update({d[0]: d for d in x["donnees"]})
            if len(parts) == avant:
                break

    def _fiche(self, d):
        """Décode une fiche de la table des fichiers ; None si elle est vide ou abîmée."""
        if len(d) < 512 or d[:4] != b"FILE":
            return None
        d = bytearray(d)
        a, n = struct.unpack("<HH", d[4:8])
        if n < 2 or a + 2 * n > len(d):
            return None
        pas = len(d) // (n - 1)
        for i in range(1, n):                    # les 2 derniers octets de chaque secteur sont rangés à part
            q = i * pas - 2
            if d[q:q + 2] != d[a:a + 2]:
                return None
            d[q:q + 2] = d[a + 2 * i:a + 2 * i + 2]
        seq, _, p, drap = struct.unpack("<HHHH", d[16:24])
        ref = struct.unpack("<Q", d[32:40])[0]
        e = {"seq": seq, "utilise": bool(drap & 1), "dossier": bool(drap & 2), "base": ref & (1 << 48) - 1,
             "suite": ref != 0, "noms": [], "date": None, "donnees": [], "resident": None, "special": 0}
        while p + 24 <= len(d):
            t, n = struct.unpack("<II", d[p:p + 8])
            if t == 0xFFFFFFFF or n < 24 or p + n > len(d):
                break
            x = bytes(d[p:p + n])
            if not x[8]:
                lg, o = struct.unpack("<IH", x[16:22])
                v = x[o:o + lg]
                if t == 0x10 and len(v) >= 16:
                    e["date"] = struct.unpack("<Q", v[8:16])[0] / 1e7 - 11644473600
                elif t == 0x30 and len(v) >= 66:
                    parent = struct.unpack("<Q", v[:8])[0]
                    e["noms"].append((parent & (1 << 48) - 1, parent >> 48,
                                      v[66:66 + 2 * v[64]].decode("utf-16le", "replace"), v[65]))
                elif t == 0x80 and not x[9]:
                    e["resident"] = v
                elif t == 0xC0 and len(v) >= 4:
                    e["special"] = struct.unpack("<I", v[:4])[0]
            elif t == 0x80 and not x[9] and n >= 64:
                vcn, _, o = struct.unpack("<QQH", x[16:34])
                taille, valide = struct.unpack("<QQ", x[48:64])
                e["donnees"].append((vcn, self._suites(x[o:]), taille, valide, struct.unpack("<H", x[12:14])[0]))
            p += n
        return e

    def _suites(self, b):
        res, i, lcn = [], 0, 0
        while i < len(b) and b[i]:
            n, o = b[i] & 15, b[i] >> 4
            lg = int.from_bytes(b[i + 1:i + 1 + n], "little")
            if o:
                lcn += int.from_bytes(b[i + 1 + n:i + 1 + n + o], "little", signed=True)
            res.append((lcn * self.g if o else None, lg * self.g))
            i += 1 + n + o
        return res

    def _assembler(self, donnees):
        """Met bout à bout les parties d'un fichier : (morceaux, taille, drapeaux, complet)."""
        donnees = sorted(donnees, key=lambda d: d[0])
        if not donnees or donnees[0][0]:
            return (), 0, 0, False               # le début du fichier manque
        _, _, taille, valide, drap = donnees[0]
        suite, vcn = [], 0
        for v, s, *_ in donnees:
            if v != vcn:
                break
            suite += s
            vcn += sum(n for _, n in s) // self.g
        m, fait = _borner(suite, taille, valide)
        return m, taille, drap, fait == taille

    def _fiches(self, limite=None):
        i = 0
        for p, n in self.mft:
            for q in range(0, n, 1 << 20):
                d = self.l.lire(p + q, min(1 << 20, n - q)) if p is not None else b""
                for k in range(0, min(1 << 20, n - q), self.r):
                    if limite and i >= limite:
                        return
                    e = self._fiche(d[k:k + self.r])
                    if e:
                        yield i, e
                    i += 1

    def fichiers(self, prog, annule):
        return (x for utilise, *x in self.toutes(prog, annule) if utilise)

    def toutes(self, prog, annule, supprimes=False):
        """Comme « fichiers », précédé de True (présent) ou False (supprimé, seulement si demandé)."""
        nb, fiches, suites, dossiers = max(1, self.mft_taille // self.r), {}, {}, {}
        for n, (i, e) in enumerate(self._fiches()):
            if n % 500 == 0:
                if annule():
                    raise Annule
                prog(min(1, i / nb), f"Lecture de la table des fichiers ({i}/{nb})")
            if not e["utilise"] and not supprimes:
                continue
            if e["suite"]:
                s = suites.setdefault(e["base"], {"donnees": [], "noms": [], "resident": None})
                s["donnees"] += e["donnees"]
                s["noms"] += e["noms"]
                s["resident"] = e["resident"] if s["resident"] is None else s["resident"]
            elif e["dossier"]:
                dossiers[i] = e
            elif i >= 16:                        # 0 à 15 : fichiers internes de NTFS
                fiches[i] = e

        def nom(i, e):                           # le nom court « PROGRA~1 » (type 2) seulement à défaut
            return min(e["noms"] + suites.get(i, {"noms": []})["noms"], key=lambda n: n[3] == 2, default=None)

        chemins, perdus = {5: ()}, [0]

        def dossier(i, seq):
            pile = []
            while i not in chemins:
                d = dossiers.get(i)
                # la suppression d'un dossier ajoute 1 à son numéro d'ordre
                x = nom(i, d) if d and (not seq or d["seq"] - (not d["utilise"]) == seq) else None
                if not x or i in (p for p, _ in pile):
                    perdus[0] += 1
                    base = (f"Dossier {perdus[0]} (nom perdu)",)
                    if d and not x:              # numéro réutilisé par un autre dossier
                        break
                    chemins[i] = base
                    break
                pile.append((i, x[2]))
                i, seq = x[0], x[1]
            else:
                base = chemins[i]
            for i, x in reversed(pile):
                base = chemins[i] = base + (x,)
            return base

        for i, e in fiches.items():
            x = nom(i, e)
            s = suites.get(i, {"donnees": [], "resident": None})
            if e["resident"] is None:
                e["resident"] = s["resident"]
            parts = e["donnees"] + s["donnees"]
            chemin = (dossier(x[0], x[1]) if x else ("Fichiers sans nom",)) + (x[2] if x else f"fichier_{i}",)
            if chemin[0] == "$Extend" or any(c.lower() in moteur.IGNORES for c in chemin[:-1]):
                continue
            if parts:
                m, taille, drap, complet = self._assembler(parts)
                source, etat = ("morceaux", m), PROBABLE if complet else ABIME
                raison = "fichier chiffré par Windows (EFS)" if drap & 0x4000 else \
                         "fichier compressé par NTFS" if drap & 1 else ""
            else:
                m = e["resident"] or b""
                taille, source, etat, raison = len(m), ("octets", m), PROBABLE, ""
            if e["special"] == 0x80000017:
                raison = "fichier compressé par Windows"
            elif e["special"] & 0xFFFF0FFF == 0x9000001A:
                raison = "fichier resté en ligne (OneDrive)" if not parts or not any(p for p, _ in m) else raison
            elif e["special"] in (0xA000000C, 0xA0000003):
                continue                         # simple lien vers un autre fichier
            if raison:
                source, etat = ("impossible", raison), NON_LU
            yield e["utilise"], chemin, taille, e["date"], source, etat

    def secours(self, pos):
        return ((0, self.l.lire(pos, self.secteur)),)


def _essayer(classe, l, pos):
    try:
        return classe(l, pos)
    except ERREURS:
        return None


def diagnostiquer(l):
    """(volume lisible ou None, Diagnostic). Essaie la structure principale puis ses copies de secours."""
    principal = next((v for c in (VolumeFat, VolumeExfat, VolumeNtfs) if (v := _essayer(c, l, 0))), None)
    if principal and principal.sain:
        return principal, Diagnostic(principal.nom, f"Le début du disque ({principal.nom}) est en bon état. Si Windows "
                                     "demande de le formater, le problème est ailleurs : récupère tes fichiers.")
    copies = []
    for classe, place in ((VolumeFat, lambda s: 6 * s), (VolumeExfat, lambda s: 12 * s),
                          (VolumeNtfs, lambda s: l.taille - s)):
        for s in TAILLES_SECTEUR:
            v = _essayer(classe, l, place(s))
            if v and v.secteur == s and v.sain and v.nom != "FAT16":
                copies.append((v, place(s)))
                break
    if copies:
        v, pos = copies[0]
        # Deux copies de formats différents : l'une date d'un ancien formatage, on ne réécrit rien.
        sur = len(copies) == 1 and v.fiable and v.taille <= l.taille and (not principal or principal.nom == v.nom)
        if sur:
            return v, Diagnostic(v.nom, f"Le secteur de démarrage ({v.nom}) est abîmé, mais sa copie de secours est "
                                 "intacte. Récupère d'abord tes fichiers, puis répare le disque.", v.secours(pos))
        v = principal or next((c for c, _ in copies if next(c.fichiers(moteur._rien, lambda: False), None)), v)
        return v, Diagnostic(v.nom, f"Le début du disque ({v.nom}) est abîmé et ne peut pas être réparé sans "
                                          "risque. Récupère tes fichiers, puis formate le disque.")
    if principal:
        return principal, Diagnostic(principal.nom, f"Le début du disque ({principal.nom}) est abîmé, sans copie de secours. "
                                     "Récupère tes fichiers, puis formate le disque.")
    if l.lire(0, 512)[3:11] == b"-FVE-FS-":
        return None, Diagnostic("", "Ce disque est chiffré par BitLocker. Déverrouille-le dans Windows avec son mot de passe "
                                "ou sa clé de récupération, puis recommence.")
    return None, Diagnostic("", "Aucun format connu n'a été retrouvé, même dans les copies de secours. Essaie l'analyse "
                            "« J'ai supprimé des fichiers ou formaté ».")


def _mauvais_contenu(l, e) -> bool:
    """Le début du fichier est-il d'un autre type que son nom ? Faux si on ne sait pas le dire."""
    f = moteur.famille(e.ext)
    if not f or not e.taille or e.source[0] == "impossible":
        return False
    reel = moteur.signature(moteur.lire_source(l, e.source, 0, 16))
    return reel != f and {reel, f} not in ({"jpg", "png"}, {"doc", "zip"})


def _debut(e):
    """Position sur le disque d'un fichier d'un seul tenant, sinon None."""
    genre, v = e.source
    return v if genre == "brut" else v[0][0] if genre == "morceaux" and len(v) == 1 else None


def nommer(l, v, elements, prog=moteur._rien, annule=lambda: False):
    """Rend leur nom aux fichiers reconnus à leur contenu, d'après la table NTFS (fichiers supprimés compris).

    Un nom est rendu si l'emplacement et la taille concordent, ou si cette taille exacte est unique des deux côtés.
    """
    if not isinstance(v, VolumeNtfs):
        return elements
    places, tailles = {}, {}
    for utilise, chemin, taille, date, source, _ in v.toutes(prog, annule, True):
        if source[0] != "morceaux" or not taille:
            continue
        fiche = (utilise, chemin, taille, date)
        tailles.setdefault(taille, []).append(fiche)
        if len(source[1]) == 1:
            places.setdefault(source[1][0][0], []).append(fiche)
    anonymes = [e for e in elements if e.chemin.startswith("Fichiers sans nom/")]
    nb = {}
    for e in anonymes:
        nb[e.taille] = nb.get(e.taille, 0) + 1

    def meme_type(e, fiche):
        x = moteur.extension(fiche[1][-1])
        return x == e.ext or moteur.famille(x) == moteur.famille(e.ext) is not None

    for e in anonymes:
        ole = moteur.famille(e.ext) == "doc"     # taille connue à quelques secteurs près
        ici = [f for f in places.get(e.source[1], ()) if meme_type(e, f)
               and (f[2] == e.taille or ole and 0 <= f[2] - e.taille < 8192)]
        if not ici and not ole and e.taille > 4096 and nb[e.taille] == 1:
            ici = [f for f in tailles.get(e.taille, ()) if meme_type(e, f)]
            if len({f[1][-1].lower() for f in ici}) != 1:
                continue
        if not ici:
            continue
        utilise, chemin, e.taille, e.date = max(ici, key=lambda f: f[0])
        e.chemin = moteur.chemin_propre(chemin)
        e.origine = "Présent (NTFS)" if utilise else "Fichier supprimé"
        e.suspect = moteur.est_programme(chemin[-1], b"")
    return elements


def analyse_complete(l, prog=moteur._rien, annule=lambda: False):
    """Analyse secteur par secteur, avec les noms encore connus de NTFS."""
    return nommer(l, diagnostiquer(l)[0], moteur.analyse_profonde(l, prog, annule), prog, annule)


def explorer(l, prog=moteur._rien, annule=lambda: False):
    """Liste les fichiers présents, avec noms et dossiers : (éléments, Diagnostic)."""
    prog(None, "Examen du disque")
    v, diag = diagnostiquer(l)
    res = []
    for parties, taille, date, source, etat in v.fichiers(prog, annule) if v else ():
        nom = parties[-1]
        if moteur.inutile(nom):
            continue
        ext = moteur.extension(nom)
        suspect = nom.lower() == "autorun.inf" or (len(parties) == 1 and ext in PIEGES)
        res.append(Element(moteur.chemin_propre(parties) or "Fichier sans nom", taille, etat, f"Présent ({v.nom})",
                           source, date, suspect))
    verifiables = [e for e in res if e.taille and moteur.famille(e.ext) and e.source[0] != "impossible"][:2000]
    faux = []
    for i, e in enumerate(verifiables):
        if i % 50 == 0:
            if annule():
                raise Annule
            prog(None, f"Contrôle des contenus ({i}/{len(verifiables)})")
        if _mauvais_contenu(l, e):
            e.etat = ABIME
            faux.append(e)
    if len(faux) >= 3 and len(faux) * 10 >= len(verifiables):
        # Les noms sont là mais les contenus sont ailleurs : on cherche aussi les fichiers à leur contenu.
        bons = {_debut(e) for e in res if e.etat != ABIME} - {None}
        noms = {e.chemin.lower(): e for e in faux}
        for e in nommer(l, v, moteur.analyse_profonde(l, prog, annule), prog, annule):
            if e.source[1] in bons:
                continue                         # déjà dans la liste, à sa place
            ancien = noms.get(e.chemin.lower())
            if ancien and ancien.taille == e.taille and ancien in res:
                res.remove(ancien)               # le vrai contenu remplace le faux
            elif not e.chemin.startswith("Fichiers sans nom/"):
                e.chemin = "Fichiers supprimés/" + e.chemin
            res.append(e)
        diag = Diagnostic(diag.systeme, f"{len(faux)} fichiers ont un nom, mais leur contenu ne correspond pas : la mémoire "
                          "de ce disque est défaillante. Ne lance ni réparation de Windows ni formatage. Récupère ce qui "
                          "est bon, puis n'utilise plus ce disque.")
    prog(1, "Analyse terminée")
    return res, diag
