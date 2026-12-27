"""Tests de l'interface, sans fenêtre visible ni vraie clé."""
import os
import sys
import time
import unittest
from unittest import mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402
import lecteurs  # noqa: E402
import main  # noqa: E402
import moteur as m  # noqa: E402

app = QApplication.instance() or QApplication([])


def element(chemin, etat=m.BON, taille=10, date=None, suspect=False):
    return m.Element(chemin, taille, etat, "", ("fichier", "x"), date, suspect)


class Interface(unittest.TestCase):
    def setUp(self):
        cle = lecteurs.Disque("E:", "CLE", "FAT32", 100, 50, True)
        for cible, nom, valeur in ((lecteurs, "disques", lambda: [cle]), (lecteurs, "est_admin", lambda: True),
                                   (QMessageBox, "warning", mock.Mock())):
            p = mock.patch.object(cible, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        self.f = main.Fenetre()
        self.f.montrer([element("Photos/a.jpg"), element("Photos/b.png"), element("Travail/c.pdf"),
                        element("Travail/perdu.pdf", m.ECRASE), element("virus.exe", m.PROBABLE, suspect=True)])

    def noms(self):
        return {e.chemin for e in self.f.selection()}

    def attendre(self):
        fin = time.time() + 10
        while self.f.tache and time.time() < fin:
            app.processEvents()
            time.sleep(.005)
        self.assertIsNone(self.f.tache)

    def test_filtre_et_selection(self):
        f = self.f
        self.assertEqual(self.noms(), {"Photos/a.jpg", "Photos/b.png", "Travail/c.pdf"})
        f.filtre.setCurrentIndex(f.filtre.findData("jpg"))
        self.assertEqual(self.noms(), {"Photos/a.jpg"})
        self.assertIn("1 fichier ", f.b_recup.text())
        self.assertIn("1 affiché", f.resume.text())
        self.assertTrue(f.dossiers["Travail"].isHidden())
        self.assertFalse(f.dossiers["Photos"].isHidden())
        f.cocher(False)
        self.assertFalse(f.b_recup.isEnabled())
        f.filtre.setCurrentIndex(0)                # les cases cachées n'ont pas été modifiées
        self.assertEqual(self.noms(), {"Photos/b.png", "Travail/c.pdf"})
        self.assertFalse(f.dossiers["Travail"].isHidden())
        f.recherche.setText("introuvable")
        self.assertEqual(self.noms(), set())

    def test_cocher_met_a_jour_les_dossiers(self):
        d = self.f.dossiers
        self.f.cocher(False)
        self.assertEqual(d["Photos"].checkState(0), Qt.Unchecked)
        self.f.cocher(True)
        self.assertEqual(d["Photos"].checkState(0), Qt.Checked)
        self.assertEqual(d["Travail"].checkState(0), Qt.PartiallyChecked)

    def test_tri(self):
        self.f.montrer([element("b", taille=9, date=1.7e9), element("a", taille=100, date=1.6e9), element("D/x")])

        def ordre(colonne):
            self.f.arbre.sortByColumn(colonne, Qt.AscendingOrder)
            return [self.f.arbre.topLevelItem(i).text(0) for i in range(3)]
        self.assertEqual([ordre(0), ordre(1), ordre(3)], [["D", "a", "b"], ["D", "b", "a"], ["D", "a", "b"]])

    def test_anciens_resultats_pendant_analyse(self):
        f = self.f

        def verifier_cache():
            self.assertEqual(f.pile.currentIndex(), 0)
            self.assertEqual((f.resume.text(), f.b_recup.text()), ("Résultats", "Récupérer"))

        def bloque(_r, _p, annule):
            while not annule():
                time.sleep(.005)
            raise m.Annule
        with mock.patch.object(m, "analyse_rapide", bloque):
            f.analyser()
            verifier_cache()
            f.annuler()
            self.attendre()
        self.assertEqual((f.pile.currentIndex(), len(f.selection())), (1, 3))       # annulé : ils reviennent
        with mock.patch.object(m, "analyse_rapide", mock.Mock(side_effect=m.ErreurRecup("x"))):
            f.analyser()
            self.attendre()
        self.assertEqual((f.pile.currentIndex(), len(f.elements)), (1, 5))
        with mock.patch.object(m, "analyse_rapide", lambda *_: [element("neuf.pdf")]):
            f.analyser()
            self.attendre()
        self.assertEqual(self.noms(), {"neuf.pdf"})

    def test_reprise_apres_relance_admin(self):
        f = main.Fenetre("E:")
        with mock.patch.object(f, "_lancer_analyse") as lancer:
            f.reprendre("E:")
            lancer.assert_called_once()
            self.assertTrue(f.r_profond.isChecked())
            lancer.reset_mock()
            f.reprendre("F:")                      # clé débranchée entre-temps : pas une autre à sa place
            with mock.patch.object(lecteurs, "est_admin", lambda: False):
                f.reprendre("E:")
            lancer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
