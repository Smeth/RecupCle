import errno
import os
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(ICI), ICI]
import fausse_cle as fc  # noqa: E402
import lecteurs  # noqa: E402
import moteur as m  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)

    def profonde(self, img):
        p = os.path.join(self.t.name, "cle.img")
        with open(p, "wb") as f:
            f.write(img)
        l = m.LecteurFichier(p)
        self.addCleanup(l.fermer)
        return l, {e.chemin: e for e in m.analyse_profonde(l)}

    def contenu(self, l, e):
        return l.lire(e.source[1], e.taille)


class Supprimes(Base):
    def test_supprimes_avec_noms(self):
        c = fc.Cle()
        c.dossier("Photos été")
        A, B = fc.docx(), fc.jpg()
        c.fichier(fc.pdf(), "gardé.pdf")
        a = c.fichier(A, "Rapport très important 2025.docx")
        b = c.fichier(B, "Photos été", "plage.jpg")
        c.prochaine = 66000                        # position au-delà de 65 535
        G = fc.pdf(graine=9)
        g = c.fichier(G, "loin.pdf")
        for r in (a, b, g):
            c.supprimer(r)
        l, r = self.profonde(c.image())
        self.assertEqual(set(r), {"Rapport très important 2025.docx", "Photos été/plage.jpg", "loin.pdf"})
        for n, d in (("Rapport très important 2025.docx", A), ("Photos été/plage.jpg", B), ("loin.pdf", G)):
            self.assertEqual(self.contenu(l, r[n]), d)
            self.assertEqual(r[n].etat, m.BON)

    def test_dossier_supprime(self):
        c = fc.Cle()
        d = c.dossier("Compta")
        c.dossier("Compta", "2025")
        f = c.fichier(fc.docx(), "Compta", "2025", "bilan.docx")
        c.supprimer(f), c.supprimer(d)
        _, r = self.profonde(c.image())
        self.assertIn("Compta/2025/bilan.docx", r)

    def test_ecrase_signale(self):
        c = fc.Cle()
        f = c.fichier(fc.docx(), "vieux.docx")
        c.supprimer(f)
        c.prochaine = f[2][0]
        c.fichier(fc.png(), "nouveau.png")
        _, r = self.profonde(c.image())
        self.assertEqual(r["vieux.docx"].etat, m.ECRASE)
        self.assertFalse(r["vieux.docx"].coche)


class Formatee(Base):
    def cle(self, **k):
        c = fc.Cle(**k)
        self.f = {"A": fc.docx(), "B": fc.png(), "C": fc.mp4(), "D": fc.pdf()}
        c.dossier("Travail"), c.dossier("Travail", "Vidéos")
        c.fichier(self.f["D"], "racine.pdf")
        c.fichier(self.f["A"], "Travail", "lettre.docx")
        c.fichier(self.f["B"], "Travail", "logo.png")
        c.fichier(self.f["C"], "Travail", "Vidéos", "film.mp4")
        return c

    def verifier(self, img):
        l, r = self.profonde(img)
        d = {self.contenu(l, e): n for n, e in r.items()}
        self.assertEqual(len(r), 4, list(r))
        self.assertEqual(d[self.f["A"]], "Dossier 1 (nom perdu)/lettre.docx")
        self.assertEqual(d[self.f["C"]], "Dossier 1 (nom perdu)/Vidéos/film.mp4")
        self.assertEqual(d[self.f["D"]], "Fichiers sans nom/PDF/pdf_00001.pdf")

    def test_formatage_rapide(self):
        c = self.cle()
        c.formater()
        self.verifier(c.image())

    def test_formatage_autre_systeme(self):
        img = bytearray(self.cle().image())
        img[:200000] = bytes(200000)               # plus aucune structure FAT au début
        self.verifier(bytes(img))

    def test_formatage_complet(self):
        c = self.cle()
        self.assertEqual(self.profonde(bytes(len(c.image())))[1], {})


class Rapide(Base):
    def test_chk(self):
        """Imite chkdsk : chaque chaîne perdue devient un FILEnnnn.CHK dans l'ordre du disque."""
        c = fc.Cle(g=4096, grappes=70000)
        A, B = fc.docx(), fc.docx(graine=8)
        refs = [c.dossier("Bureau"), c.dossier("Bureau", "\u200d"), c.fichier(A, "Bureau", "un.docx"),
                c.fichier(B, "Bureau", "\u200d", "deux.docx"), c.fichier(b"MZ" + bytes(900), "Bureau", "\u200d", "MSBuild.EXE")]
        f = os.path.join(self.t.name, "FOUND.000")
        os.mkdir(f)
        for i, (_, _, cs) in enumerate(sorted(refs, key=lambda r: r[2][0])):
            with open(os.path.join(f, f"FILE{i:04d}.CHK"), "wb") as h:
                h.write(b"".join(c.img[c.pos(x):c.pos(x) + c.g] for x in cs))
        r = {e.chemin: e for e in m.analyse_rapide(self.t.name)}
        k = "Dossier 1 (nom perdu)/Contenu des dossiers invisibles/"
        self.assertEqual(set(r), {"Dossier 1 (nom perdu)/un.docx", k + "deux.docx", k + "MSBuild.EXE"})
        self.assertTrue(r[k + "MSBuild.EXE"].suspect)
        b = m.recuperer([e for e in r.values() if e.coche], os.path.join(self.t.name, "sortie"))
        self.assertEqual(b["bilan"], {m.BON: 2})
        with open(os.path.join(b["dossier"], "Dossier 1 (nom perdu)", "un.docx"), "rb") as h:
            self.assertEqual(h.read(), A)

    def test_dossier_invisible(self):
        d = os.path.join(self.t.name, "\u200d", "\u202c")
        os.makedirs(d)
        for p in (os.path.join(d, "cv.pdf"), os.path.join(self.t.name, "normal.txt")):
            with open(p, "wb") as f:
                f.write(b"x")
        self.assertEqual([e.chemin for e in m.analyse_rapide(self.t.name)], ["Contenu des dossiers invisibles/cv.pdf"])


class Image(Base):
    PAS = 1 << 20

    def lecteur(self, mauvais=(), capricieux=(), mort=None):
        """Fausse clé de 3 Mo et quelques ; mauvais : positions toujours illisibles, capricieux : au premier essai."""
        d = os.urandom(3 * self.PAS + 1536)
        rates = set(capricieux)

        class L(m.Lecteur):
            def _lire(self, p, n):
                if mort is not None and p + n > mort:
                    raise m.ErreurRecup("La clé a été débranchée pendant la lecture.")
                if any(p <= x < p + n for x in mauvais):
                    raise OSError
                for x in list(rates):
                    if p <= x < p + n:
                        rates.discard(x)
                        raise OSError
                return d[p:p + n]
        self.cible = os.path.join(self.t.name, "clé.img")
        return L(len(d)), d

    def lire(self, nom="clé.img"):
        with open(os.path.join(self.t.name, nom), "rb") as f:
            return f.read()

    def test_copie_identique(self):
        l, d = self.lecteur(capricieux=[self.PAS + 5])
        r = m.creer_image(l, self.cible)
        self.assertEqual((self.lire() == d, r["illisibles"], os.listdir(self.t.name)), (True, 0, ["clé.img"]))

    def test_secteur_illisible(self):
        l, d = self.lecteur(mauvais=[self.PAS + 512])
        r = m.creer_image(l, self.cible)
        attendu = d[:self.PAS + 512] + bytes(512) + d[self.PAS + 1024:]
        self.assertEqual((self.lire() == attendu, r["illisibles"], r["interrompu"]), (True, 1, False))

    def test_annulation(self):
        l, d = self.lecteur(mauvais=[5])
        with self.assertRaises(m.Annule):
            m.creer_image(l, self.cible, annule=lambda: True)
        self.assertEqual(os.listdir(self.t.name), [])
        etape = []                                 # pendant le second passage, l'image est gardée
        r = m.creer_image(l, self.cible, lambda p, t: etape.append(p), lambda: bool(etape) and etape[-1] >= .7)
        self.assertEqual((r["interrompu"], r["illisibles"]), (True, 2048))
        self.assertTrue(self.lire() == bytes(self.PAS) + d[self.PAS:])

    def test_cle_debranchee(self):
        l, d = self.lecteur(mort=2 * self.PAS)
        for nom in ("clé (incomplète).img", "clé (incomplète 2).img"):
            with self.assertRaisesRegex(m.ErreurRecup, "débranchée"):
                m.creer_image(l, self.cible)
            self.assertTrue(self.lire(nom) == d[:2 * self.PAS])
        self.assertEqual(len(os.listdir(self.t.name)), 2)

    def test_destination_impossible(self):
        l, _ = self.lecteur()
        with mock.patch.object(m.shutil, "disk_usage", return_value=mock.Mock(free=1000)), \
             self.assertRaisesRegex(m.ErreurRecup, "pas assez de place"):
            m.creer_image(l, self.cible)
        l.taille = 1 << 32
        with self.assertRaisesRegex(m.ErreurRecup, "FAT32"):
            m.creer_image(l, self.cible, systeme="FAT32")
        self.assertEqual(os.listdir(self.t.name), [])


class Copie(Base):
    def test_abime_doublon_annulation(self):
        s = os.path.join(self.t.name, "s")
        d = bytearray(fc.docx())
        d[5000:5100] = bytes(100)
        with open(s, "wb") as f:
            f.write(d)
        e = m.Element("a/b.docx", len(d), m.BON, "", ("fichier", s))
        b = m.recuperer([e, e], os.path.join(self.t.name, "o"))
        self.assertEqual(b["bilan"], {m.ABIME: 2})
        self.assertTrue(os.path.exists(os.path.join(b["dossier"], "a", "b (2).docx")))
        b = m.recuperer([e], os.path.join(self.t.name, "o"), annule=lambda: True)
        self.assertTrue(b["annule"])

    def test_controle_de_chaque_type(self):
        for ext, d in (("docx", fc.docx()), ("pdf", fc.pdf()), ("png", fc.png()), ("jpg", fc.jpg()), ("mp4", fc.mp4())):
            for contenu, attendu in ((d, m.BON), (d[:len(d) // 2], m.ABIME)):
                p = os.path.join(self.t.name, "x." + ext)
                with open(p, "wb") as f:
                    f.write(contenu)
                self.assertEqual(m.controler(p, ext), attendu, ext)

    def test_disque_plein(self):
        s = os.path.join(self.t.name, "s")
        with open(s, "wb") as f:
            f.write(fc.docx())
        e = m.Element("b.docx", os.path.getsize(s), m.BON, "", ("fichier", s))

        def ouvrir(pleins):
            def f(chemin, mode="r", **k):
                h = open(chemin, mode, **k)
                if "w" in mode and str(chemin).endswith(pleins):
                    h.close()                    # le fichier existe déjà quand l'écriture échoue
                    raise OSError(errno.ENOSPC, "No space left on device")
                return h
            return f
        for i, (pleins, message, restes) in enumerate((
                (("b.docx", "Rapport.csv"), "est plein.", {"Rapport.csv"}),
                (("b.docx",), "est plein.", {"Rapport.csv"}),
                (("Rapport.csv",), "rapport n'a pas pu", {"b.docx", "Rapport.csv"}))):
            o = os.path.join(self.t.name, f"o{i}")
            with mock.patch.object(m, "open", ouvrir(pleins), create=True), \
                 self.assertRaisesRegex(m.ErreurRecup, message):
                m.recuperer([e], o)
            self.assertEqual(set(os.listdir(os.path.join(o, os.listdir(o)[0]))), restes)

    def test_destination_sur_la_source(self):
        source, ailleurs = os.path.join(self.t.name, "FOUND.000"), os.path.join(self.t.name, "Recup")
        lettre = os.path.splitdrive(os.path.realpath(self.t.name))[0]

        def disque(amovible):
            return [lecteurs.Disque(lettre, "", "FAT32", 0, 0, amovible)]
        for genre in ("dossier", "image"):
            s = (genre, source)
            self.assertEqual(m.risque_destination(s, ailleurs, disque(True)), "interdit")
            self.assertEqual(m.risque_destination(s, ailleurs, disque(False)), "confirmer")
            dur_usb = lecteurs.Disque(lettre, "", "NTFS", 0, 0, False, True)
            self.assertEqual(m.risque_destination(s, ailleurs, [dur_usb]), "interdit")
            self.assertIsNone(m.risque_destination(s, ailleurs, []))             # copie sur le disque de Windows
            self.assertEqual(m.risque_destination(s, os.path.join(source, "x"), []), "interdit")
        if os.name == "nt":
            self.assertEqual(m.risque_destination(("disque", lettre), ailleurs, []), "interdit")
            autre = "Y:" if lettre.upper() != "Y:" else "X:"
            self.assertIsNone(m.risque_destination(("dossier", autre + "\\FOUND.000"), ailleurs, disque(True)))

    def test_noms_dangereux(self):
        self.assertEqual(m.chemin_propre(["..", "a/b", "con.txt", "x. "]), "Contenu des dossiers invisibles/a_b/_con.txt/x")

    def test_secteur_illisible(self):
        class L(m.Lecteur):
            def _lire(self, p, n):
                if p <= 5120 < p + n:
                    raise OSError
                return b"\1" * n
        l = L(20000)
        d = l.lire(0, 20000)
        self.assertEqual((len(d), d.count(0), l.illisibles), (20000, 512, 1))


if __name__ == "__main__":
    unittest.main()
