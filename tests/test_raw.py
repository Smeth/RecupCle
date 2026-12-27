"""Disques RAW : lecture directe et réparation, sur de fausses clés en mémoire."""
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(ICI), ICI]
import fausse_cle as fc  # noqa: E402
import moteur as m  # noqa: E402
import reparation  # noqa: E402
import systemes as s  # noqa: E402


class Memoire(m.Lecteur):
    """Disque en mémoire ; panne : numéro de l'écriture qui échoue."""

    def __init__(self, d, panne=None):
        super().__init__(len(d))
        self.d, self.panne, self.ecritures = bytearray(d), panne, 0

    def _lire(self, p, n):
        return bytes(self.d[p:p + n])

    def ecrire(self, p, d):
        self.ecritures += 1
        if self.ecritures == self.panne:
            self.d[p:p + 10] = b"\xaa" * 10            # écriture partielle
            self._cache.clear()
            raise OSError
        self.d[p:p + len(d)] = d
        self._cache.clear()


def exfat():
    """Petit exFAT : « Été/film.mp4 » en deux morceaux et « note.txt » d'un seul tenant."""
    S, G, tas = 512, 4096, 64
    d = bytearray(tas * S + 100 * G)
    fat = [0xFFFFFFF8, 0xFFFFFFFF] + [0] * 100
    film, note = fc.mp4(9000), b"bonjour" * 100

    def mettre(c, x):
        d[tas * S + (c - 2) * G:tas * S + (c - 2) * G + len(x)] = x

    def fiche(nom, dossier, c, taille, contigu, valide=None):
        u = nom.encode("utf-16le")
        lots = [u[i:i + 30].ljust(30, b"\0") for i in range(0, len(u), 30)]
        a = bytes([0x85, 1 + len(lots), 0, 0]) + struct.pack("<H", 0x10 if dossier else 0x20)
        a = (a.ljust(12, b"\0") + struct.pack("<HH", 10 << 11, 45 << 9 | 9 << 5 | 5)).ljust(32, b"\0")
        b = bytes([0xC0, 1 | (2 if contigu else 0), 0, len(nom), 0, 0, 0, 0])
        b += struct.pack("<QIIQ", taille if valide is None else valide, 0, c, taille)
        return a + b + b"".join(b"\xc1\0" + x for x in lots)
    fat[2] = fat[5] = 0xFFFFFFFF
    fat[10], fat[20], fat[21] = 20, 21, 0xFFFFFFFF             # film : grappes 10, 20, 21
    mettre(2, b"\x81".ljust(32, b"\0") + fiche("Été", True, 5, G, False) + fiche("note.txt", False, 30, 700, True, 350)
           + b"\x05" + bytes(31))
    mettre(5, fiche("film.mp4", False, 10, len(film), False))
    mettre(10, film[:G]), mettre(20, film[G:]), mettre(30, note)
    d[24 * S:24 * S + len(fat) * 4] = struct.pack(f"<{len(fat)}I", *fat)
    b = bytearray(12 * S)
    b[:11], b[510:512] = b"\xebv\x90EXFAT   ", b"\x55\xaa"
    struct.pack_into("<QQIIIII", b, 64, 0, len(d) // S, 24, 8, tas, 100, 2)
    b[108:111] = bytes([9, 3, 1])
    somme = 0
    for i, x in enumerate(b[:11 * S]):
        if i not in (106, 107, 112):
            somme = (((somme & 1) << 31) | (somme >> 1)) + x & 0xFFFFFFFF
    b[11 * S:] = struct.pack("<I", somme) * 128
    d[:12 * S] = d[12 * S:24 * S] = b
    return bytes(d), film, note


def fat32():
    c = fc.Cle()
    c.dossier("Travail")
    A, B = fc.docx(), fc.pdf()
    c.fichier(A, "Travail", "lettre.docx")
    ref = c.fichier(B, "coupé.pdf")
    c.supprimer(c.fichier(fc.png(), "supprimé.png"))
    a, b = ref[2][3], 60000                                    # déplace une grappe : fichier en morceaux
    c.img[c.pos(b):c.pos(b) + c.g] = c.img[c.pos(a):c.pos(a) + c.g]
    c.img[c.pos(a):c.pos(a) + c.g] = b"\xee" * c.g
    c.fat[b], c.fat[a], c.fat[ref[2][2]] = c.fat[a], 0, b
    return c.image(), A, B


class Lecture(unittest.TestCase):
    def fichiers(self, img):
        l = Memoire(img)
        r, diag = s.explorer(l)
        self.assertEqual(l.d, img)
        return {e.chemin: m.lire_source(l, e.source, 0, e.taille) for e in r}, diag, r

    def test_fat32(self):
        img, A, B = fat32()
        attendu = {"Travail/lettre.docx": A, "coupé.pdf": B}
        r, diag, _ = self.fichiers(img)
        self.assertEqual((r, diag.reparation), (attendu, ()))
        r, diag, _ = self.fichiers(bytes(512) + img[512:])     # secteur de démarrage effacé
        self.assertEqual((r, diag.systeme, diag.reparation), (attendu, "FAT32", ((0, img[:512]),)))
        k = bytearray(img)                                     # première table d'allocation détruite
        k[32 * 512:32 * 512 + 280000] = bytes(280000)
        self.assertEqual(self.fichiers(bytes(k))[0], attendu)

    def test_exfat(self):
        img, film, note = exfat()
        attendu = {"Été/film.mp4": film, "note.txt": note[:350] + bytes(350)}
        r, diag, e = self.fichiers(img)
        self.assertEqual((r, diag.systeme, diag.reparation), (attendu, "exFAT", ()))
        self.assertEqual({x.etat for x in e}, {m.PROBABLE})
        self.assertIsNotNone(e[0].date)
        for debut in (bytes(512) + img[512:], img[:3000] + b"\x01" + img[3001:]):     # effacé, ou somme de contrôle fausse
            r, diag, _ = self.fichiers(debut)
            self.assertEqual((r, diag.reparation), (attendu, ((0, img[:12 * 512]),)))

    def test_ntfs_suites_de_grappes(self):
        v = s.VolumeNtfs.__new__(s.VolumeNtfs)
        v.g = 1
        self.assertEqual(v._suites(bytes.fromhex("3138732534321401e511023142aa000300")),
                         [(0x342573, 0x38), (0x363758, 0x114), (0x393802, 0x42)])
        self.assertEqual(v._suites(bytes.fromhex("11081001051102fc00")), [(16, 8), (None, 5), (12, 2)])
        # partie du milieu manquante : le fichier est annoncé incomplet
        self.assertFalse(v._assembler([(0, [(10, 4)], 12, 12, 0), (8, [(30, 4)], 0, 0, 0)])[3])
        self.assertEqual(v._assembler([(4, [(30, 8)], 0, 0, 0), (0, [(10, 4)], 11, 9, 0)]),
                         (((10, 4), (30, 5), (None, 2)), 11, 0, True))

    def test_contenus_deplaces(self):
        """Clé défaillante : les noms sont là, les contenus sont ailleurs sur le disque."""
        docs = {f"d{i}.docx": fc.docx(9000 + 5000 * i, i) for i in range(4)}
        G, img, noms = 4096, bytearray(1 << 20), []
        ailleurs = dict(zip(docs, (100, 110, 120, 60)))        # d3 est bien à sa place, d2 a disparu
        for i, (n, d) in enumerate(docs.items()):
            if n != "d2.docx":
                img[ailleurs[n] * G:ailleurs[n] * G + len(d)] = d
            noms.append((True, ("Dossier", n), len(d), 1.7e9, ("morceaux", (((30 + 10 * i) * G, len(d)),)), m.PROBABLE))
        x = fc.pdf()
        img[200 * G:200 * G + len(x)] = x
        noms.append((False, ("vieux.pdf",), len(x), None, ("morceaux", ((200 * G, len(x)),)), m.PROBABLE))
        v = s.VolumeNtfs.__new__(s.VolumeNtfs)
        v.toutes = lambda _p, _a, supprimes=False: iter([n for n in noms if n[0] or supprimes])
        l = Memoire(bytes(img))
        with mock.patch.object(s, "diagnostiquer", lambda _l: (v, s.Diagnostic("NTFS", "bon"))):
            r, diag = s.explorer(l)
            complet = {e.chemin for e in s.analyse_complete(l)}
        etats = {e.chemin: e.etat for e in r}
        self.assertEqual(etats, {"Dossier/d0.docx": m.BON, "Dossier/d1.docx": m.BON, "Dossier/d2.docx": m.ABIME,
                                 "Dossier/d3.docx": m.PROBABLE, "Fichiers supprimés/vieux.pdf": m.BON})
        for e in r:
            if e.ext == "docx" and e.etat != m.ABIME:
                self.assertEqual(m.lire_source(l, e.source, 0, e.taille), docs[e.chemin[8:]])
        self.assertIn("défaillante", diag.message)
        self.assertEqual(complet, {"Dossier/d0.docx", "Dossier/d1.docx", "Dossier/d3.docx", "vieux.pdf"})

    def test_non_reconnu(self):
        for img in (bytes(1 << 20), os.urandom(1 << 20), b"", bytes(3) + b"-FVE-FS-" + bytes(8000)):
            r, diag, _ = self.fichiers(img)
            self.assertEqual((r, diag.systeme, diag.reparation), ({}, "", ()))
        self.assertIn("BitLocker", diag.message)

    def test_copies_de_formats_differents(self):
        """Deux copies de secours de formats différents : on lit celle qui a des fichiers, sans rien réparer."""
        img, (x, film, _) = fat32()[0], exfat()
        k = bytearray(x.ljust(len(img), b"\0"))
        k[:12 * 512] = bytes(12 * 512)
        k[6 * 512:7 * 512] = img[:512]
        r, diag, _ = self.fichiers(bytes(k))
        self.assertEqual((r["Été/film.mp4"], diag.systeme, diag.reparation), (film, "exFAT", ()))


class Reparation(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.sauve = os.path.join(self.t.name, "s.bin")

    def test_reparation(self):
        for img in (fat32()[0], exfat()[0]):
            casse = b"\x99" * 512 + img[512:]
            l = Memoire(casse)
            diag = s.diagnostiquer(l)[1]
            self.assertEqual(reparation.reparer(l, diag, self.sauve), diag.systeme)
            self.assertTrue(l.d == img)
            with open(self.sauve, "rb") as f:
                self.assertTrue(casse.startswith(f.read()))
            os.remove(self.sauve)

    def test_echec_annule(self):
        img = b"\x99" * 512 + exfat()[0][512:]
        l = Memoire(img, panne=1)
        with self.assertRaisesRegex(m.ErreurRecup, "état d'origine"):
            reparation.reparer(l, s.diagnostiquer(l)[1], self.sauve)
        self.assertTrue(l.d == img)

    def test_refus(self):
        img = exfat()[0]
        casse = Memoire(bytes(512) + img[512:])
        diag = s.diagnostiquer(casse)[1]
        for l, d in ((Memoire(img), diag), (Memoire(img), s.diagnostiquer(Memoire(img))[1]), (Memoire(fat32()[0]), diag)):
            with self.assertRaisesRegex(m.ErreurRecup, "a changé"):
                reparation.reparer(l, d, self.sauve)
            self.assertEqual(l.ecritures, 0)
        casse.illisibles = 1
        with self.assertRaisesRegex(m.ErreurRecup, "en panne"):
            reparation.reparer(casse, diag, self.sauve)
        self.assertEqual((casse.ecritures, os.listdir(self.t.name)), (0, []))
        if os.name == "nt":
            with self.assertRaisesRegex(m.ErreurRecup, "disque de Windows"):
                reparation.EcrivainVolume(os.environ.get("SystemDrive", "C:"))


if __name__ == "__main__":
    unittest.main()
