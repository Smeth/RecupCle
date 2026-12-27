"""Moteur de récupération : aucune fonction de ce fichier n'écrit sur la source."""
from __future__ import annotations

import array
import bisect
import collections
import csv
import datetime
import errno
import math
import os
import re
import shutil
import struct
import sys
import zipfile
from dataclasses import dataclass

SECTEUR = 512
INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad]")
INTERDIT = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVES = {"con", "prn", "aux", "nul", *(f"{p}{n}" for p in ("com", "lpt") for n in range(1, 10))}
PROGRAMMES = {"exe", "scr", "com", "pif", "bat", "cmd", "vbs", "vbe", "js", "jse", "wsf", "wsh",
              "hta", "lnk", "msi", "dll", "ps1", "cpl", "jar"}
ZIPS = {"docx", "xlsx", "pptx", "docm", "xlsm", "pptm", "dotx", "xltx", "potx", "ppsx",
        "odt", "ods", "odp", "odg", "zip", "epub", "apk", "jar"}
OLES = {"doc", "xls", "ppt", "dot", "xlt", "pot", "pps", "msg", "pub", "msi"}
VIDEOS = {"mp4", "m4a", "m4v", "mov", "3gp"}
BON, PROBABLE, ABIME, ECRASE, NON_LU = "Bon", "Non vérifié", "Abîmé", "Écrasé", "Non lisible"


class Annule(Exception):
    """L'utilisateur a annulé l'opération."""


class ErreurRecup(Exception):
    """Erreur dont le message peut être montré tel quel."""


@dataclass
class Element:
    chemin: str                 # chemin relatif, séparateur « / »
    taille: int
    etat: str
    origine: str
    source: tuple               # ("fichier", chemin), ("brut", position) ou voir lire_source
    date: float | None = None
    suspect: bool = False

    @property
    def ext(self) -> str:
        return extension(self.chemin)

    @property
    def coche(self) -> bool:
        return not self.suspect and self.etat in (BON, PROBABLE)


def extension(nom: str) -> str:
    base = nom.rsplit("/", 1)[-1]
    return base.rsplit(".", 1)[-1].lower() if "." in base else ""


def propre(nom: str) -> str:
    """Nom utilisable sous Windows ; vide si le nom est entièrement invisible."""
    n = INTERDIT.sub("_", INVISIBLE.sub("", nom)).strip().rstrip(".")
    return "_" + n if n.split(".")[0].lower() in RESERVES else n


def chemin_propre(parties) -> str:
    cache, res = "Contenu des dossiers invisibles", []
    for p in parties:
        n = propre(p)
        if n:
            res.append(n)
        elif not res or res[-1] != cache:
            res.append(cache)
    return "/".join(res)


def _rien(*_):
    return None


# --------------------------------------------------------------------------
# Lecture (toujours en lecture seule)
# --------------------------------------------------------------------------
class Lecteur:
    """Lecture par blocs alignés, avec cache. Les secteurs illisibles valent zéro."""
    BLOC = 1 << 18

    def __init__(self, taille: int):
        self.taille = taille
        self.illisibles = 0
        self._cache: collections.OrderedDict[int, bytes] = collections.OrderedDict()

    def _lire(self, pos: int, n: int) -> bytes:
        raise NotImplementedError

    def bloc(self, pos: int, n: int) -> bytes:
        """Lecture directe ; pos est un multiple de 512."""
        n = min(n, self.taille - pos)
        if n <= 0:
            return b""
        try:
            d = self._lire(pos, n)
            if len(d) == n:
                return d
        except OSError:
            pass
        if n <= SECTEUR:
            self.illisibles += 1
            return bytes(n)
        moitie = max(SECTEUR, (n // 2 + SECTEUR - 1) // SECTEUR * SECTEUR)
        return self.bloc(pos, moitie) + self.bloc(pos + moitie, n - moitie)

    def lire(self, pos: int, n: int) -> bytes:
        if pos < 0 or pos >= self.taille or n <= 0:
            return b""
        n = min(n, self.taille - pos)
        res, fin = [], pos + n
        while pos < fin:
            k = pos // self.BLOC
            d = self._cache.get(k)
            if d is None:
                d = self._cache[k] = self.bloc(k * self.BLOC, self.BLOC)
                if len(self._cache) > 48:
                    self._cache.popitem(last=False)
            else:
                self._cache.move_to_end(k)
            a = pos - k * self.BLOC
            m = d[a:a + fin - pos]
            if not m:
                break
            res.append(m)
            pos += len(m)
        return b"".join(res)

    def fermer(self):
        pass


class LecteurFichier(Lecteur):
    def __init__(self, chemin: str):
        self._f = open(chemin, "rb")
        super().__init__(os.fstat(self._f.fileno()).st_size)

    def _lire(self, pos, n):
        self._f.seek(pos)
        return self._f.read(n)

    def fermer(self):
        self._f.close()


class LecteurVolume(Lecteur):
    """Volume Windows (« E: ») ouvert avec le seul droit de lecture."""
    ACCES = 0x80000000                           # GENERIC_READ

    def __init__(self, lettre: str):
        import ctypes
        from ctypes import wintypes as w
        self._c, self._w = ctypes, w
        k = self._k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
        k.CreateFileW.restype = w.HANDLE
        k.ReadFile.argtypes = [w.HANDLE, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID]
        k.ReadFile.restype = w.BOOL
        k.SetFilePointerEx.argtypes = [w.HANDLE, ctypes.c_longlong, w.LPVOID, w.DWORD]
        k.SetFilePointerEx.restype = w.BOOL
        k.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, w.LPVOID, w.DWORD, w.LPVOID, w.DWORD,
                                      ctypes.POINTER(w.DWORD), w.LPVOID]
        k.DeviceIoControl.restype = w.BOOL
        k.CloseHandle.argtypes = [w.HANDLE]
        PARTAGE, OUVRIR = 0x3, 3
        self._h = k.CreateFileW("\\\\.\\" + lettre[0] + ":", self.ACCES, PARTAGE, None, OUVRIR, 0, None)
        if self._h in (None, ctypes.c_void_p(-1).value):
            code = ctypes.get_last_error()
            self._h = None
            if code == 5:
                raise ErreurRecup("Windows refuse la lecture directe de la clé. "
                                  "Relance l'application en tant qu'administrateur.")
            raise ErreurRecup(f"Impossible d'ouvrir la clé (erreur Windows {code}).")
        t, lu = ctypes.c_longlong(0), w.DWORD(0)
        # Autorise la lecture des derniers secteurs, hors du système de fichiers. Sans effet si refusé.
        FSCTL_ALLOW_EXTENDED_DASD_IO = 0x90083
        k.DeviceIoControl(self._h, FSCTL_ALLOW_EXTENDED_DASD_IO, None, 0, None, 0, ctypes.byref(lu), None)
        IOCTL_DISK_GET_LENGTH_INFO = 0x7405C
        if not k.DeviceIoControl(self._h, IOCTL_DISK_GET_LENGTH_INFO, None, 0, ctypes.byref(t), 8,
                                 ctypes.byref(lu), None) or t.value <= 0:
            self.fermer()
            raise ErreurRecup("Impossible de connaître la taille de la clé. Débranche-la, rebranche-la et réessaie.")
        super().__init__(t.value)

    def _lire(self, pos, n):
        # Un volume ne se lit que par secteurs entiers (jusqu'à 4096 octets).
        a = pos // 4096 * 4096
        m = min((pos + n + 4095) // 4096 * 4096, self.taille) - a
        tampon, lu = self._c.create_string_buffer(m), self._w.DWORD(0)
        if not self._k.SetFilePointerEx(self._h, a, None, 0) or \
           not self._k.ReadFile(self._h, tampon, m, self._c.byref(lu), None):
            code = self._c.get_last_error()
            if code in (21, 55, 433, 1006, 1167):
                raise ErreurRecup("La clé a été débranchée pendant la lecture.")
            raise OSError(code, "lecture impossible")
        return tampon.raw[pos - a:min(pos - a + n, lu.value)]

    def fermer(self):
        if getattr(self, "_h", None):
            self._k.CloseHandle(self._h)
            self._h = None


# --------------------------------------------------------------------------
# Reconnaissance des types de fichiers
# --------------------------------------------------------------------------
SIGNATURES = [(b"PK\x03\x04", "zip"), (b"%PDF-", "pdf"), (b"\xff\xd8\xff", "jpg"),
              (b"\x89PNG\r\n\x1a\n", "png"), (b"GIF8", "gif"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "doc"),
              (b"RIFF", "riff"), (b"ID3", "mp3"), (b"7z\xbc\xaf\x27\x1c", "7z")]


def signature(d: bytes) -> str | None:
    for s, t in SIGNATURES:
        if d.startswith(s):
            return t
    return "mp4" if d[4:8] == b"ftyp" else None


def _fin_jpg(l, p):
    debut, p = p, p + 2
    while p - debut < 80 << 20:
        m = l.lire(p, 4)
        if len(m) < 2 or m[0] != 0xFF:
            return None
        if m[1] == 0xD9:
            return p + 2
        if len(m) < 4:
            return None
        if m[1] == 0xFF:
            p += 1
            continue
        n = struct.unpack(">H", m[2:4])[0]
        if n < 2 or m[1] < 0xC0:
            return None
        p += 2 + n
        if m[1] == 0xDA:                       # données compressées
            while True:
                d = l.lire(p, 65536)
                if len(d) < 2 or p - debut > 80 << 20:
                    return None
                r = re.search(rb"\xff[^\x00\xd0-\xd7\xff]", d)
                if r:
                    p += r.start()
                    break
                p += len(d) - 1
    return None


def _fin_png(l, p):
    debut, p = p, p + 8
    while p - debut < 200 << 20:
        m = l.lire(p, 8)
        if len(m) < 8 or not m[4:].isalpha():
            return None
        p += 12 + struct.unpack(">I", m[:4])[0]
        if m[4:] == b"IEND":
            return p
    return None


def _fin_gif(l, p):
    e = l.lire(p, 13)
    if len(e) < 13:
        return None
    p += 13 + (3 << ((e[10] & 7) + 1) if e[10] & 0x80 else 0)
    for _ in range(100000):
        b = l.lire(p, 10)
        if not b:
            return None
        if b[0] == 0x3B:
            return p + 1
        if b[0] == 0x21:
            p += 2
        elif b[0] == 0x2C and len(b) == 10:
            p += 11 + (3 << ((b[9] & 7) + 1) if b[9] & 0x80 else 0)
        else:
            return None
        while True:
            n = l.lire(p, 1)
            if not n:
                return None
            p += 1 + n[0]
            if not n[0]:
                break
    return None


def _fin_mp4(l, p):
    debut, vus = p, set()
    while True:
        m = l.lire(p, 16)
        t = m[4:8]
        if len(m) < 8 or not t.isalnum() or (t == b"ftyp" and vus):
            break
        n = struct.unpack(">I", m[:4])[0]
        if n == 1 and len(m) == 16:
            n = struct.unpack(">Q", m[8:16])[0]
        if n < 8 or p + n > l.taille:
            break
        vus.add(t)
        p += n
    if b"moov" not in vus or not vus & {b"mdat", b"moof"}:
        return None
    marque = l.lire(debut + 8, 4)
    return p, {b"qt  ": "mov", b"M4A ": "m4a"}.get(marque, "3gp" if marque[:2] == b"3g" else "mp4")


def _fin_ole(l, p):
    h = l.lire(p, 512)
    if len(h) < 512 or h[28:30] != b"\xfe\xff":
        return None
    dec = struct.unpack("<H", h[30:32])[0]
    if dec not in (9, 12):
        return None
    s, (nfat, rep) = 1 << dec, struct.unpack("<II", h[44:52])
    dif, nd = struct.unpack("<II", h[68:76])
    fats = list(struct.unpack("<109I", h[76:512]))
    while nd and dif < 0xFFFFFFFA and len(fats) < 200000:
        d = l.lire(p + (dif + 1) * s, s)
        if len(d) < s:
            return None
        v = struct.unpack(f"<{s // 4}I", d)
        fats += v[:-1]
        dif, nd = v[-1], nd - 1
    fats = [f for f in fats if f < 0xFFFFFFFA][:nfat]
    if not fats or len(fats) != nfat:
        return None
    dernier = -1
    for i in range(len(fats) - 1, -1, -1):
        d = l.lire(p + (fats[i] + 1) * s, s)
        if len(d) < s:
            return None
        v = struct.unpack(f"<{s // 4}I", d)
        j = next((j for j in range(len(v) - 1, -1, -1) if v[j] != 0xFFFFFFFF), None)
        if j is not None:
            dernier = i * (s // 4) + j
            break
    if dernier < 0:
        return None
    noms = l.lire(p + (rep + 1) * s, s * 4)
    ext = "doc"
    for motif, e in (("Workbook", "xls"), ("Book", "xls"), ("PowerPoint Document", "ppt"),
                     ("WordDocument", "doc"), ("__properties", "msg")):
        if motif.encode("utf-16le") in noms:
            ext = e
            break
    return p + (dernier + 2) * s, ext


def _fin_riff(l, p):
    h = l.lire(p, 12)
    ext = {b"WAVE": "wav", b"AVI ": "avi", b"WEBP": "webp"}.get(h[8:12])
    return (p + 8 + struct.unpack("<I", h[4:8])[0], ext) if ext else None


def _fin_7z(l, p):
    h = l.lire(p, 32)
    if len(h) < 32:
        return None
    a, n = struct.unpack("<QQ", h[12:28])
    return p + 32 + a + n


def _fin_mp3(l, p):
    h, debut = l.lire(p, 10), p
    if len(h) < 10 or max(h[6:10]) > 127:
        return None
    p += 10 + (h[6] << 21 | h[7] << 14 | h[8] << 7 | h[9])
    deb1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
    deb2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)
    z = l.lire(p, 4096)                         # remplissage éventuel après l'étiquette
    p += len(z) - len(z.lstrip(b"\0"))
    trames = 0
    while p - debut < 500 << 20:
        b = l.lire(p, 4)
        if len(b) < 4 or b[0] != 0xFF or b[1] & 0xE6 != 0xE2 or b[2] >> 4 == 15 or not b[2] >> 4 or b[2] >> 2 & 3 == 3:
            break
        v1 = b[1] >> 3 & 3 == 3
        hz = (44100, 48000, 32000)[b[2] >> 2 & 3] // (1 if v1 else 2 if b[1] >> 3 & 3 == 2 else 4)
        p += (144 if v1 else 72) * (deb1 if v1 else deb2)[b[2] >> 4] * 1000 // hz + (b[2] >> 1 & 1)
        trames += 1
    if trames < 10:
        return None
    return p + (128 if l.lire(p, 3) == b"TAG" else 0)


def type_zip(d: bytes) -> str:
    """Type précis d'une archive d'après le nom de ses entrées (tout ou partie du contenu)."""
    for motif, e in ((b"opendocument.text", "odt"), (b"opendocument.spreadsheet", "ods"),
                     (b"opendocument.presentation", "odp"), (b"application/epub+zip", "epub"),
                     (b"word/", "docx"), (b"xl/", "xlsx"), (b"ppt/", "pptx"),
                     (b"AndroidManifest.xml", "apk"), (b"META-INF/MANIFEST.MF", "jar")):
        if motif in d:
            return e
    return "zip"


class Mesureur:
    """Trouve la fin exacte d'un fichier à partir de son début."""
    FINS = {"jpg": _fin_jpg, "png": _fin_png, "gif": _fin_gif, "mp4": _fin_mp4,
            "doc": _fin_ole, "riff": _fin_riff, "7z": _fin_7z, "mp3": _fin_mp3}

    def __init__(self, lecteur):
        self.l = lecteur
        self.zips: dict[int, tuple[int, int, int]] = {}
        self.fins_pdf: list[int] = []
        self.debuts_pdf: list[int] = []

    def indexer(self, base: int, d: bytes, utile: int):
        """Repère les fins d'archives et de PDF ; seules les positions < utile comptent."""
        i = d.find(b"PK\x05\x06")
        while 0 <= i < utile:
            if i + 22 <= len(d):
                n, pos, com = struct.unpack("<IIH", d[i + 12:i + 22])
                debut = base + i - n - pos
                if n and debut >= 0:
                    self.zips[debut] = (base + i + 22 + com, base + i - n, n)
            i = d.find(b"PK\x05\x06", i + 4)
        i = d.find(b"%%EOF")
        while 0 <= i < utile:
            self.fins_pdf.append(base + i)
            i = d.find(b"%%EOF", i + 5)

    def _pdf(self, p):
        i = bisect.bisect_right(self.debuts_pdf, p)
        borne = min(self.debuts_pdf[i] if i < len(self.debuts_pdf) else self.l.taille, p + (1 << 30))
        a, b = bisect.bisect(self.fins_pdf, p), bisect.bisect(self.fins_pdf, borne)
        for f in reversed(self.fins_pdf[a:b][:4000]):
            r = re.findall(rb"startxref\s+(\d+)\s*$", self.l.lire(max(p, f - 64), min(64, f - p)))
            if r and 0 < int(r[-1]) < f - p and \
               re.match(rb"\s*(xref|\d+\s+\d+\s+obj)", self.l.lire(p + int(r[-1]), 40)):
                q = self.l.lire(f + 5, 2)
                return f + 5 + (2 if q == b"\r\n" else 1 if q[:1] in (b"\n", b"\r") else 0)
        return None

    def mesurer(self, p: int, t: str | None = None) -> tuple[str, int] | None:
        """(extension, taille) si la structure est complète, sinon None."""
        t = t or signature(self.l.lire(p, 16))
        if t is None:
            return None
        if t == "zip":
            z = self.zips.get(p)
            if not z or self.l.lire(z[1], 4) != b"PK\x01\x02":
                return None
            return type_zip(self.l.lire(p, 200) + self.l.lire(z[1], min(z[2], 1 << 20))), z[0] - p
        r = self._pdf(p) if t == "pdf" else self.FINS[t](self.l, p)
        fin, ext = r if isinstance(r, tuple) else (r, t)
        if not fin or fin <= p or fin > self.l.taille:
            return None
        return ext, fin - p


def famille(ext: str) -> str | None:
    """Signature attendue pour une extension, None si on ne sait pas la vérifier."""
    if ext in ZIPS:
        return "zip"
    if ext in OLES:
        return "doc"
    if ext in VIDEOS:
        return "mp4"
    return {"jpeg": "jpg", "wav": "riff", "avi": "riff", "webp": "riff"}.get(
        ext, ext if ext in ("pdf", "jpg", "png", "gif", "7z") else None)


def est_programme(nom: str, debut: bytes) -> bool:
    return extension(nom) in PROGRAMMES or debut[:2] == b"MZ" or nom.lower() == "autorun.inf"


def inutile(nom: str) -> bool:
    return nom.startswith("~$") or nom.startswith(".~lock")


# --------------------------------------------------------------------------
# Dossiers FAT
# --------------------------------------------------------------------------
@dataclass
class Entree:
    nom: str
    dossier: bool
    grappe: int
    taille: int
    date: float | None
    supprime: bool


def est_dossier_fat(d: bytes) -> bool:
    return (d[:11] == b".          " and d[32:43] == b"..         "
            and len(d) >= 64 and bool(d[11] & 0x10) and bool(d[43] & 0x10))


def _grappe(e):
    return struct.unpack("<H", e[20:22])[0] << 16 | struct.unpack("<H", e[26:28])[0]


def _date(e):
    t, d = struct.unpack("<HH", e[22:26])
    try:
        return datetime.datetime(1980 + (d >> 9), d >> 5 & 15, d & 31, t >> 11, t >> 5 & 63,
                                 min((t & 31) * 2, 59)).timestamp()
    except (ValueError, OSError, OverflowError):
        return None


def lire_entrees(d: bytes) -> list[Entree]:
    """Entrées d'un dossier FAT, y compris celles marquées comme supprimées."""
    res, longs = [], []
    for p in range(0, len(d) - 31, 32):
        e = d[p:p + 32]
        if e[0] == 0:
            break
        if e[11] == 0x0F:
            if longs and (longs[-1][13] != e[13] or (e[0] != 0xE5 and e[0] & 0x40)):
                longs = []
            longs.append(e)
            continue
        noms, longs = longs, []
        if e[11] & 0x08 or e[11] & 0xC0 or e[:2] in (b". ", b".."):
            continue
        sup = e[0] == 0xE5
        if noms and not sup:
            somme = 0
            for c in e[:11]:
                somme = ((somme & 1) << 7 | somme >> 1) + c & 0xFF
            if somme != noms[0][13]:
                noms = []
        if noms:
            nom = b"".join(x[1:11] + x[14:26] + x[28:32] for x in reversed(noms))
            nom = nom.decode("utf-16le", "replace").split("\0")[0].rstrip("\uffff")
        else:
            c = (b"_" if sup else b"\xe5" if e[0] == 5 else e[:1]) + e[1:11]
            a, x = c[:8].decode("cp850").rstrip(), c[8:].decode("cp850").rstrip()
            a, x = a.lower() if e[12] & 8 else a, x.lower() if e[12] & 16 else x
            nom = a + ("." + x if x else "")
            if any(ord(q) < 32 for q in nom):
                continue
        if nom:
            res.append(Entree(nom, bool(e[11] & 0x10), _grappe(e), struct.unpack("<I", e[28:32])[0],
                              _date(e), sup))
    return res


# --------------------------------------------------------------------------
# Analyse 1 : fichiers .CHK
# --------------------------------------------------------------------------
def analyser_chk(dossier: str, prog=_rien, annule=lambda: False) -> list[Element]:
    fichiers = sorted((e.path, e.stat().st_size) for e in os.scandir(dossier)
                      if e.is_file() and re.fullmatch(r"FILE\d+\.CHK", e.name, re.I))
    fichiers = [f for f in fichiers if f[1]]
    if not fichiers:
        return []
    g = math.gcd(*(t for _, t in fichiers))
    cl = min(g & -g, 65536) if g % SECTEUR == 0 else 4096
    types, tetes, ancres, dossiers, entrees = [], [], {}, {}, []
    for i, (f, t) in enumerate(fichiers):
        if annule():
            raise Annule
        if i % 20 == 0:
            prog(i / len(fichiers) * .8, f"Lecture des fichiers .CHK ({i}/{len(fichiers)})")
        with open(f, "rb") as h:
            tete = h.read(512)
            tetes.append(tete)
            types.append(None)
            if est_dossier_fat(tete):
                d = tete + h.read()
                moi = _grappe(d[:32])
                ancres[i] = moi
                dossiers[moi] = {"parent": _grappe(d[32:64]), "nom": None}
                entrees += [(moi, e) for e in lire_entrees(d) if not e.supprime]
                continue
        s = signature(tete)
        types[i] = _type_archive(f, tete) if s == "zip" else s or ("exe" if tete[:2] == b"MZ" else None)
    for _, e in entrees:
        if e.dossier and e.grappe in dossiers:
            dossiers[e.grappe]["nom"] = e.nom

    def compatible(e, i):
        t = types[i]
        if inutile(e.nom):
            return t is None
        f = famille(extension(e.nom))
        if f == "doc":
            return t in ("doc", "zip", None) or t in ZIPS
        if f == "zip":
            return t in ZIPS or t == "doc"
        if f in ("jpg", "png"):
            return t in ("jpg", "png")
        return t == f if f else True

    def ok(i, e):
        return (e.taille + cl - 1) // cl * cl == fichiers[i][1] and compatible(e, i)

    # Windows numérote les .CHK dans l'ordre de leur position sur le disque : les anciens
    # dossiers servent de repères et on aligne les noms et les contenus entre deux repères.
    prog(.85, "Recherche des noms d'origine")
    noms = sorted(((d, e) for d, e in entrees if not e.dossier and e.taille), key=lambda x: x[1].grappe)
    paires, bornes = {}, [(-1, 1), *sorted(ancres.items()), (len(fichiers), 1 << 40)]
    cles = [e.grappe for _, e in noms]
    for (i0, c0), (i1, c1) in zip(bornes, bornes[1:]):
        a, b = list(range(i0 + 1, i1)), noms[bisect.bisect_right(cles, c0):bisect.bisect_left(cles, c1)]
        if annule():
            raise Annule
        if a and b:
            paires.update(_aligner(a, b, ok))
    racines: list[int] = []

    def chemin(c):
        parties, vus = [], set()
        while c in dossiers and c not in vus:
            vus.add(c)
            d = dossiers[c]
            if d["nom"] is None:
                if c not in racines:
                    racines.append(c)
                parties.append(f"Dossier {racines.index(c) + 1} (nom perdu)")
                break
            parties.append(d["nom"])
            c = d["parent"]
        return parties[::-1]

    res = []
    for i, (f, t) in enumerate(fichiers):
        if i in ancres:
            continue
        ext = types[i]
        if i in paires:
            d, e = paires[i]
            parties = chemin(d) + [e.nom]
            if inutile(e.nom) or "System Volume Information" in parties:
                continue
            if ext and not extension(e.nom):
                parties[-1] += "." + ext
            etat = BON if ext and famille(extension(parties[-1])) else PROBABLE
            res.append(Element(chemin_propre(parties), e.taille, etat, "Réparation de Windows (.CHK)",
                               ("fichier", f), e.date, est_programme(e.nom, tetes[i])))
        else:
            if ext is None and len(set(tetes[i])) < 4:
                continue                         # bloc vide, sans intérêt
            nom = os.path.basename(f)[:-4] + "." + ("avi" if ext == "riff" else ext or "chk")
            taille = _taille_zip(f, t) if ext in ZIPS else t
            res.append(Element("Fichiers sans nom/" + nom, taille, PROBABLE, "Réparation de Windows (.CHK)",
                               ("fichier", f), None, est_programme(nom, tetes[i])))
    prog(1, "Analyse terminée")
    return res


def _type_archive(f, tete):
    try:
        with zipfile.ZipFile(f) as z:
            return type_zip(tete[:200] + "\n".join(z.namelist()).encode())
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError):
        return type_zip(tete)


def _taille_zip(f, t):
    with open(f, "rb") as h:
        h.seek(max(0, t - 131072))
        d = h.read()
    i = d.rfind(b"PK\x05\x06")
    return t if i < 0 or i + 22 > len(d) else min(t, t - len(d) + i + 22 + struct.unpack("<H", d[i + 20:i + 22])[0])


def _aligner(a, b, ok):
    n, m, res = len(a), len(b), {}
    if n * m > 6_000_000:                        # très gros bloc : recherche de proche en proche
        i = 0
        for x in b:
            j = next((j for j in range(i, min(n, i + 300)) if ok(a[j], x[1])), None)
            if j is not None:
                res[a[j]] = x
                i = j + 1
        return res
    L = [array.array("I", bytes(4 * (m + 1))) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            v = max(L[i + 1][j], L[i][j + 1])
            if L[i + 1][j + 1] + 1 > v and ok(a[i], b[j][1]):
                v = L[i + 1][j + 1] + 1
            L[i][j] = v
    i = j = 0
    while i < n and j < m:
        if L[i][j] == L[i + 1][j + 1] + 1 and ok(a[i], b[j][1]):
            res[a[i]] = b[j]
            i, j = i + 1, j + 1
        elif L[i + 1][j] >= L[i][j + 1]:
            i += 1
        else:
            j += 1
    return res


# --------------------------------------------------------------------------
# Analyse 2 : fichiers masqués ou dans des dossiers aux noms invisibles
# --------------------------------------------------------------------------
IGNORES = {"system volume information", "$recycle.bin"}


def analyser_masques(racine: str, prog=_rien, annule=lambda: False) -> list[Element]:
    res, vus = [], 0

    def attributs(st):
        return bool(getattr(st, "st_file_attributes", 0) & 0x6)     # caché ou système

    def visiter(dossier, parties, cache):
        nonlocal vus
        try:
            contenu = sorted(os.scandir(dossier), key=lambda e: e.name)
        except OSError:
            return
        for e in contenu:
            if annule():
                raise Annule
            try:
                st = e.stat(follow_symlinks=False)
                est_d = e.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if getattr(st, "st_file_attributes", 0) & 0x400 or e.is_symlink():
                continue                         # raccourci de dossier : ne pas sortir de la clé
            c = cache or attributs(st) or bool(INVISIBLE.search(e.name))
            if est_d:
                if e.name.lower() not in IGNORES and not re.fullmatch(r"FOUND\.\d{3}", e.name, re.I):
                    visiter(e.path, parties + [e.name], c)
                continue
            vus += 1
            if vus % 200 == 0:
                prog(None, f"Recherche des fichiers masqués ({vus} fichiers vus)")
            if inutile(e.name) or e.name.lower() in ("desktop.ini", "thumbs.db", "wpsettings.dat"):
                continue
            suspect = est_programme(e.name, b"")
            if c or (suspect and not parties and extension(e.name) in ("lnk", "vbs", "js", "scr", "pif")):
                res.append(Element(chemin_propre(parties + [e.name]) or "Fichier sans nom", st.st_size, PROBABLE,
                                   "Fichier masqué", ("fichier", e.path), st.st_mtime, suspect))

    visiter(racine, [], False)
    return res


def analyse_rapide(dossier: str, prog=_rien, annule=lambda: False) -> list[Element]:
    nom = os.path.basename(os.path.normpath(dossier))
    trouves = [dossier] if re.fullmatch(r"FOUND\.\d{3}", nom, re.I) or any(
        re.fullmatch(r"FILE\d+\.CHK", n, re.I) for n in os.listdir(dossier)) else []
    if not trouves:
        trouves = sorted(e.path for e in os.scandir(dossier)
                         if e.is_dir() and re.fullmatch(r"FOUND\.\d{3}", e.name, re.I))
    res = []
    for f in trouves:
        try:
            lot = analyser_chk(f, prog, annule)
        except PermissionError as err:
            raise ErreurRecup(f"Windows protège le dossier {os.path.basename(f)}, créé par sa réparation. Choisis plutôt "
                              "« Windows demande de formater, ou mes fichiers ne s'ouvrent plus » : cette analyse le lit "
                              "directement.") from err
        if len(trouves) > 1:
            for e in lot:
                e.chemin = os.path.basename(f) + "/" + e.chemin
        res += lot
    if dossier not in trouves:
        res += analyser_masques(dossier, prog, annule)
    return res


# --------------------------------------------------------------------------
# Analyse 3 : fichiers supprimés ou clé formatée (lecture secteur par secteur)
# --------------------------------------------------------------------------
class Fat:
    """Structure FAT16/FAT32 actuelle de la clé, si elle est lisible."""

    def __init__(self, l: Lecteur, pos: int = 0):
        b = self.boot = l.lire(pos, 512)         # pos : copie de secours du secteur de démarrage
        if len(b) < 512 or b[510:512] != b"\x55\xaa" or b[3:8] in (b"EXFAT", b"NTFS "):
            raise ValueError
        oct_s, sec_g, res, nf, nr, t16, _, f16 = struct.unpack("<HBHBHHBH", b[11:24])
        t32, f32 = struct.unpack("<II", b[32:40])
        if oct_s not in (512, 1024, 2048, 4096) or not sec_g or sec_g & sec_g - 1 or not res or not 1 <= nf <= 2:
            raise ValueError
        total, fs = t16 or t32, f16 or f32
        self.g, self.secteur, self.total = oct_s * sec_g, oct_s, total * oct_s
        zone = (res + nf * fs) * oct_s
        self.donnees = zone + (nr * 32 + oct_s - 1) // oct_s * oct_s
        self.nb = (total * oct_s - self.donnees) // self.g
        if self.nb < 4085 or not fs:
            raise ValueError
        self.f32 = f16 == 0
        for i in range(nf):                      # la seconde table sert si la première est abîmée
            if l.lire((res + i * fs) * oct_s, 1) >= b"\xf0":
                break
        else:
            i = 0
        brut = l.lire((res + i * fs) * oct_s, min(fs * oct_s, (self.nb + 2) * (4 if self.f32 else 2)))
        self.fat = array.array("I" if self.f32 else "H", brut[:len(brut) // 4 * 4])
        if sys.byteorder == "big":
            self.fat.byteswap()
        self.l = l
        if self.f32:
            self.racine = self.chaine(struct.unpack("<I", b[44:48])[0])
        else:
            self.racine = l.lire(zone, nr * 32)

    def suivante(self, c):
        v = self.fat[c] & 0x0FFFFFFF if c < len(self.fat) else 0
        return v if 2 <= v < self.nb + 2 else None

    def chaine(self, c) -> bytes:
        res, vus = [], set()
        while c and c not in vus and 2 <= c < self.nb + 2 and len(res) < 4096:
            vus.add(c)
            res.append(self.l.lire(self.donnees + (c - 2) * self.g, self.g))
            c = self.suivante(c)
        return b"".join(res)

    def occupe(self, pos, n=1) -> bool:
        a = max(2, (pos - self.donnees) // self.g + 2)
        b = (pos + max(n, 1) - 1 - self.donnees) // self.g + 3
        return any(v & 0x0FFFFFFF if self.f32 else v for v in self.fat[a:min(b, len(self.fat))])


def _geometries(tetes, fat):
    """Retrouve la taille et le début des grappes d'après les anciens dossiers."""
    actuelle = (fat.g, fat.donnees) if fat else None
    gardees, reste = [actuelle] if fat else [], []
    for pos, moi in tetes:
        if not fat or pos != fat.donnees + (moi - 2) * fat.g:
            reste.append((pos, moi))
    while reste:
        votes = collections.Counter((1 << k, p - (m - 2) * (1 << k)) for p, m in reste for k in range(9, 17)
                                    if m >= 2 and p - (m - 2) * (1 << k) > 0)
        if not votes:
            break
        (g, d), n = votes.most_common(1)[0]
        if n < 2:
            break
        gardees.append((g, d))
        reste = [(p, m) for p, m in reste if p != d + (m - 2) * g]
    return gardees


def analyse_profonde(l: Lecteur, prog=_rien, annule=lambda: False) -> list[Element]:
    try:
        fat = Fat(l)
    except (ValueError, struct.error):
        fat = None
    mes = Mesureur(l)
    tetes, debuts = [], []
    premiers = re.compile(rb"[.P%\xff\x89G\xd0RI7\x00]")
    pas, chev = 4 << 20, 64
    # --- passage unique sur toute la clé
    pos = 0
    while pos < l.taille:
        if annule():
            raise Annule
        prog(pos / l.taille * .9, (f"Lecture de la clé : {pos / 2**30:.2f} Go sur {l.taille / 2**30:.2f} Go").replace(".", ","))
        d = l.bloc(pos, pas)
        suite = d + l.lire(pos + len(d), chev)
        mes.indexer(pos, suite, len(d))
        for r in premiers.finditer(d[::SECTEUR]):
            i = r.start() * SECTEUR
            t = d[i:i + 64]
            if t[0] == 0x2E:
                if est_dossier_fat(t):
                    tetes.append((pos + i, _grappe(t)))
            else:
                s = signature(t[:16])
                if s:
                    debuts.append((pos + i, s))
                    if s == "pdf":
                        mes.debuts_pdf.append(pos + i)
        pos += len(d) or pas

    # --- fichiers dont le nom existe encore dans un ancien dossier
    prog(.9, "Reconstitution des noms et des dossiers")
    res: list[Element] = []
    par_debut: dict[int, Element] = {}
    numero = 0
    for idx, (g, donnees) in enumerate(_geometries(tetes, fat)):
        actuel = fat is not None and idx == 0
        dossiers = {m: p for p, m in tetes if p == donnees + (m - 2) * g}
        vivants, contenu, parent, nom = set(), {}, {}, {}
        if actuel:
            contenu[0] = lire_entrees(fat.racine)
            vivants.add(0)
            pile = [0]
            while pile:
                c = pile.pop()
                for e in contenu[c]:
                    if e.dossier and not e.supprime and e.grappe >= 2 and e.grappe not in contenu:
                        contenu[e.grappe] = lire_entrees(fat.chaine(e.grappe))
                        parent[e.grappe], nom[e.grappe] = c, e.nom
                        vivants.add(e.grappe)
                        pile.append(e.grappe)
        for c, p in dossiers.items():
            if c in contenu:
                continue
            d = l.lire(p, g)
            q = p + g
            while len(d) < 64 * g and len(d) >= 32 and d[-32] != 0:       # dossier sur plusieurs grappes
                s = l.lire(q, g)
                if len(s) < 32 or est_dossier_fat(s) or not _ressemble_dossier(s):
                    break
                d, q = d + s, q + g
            contenu[c] = lire_entrees(d)
            parent[c] = _grappe(d[32:64])
        maxi = (l.taille - donnees) // g + 2

        def candidats(e, c_parent):
            """Windows efface souvent les 16 bits hauts de la position lors d'une suppression."""
            if e.grappe >> 16 or not e.supprime:
                return [e.grappe] if 2 <= e.grappe < maxi else []
            hauts = sorted(range((maxi >> 16) + 1), key=lambda h: abs(h - (c_parent >> 16)))
            return [h << 16 | e.grappe for h in hauts if 2 <= (h << 16 | e.grappe) < maxi]

        for c in list(contenu):
            for e in contenu[c]:
                if e.dossier:
                    for k in candidats(e, c):
                        if k in contenu and k not in nom and k not in vivants and parent.get(k, c) == c:
                            nom[k] = e.nom
                            break
        perdus: dict[int, int] = {}

        def chemin(c):
            nonlocal numero
            parties, vus = [], set()
            while c and c not in vus:
                vus.add(c)
                if c not in nom:
                    if c not in perdus:
                        numero += 1
                        perdus[c] = numero
                    parties.append(f"Dossier {perdus[c]} (nom perdu)")
                    break
                parties.append(nom[c])
                c = parent.get(c, 0)
            return parties[::-1]

        for c in contenu:
            if annule():
                raise Annule
            for e in contenu[c]:
                if e.dossier or not e.taille or inutile(e.nom) or (c in vivants and not e.supprime):
                    continue
                meilleur = None
                # type invérifiable : on s'en tient à la position la plus vraisemblable
                for k in candidats(e, c)[:None if famille(extension(e.nom)) else 1]:
                    p = donnees + (k - 2) * g
                    if p + e.taille > l.taille:
                        continue
                    note, etat = _noter(l, mes, fat, p, e)
                    if meilleur is None or note > meilleur[0]:
                        meilleur = (note, etat, p)
                    if note >= 3:
                        break
                if meilleur is None:
                    continue
                _, etat, p = meilleur
                ancien = par_debut.get(p)
                if ancien and (ancien.etat == BON or etat != BON):
                    continue
                if ancien:
                    res.remove(ancien)
                el = Element(chemin_propre(chemin(c) + [e.nom]), e.taille, etat,
                             "Fichier supprimé" if e.supprime else "Ancien dossier", ("brut", p), e.date,
                             est_programme(e.nom, l.lire(p, 2)))
                res.append(el)
                par_debut[p] = el

    # --- fichiers reconnus à leur contenu, sans nom
    couverts = sorted((e.source[1], e.source[1] + e.taille) for e in res if e.etat == BON)
    debuts_c = [a for a, _ in couverts]
    fin, compte = 0, collections.Counter()
    for n, (p, s) in enumerate(debuts):
        if n % 50 == 0:
            if annule():
                raise Annule
            prog(.93 + .07 * n / len(debuts), f"Reconnaissance des fichiers sans nom ({n}/{len(debuts)})")
        if p < fin or (fat and fat.occupe(p)):
            continue
        i = bisect.bisect_right(debuts_c, p) - 1
        if i >= 0 and p < couverts[i][1]:
            continue
        m = mes.mesurer(p, s)
        if not m or m[1] < 100:
            continue
        if fat and fat.occupe(p, m[1]):
            continue
        ancien = par_debut.get(p)
        if ancien:                               # le nom était là, mais avec une mauvaise taille
            res.remove(ancien)
        fin = p + m[1]
        compte[m[0]] += 1
        res.append(Element(f"Fichiers sans nom/{m[0].upper()}/{m[0]}_{compte[m[0]]:05d}.{m[0]}", m[1], BON,
                           "Reconnu à son contenu", ("brut", p), None, m[0] in PROGRAMMES))
    prog(1, "Analyse terminée")
    return res


def _ressemble_dossier(d):
    for p in range(0, min(len(d), 512), 32):
        e = d[p:p + 32]
        if e[0] == 0:
            return p > 0
        if e[11] == 0x0F:
            if e[12] or e[26:28] != b"\0\0":
                return False
        elif e[11] & 0xC0 or (e[0] != 0xE5 and (e[0] < 0x20 and e[0] != 5)) or min(e[1:11]) < 0x20:
            return False
    return True


def _noter(l, mes, fat, p, e):
    if fat and fat.occupe(p, e.taille):
        return -1, ECRASE
    attendu, tete = famille(extension(e.nom)), l.lire(p, 16)
    reel = signature(tete)
    if attendu:
        if reel != attendu and not (attendu == "doc" and reel == "zip") and not ({attendu, reel} <= {"jpg", "png"}):
            return -2, ABIME
        m = mes.mesurer(p, reel)
        return (3, BON) if m and m[1] <= e.taille else (1, ABIME)
    if not any(tete) and not any(l.lire(p, min(e.taille, 4096))):
        return -2, ABIME
    return (0 if reel is None else -1), PROBABLE


# --------------------------------------------------------------------------
# Copie et contrôle
# --------------------------------------------------------------------------
def meme_disque(a: str, b: str) -> bool:
    a, b = os.path.realpath(a), os.path.realpath(b)
    if os.path.splitdrive(a)[0].lower() != os.path.splitdrive(b)[0].lower():
        return False
    if os.name == "nt":
        return True
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return False


def risque_destination(source: tuple, destination: str, disques) -> str | None:
    """"interdit" si la copie s'écrirait sur la source, "confirmer" en cas de doute, sinon None.

    source : ("disque" | "dossier" | "image", chemin) ; disques : résultat de lecteurs.disques().
    """
    genre, chemin = source
    if genre == "disque":
        return "interdit" if meme_disque(chemin + "\\", destination) else None
    a, b = os.path.realpath(chemin), os.path.realpath(destination)
    na, nb = os.path.normcase(a), os.path.normcase(b)
    if nb == na or nb.startswith(na.rstrip(os.sep) + os.sep):
        return "interdit"
    if not meme_disque(a, b):
        return None
    lettre = os.path.splitdrive(a)[0].upper()
    disque = next((d for d in disques if d.lettre.upper() == lettre), None)
    if disque is None:                           # disque de Windows : la source est une copie sur le PC
        return None
    # Disque interne : sans doute une copie sur un second disque du PC, mais on demande.
    return "interdit" if disque.externe else "confirmer"


def _long(p):
    p = os.path.abspath(p)
    return "\\\\?\\" + p if os.name == "nt" and not p.startswith("\\\\") else p


def controler(chemin: str, ext: str) -> str:
    """Contrôle du fichier copié : Bon, Abîmé, ou Non vérifié si le type n'est pas connu."""
    f = famille(ext)
    if not f:
        return PROBABLE
    l = LecteurFichier(chemin)
    try:
        reel = signature(l.lire(0, 16))
        if reel == "zip" and f in ("zip", "doc"):
            with zipfile.ZipFile(chemin) as z:
                return ABIME if z.testzip() else BON
        if reel == "doc" and f == "zip":
            return BON if _fin_ole(l, 0) else ABIME          # document protégé par mot de passe
        if reel is None or (reel != f and not {reel, f} <= {"jpg", "png"}):
            return ABIME
        mes = Mesureur(l)
        if reel == "pdf":
            mes.debuts_pdf = [0]
            for p in range(0, l.taille, 1 << 20):
                mes.indexer(p, l.lire(p, (1 << 20) + 8), 1 << 20)
        return BON if mes.mesurer(0, reel) else ABIME
    except (zipfile.BadZipFile, OSError, ValueError, EOFError, struct.error):
        return ABIME
    except (RuntimeError, NotImplementedError):              # archive chiffrée ou compression rare
        return PROBABLE
    except Exception:                                        # flux compressé corrompu (zlib, lzma…)
        return ABIME
    finally:
        l.fermer()


def lire_source(l: Lecteur | None, source: tuple, pos: int, n: int) -> bytes:
    """Lit une partie d'un élément sans fichier Windows : position, octets, ou suite de morceaux."""
    genre, v = source
    if genre == "octets":
        return v[pos:pos + n]
    if genre == "brut":
        return l.lire(v + pos, n)
    res = []
    for p, lg in v:                              # ("morceaux", ((position ou None pour des zéros, longueur), …))
        if pos >= lg:
            pos -= lg
            continue
        k = min(n, lg - pos)
        d = bytes(k) if p is None else l.lire(p + pos, k)
        res.append(d)
        n -= k
        if len(d) < k or not n:
            break
        pos = 0
    return b"".join(res)


def _disque_plein(err: OSError) -> bool:
    return err.errno == errno.ENOSPC or getattr(err, "winerror", None) == 112


def _supprimer(chemin):
    try:
        os.remove(chemin)
    except OSError:
        pass


def _go(n) -> str:
    return f"{n / 2**30:.2f}".replace(".", ",")


def creer_image(l: Lecteur, cible: str, prog=_rien, annule=lambda: False, systeme: str = "") -> dict:
    """Copie toute la clé dans un fichier image.

    Les zones saines d'abord, les zones illisibles ensuite : une clé en fin de vie peut lâcher à tout
    moment. Annuler pendant le second passage garde l'image. systeme : format du disque de destination.
    """
    pas, petit = 1 << 20, 1 << 16
    if systeme.upper() in ("FAT", "FAT32") and l.taille >= 1 << 32:
        raise ErreurRecup("Le disque de destination est en FAT32 : il n'accepte pas de fichier de plus de 4 Go. "
                          "Choisis un autre disque.")
    if shutil.disk_usage(os.path.dirname(os.path.abspath(cible))).free < l.taille + (50 << 20):
        raise ErreurRecup(f"Il n'y a pas assez de place : l'image demande {_go(l.taille)} Go libres.")
    partiel, rates, interrompu, pos = _long(cible) + ".part", [], False, 0
    try:
        with open(partiel, "wb") as s:
            try:
                while pos < l.taille:
                    if annule():
                        raise Annule
                    prog(pos / l.taille * .95, f"Copie de la clé : {_go(pos)} Go sur {_go(l.taille)} Go")
                    n = min(pas, l.taille - pos)
                    try:
                        d = l._lire(pos, n)
                    except OSError:
                        d = b""
                    if len(d) != n:
                        rates.append((pos, n))
                        d = bytes(n)
                    s.write(d)
                    pos += n
                morceaux = [(p, min(petit, a + n - p)) for a, n in rates for p in range(a, a + n, petit)]
                for i, (p, n) in enumerate(morceaux):
                    if annule():
                        interrompu = True
                        l.illisibles += sum(-(-x // SECTEUR) for _, x in morceaux[i:])
                        break
                    prog(.95 + .05 * i / len(morceaux),
                         f"Nouvel essai des zones illisibles ({i + 1}/{len(morceaux)}). Annuler garde l'image.")
                    d = l.bloc(p, n)
                    s.seek(p)
                    s.write(d)
            except ErreurRecup as err:           # clé débranchée ou morte : on garde ce qui a été lu
                if not pos:
                    raise
                s.close()
                base, ext = os.path.splitext(cible)
                reste, k = f"{base} (incomplète){ext}", 2
                while os.path.exists(_long(reste)):
                    reste, k = f"{base} (incomplète {k}){ext}", k + 1
                os.replace(partiel, _long(reste))
                raise ErreurRecup(f"{err}\n\nLe début de la clé ({_go(pos)} Go sur {_go(l.taille)} Go) est enregistré "
                                  f"et peut être analysé :\n{reste}") from err
        os.replace(partiel, _long(cible))
    except OSError as err:
        _supprimer(partiel)
        if _disque_plein(err):
            raise ErreurRecup("Le disque de destination est plein.") from err
        raise
    except BaseException:
        _supprimer(partiel)
        raise
    prog(1, "Image terminée")
    return {"image": cible, "illisibles": l.illisibles, "interrompu": interrompu}


def _ecrire_rapport(racine, lignes):
    with open(_long(os.path.join(racine, "Rapport.csv")), "w", encoding="utf-8-sig", newline="") as r:
        w = csv.writer(r, delimiter=";")
        w.writerow(("Fichier", "Taille (octets)", "État", "Origine", "Détail"))
        for li in lignes:                        # évite qu'Excel prenne un nom pour une formule
            w.writerow(("'" + li[0] if li[0][:1] in "=+-@" else li[0], *li[1:]))


def recuperer(elements, destination: str, lecteur: Lecteur | None = None, prog=_rien,
              annule=lambda: False) -> dict:
    """Copie les éléments, contrôle chaque copie et écrit un rapport CSV."""
    total = sum(e.taille for e in elements)
    os.makedirs(destination, exist_ok=True)
    if shutil.disk_usage(destination).free < total + (50 << 20):
        raise ErreurRecup("Il n'y a pas assez de place dans le dossier de destination.")
    base = os.path.join(destination, "Fichiers recuperes " + datetime.datetime.now().strftime("%Y-%m-%d %Hh%M"))
    racine, k = base, 2
    while os.path.exists(racine):
        racine, k = f"{base} ({k})", k + 1
    os.makedirs(racine)
    fait, lignes, bilan, pris = 0, [], collections.Counter(), set()
    interrompu = False
    try:
        for n, e in enumerate(elements):
            rel = e.chemin + (".suspect" if e.suspect else "")
            b, x = os.path.splitext(rel)
            j = 2
            while rel.lower() in pris:
                rel, j = f"{b} ({j}){x}", j + 1
            pris.add(rel.lower())
            cible = _long(os.path.join(racine, *rel.split("/")))
            try:
                if e.source[0] == "impossible":
                    raise OSError(0, e.source[1])
                os.makedirs(os.path.dirname(cible), exist_ok=True)
                h = open(e.source[1], "rb") if e.source[0] == "fichier" else None
                try:
                    with open(cible, "wb") as s:
                        ecrit = 0
                        while ecrit < e.taille:
                            if annule():
                                raise Annule
                            q = min(1 << 20, e.taille - ecrit)
                            d = h.read(q) if h else lire_source(lecteur, e.source, ecrit, q)
                            if not d:
                                break
                            s.write(d)
                            ecrit += len(d)
                            fait += len(d)
                            prog(fait / max(total, 1), f"Copie {n + 1}/{len(elements)} : {rel.rsplit('/', 1)[-1]}")
                except Annule:
                    os.remove(cible)
                    raise
                finally:
                    if h:
                        h.close()
                if e.date:
                    try:
                        os.utime(cible, (e.date, e.date))
                    except (OSError, OverflowError):
                        pass
                etat = ABIME if ecrit < e.taille else controler(cible, e.ext)
                detail = "copie incomplète" if ecrit < e.taille else ""
            except OSError as err:
                if _disque_plein(err):
                    _supprimer(cible)            # fichier incomplet ; libère aussi la place du rapport
                    raise ErreurRecup("Le disque de destination est plein.") from err
                etat, detail = "Échec", str(err.strerror or err)
            bilan[etat] += 1
            lignes.append((rel, e.taille, etat, e.origine, detail))
    except Annule:
        interrompu = True
    except BaseException:
        try:                                     # un rapport impossible ne doit pas masquer la vraie erreur
            _ecrire_rapport(racine, lignes)
        except OSError:
            pass
        raise
    try:
        _ecrire_rapport(racine, lignes)
    except OSError as err:
        if _disque_plein(err):
            raise ErreurRecup("Le disque de destination est plein : le rapport n'a pas pu être écrit.") from err
        raise
    return {"dossier": racine, "bilan": dict(bilan), "annule": interrompu, "copies": len(lignes),
            "illisibles": lecteur.illisibles if lecteur else 0}
