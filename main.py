"""RécupClé : interface graphique (PySide6)."""
import os
import sys
import time
import traceback

from PySide6.QtCore import QStandardPaths, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPalette
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar,
                               QPushButton, QRadioButton, QStackedWidget, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

import lecteurs
import moteur
import reparation
import systemes

STYLE = """
* { font-family: "Segoe UI Variable Text", "Segoe UI", "Noto Sans", sans-serif; font-size: 14px; color: #e6ebe9; }
QMainWindow, QMessageBox, QDialog { background: #14191b; }
QLabel#titre { font-size: 22px; font-weight: 600; }
QLabel#doux, QLabel#aide { color: #9fb0ac; }
QLabel#vide { color: #9fb0ac; font-size: 15px; }
QLabel#etape { font-size: 15px; font-weight: 600; }
QFrame#panneau { background: #1b2225; border-radius: 10px; }
QFrame#diagnostic { background: #2b2a1f; border: 1px solid #6b6235; border-radius: 10px; }
QFrame#choix { background: #1b2225; border: 1px solid #2d383b; border-radius: 10px; }
QFrame#choix[actif="true"] { border: 1px solid #4fc3a1; background: #1c2a29; }
QRadioButton { font-weight: 600; spacing: 9px; background: transparent; }
QPushButton { background: #283235; border: 1px solid #374447; border-radius: 7px; padding: 8px 15px; }
QPushButton:hover { background: #313d41; }
QPushButton:focus, QComboBox:focus, QLineEdit:focus { border: 1px solid #4fc3a1; }
QPushButton:disabled { color: #6c7a77; background: #1f2729; border-color: #2a3437; }
QPushButton#principal { background: #4fc3a1; border-color: #4fc3a1; color: #0d1f1a; font-weight: 600; }
QPushButton#principal:hover { background: #69d3b4; }
QPushButton#principal:focus { border: 2px solid #d5fff1; }
QPushButton#principal:disabled { background: #26413a; border-color: #26413a; color: #7f9a92; }
QComboBox, QLineEdit { background: #22292c; border: 1px solid #374447; border-radius: 7px; padding: 7px 10px; }
QComboBox::drop-down { border: 0; width: 24px; }
QComboBox QAbstractItemView { background: #22292c; border: 1px solid #374447; selection-background-color: #2f5a4e; }
QTreeWidget { background: #181e20; border: 1px solid #2d383b; border-radius: 10px; outline: 0; }
QTreeWidget::indicator { width: 12px; height: 12px; border: 2px solid #7f928e; border-radius: 4px; background: #14191b; }
QTreeWidget::indicator:checked { border-color: #4fc3a1; background: #4fc3a1; }
QTreeWidget::indicator:indeterminate { border-color: #4fc3a1; background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #14191b, stop:.34 #14191b, stop:.35 #4fc3a1, stop:.65 #4fc3a1, stop:.66 #14191b); }
QTreeWidget::item { padding: 4px 2px; }
QTreeWidget::item:selected { background: #263d38; }
QHeaderView::section { background: #1b2225; color: #9fb0ac; border: 0; border-bottom: 1px solid #2d383b; padding: 8px; }
QProgressBar { background: #22292c; border: 0; border-radius: 4px; max-height: 8px; min-height: 8px; }
QProgressBar::chunk { background: #4fc3a1; border-radius: 4px; }
QRadioButton::indicator { width: 12px; height: 12px; border-radius: 8px; border: 2px solid #8fa39e; background: #14191b; }
QRadioButton::indicator:checked { border: 2px solid #4fc3a1; background: qradialgradient(cx:.5, cy:.5, radius:.5, fx:.5, fy:.5, stop:0 #4fc3a1, stop:.55 #4fc3a1, stop:.7 #14191b, stop:1 #14191b); }
QRadioButton:disabled { color: #6c7a77; }
QRadioButton::indicator:disabled { border-color: #465553; }
QScrollBar { background: transparent; border: 0; }
QScrollBar:vertical { width: 12px; }
QScrollBar:horizontal { height: 12px; }
QScrollBar::handle { background: #3d4c4f; border-radius: 4px; margin: 2px; min-height: 30px; min-width: 30px; }
QScrollBar::handle:hover { background: #52666a; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: #22292c; color: #e6ebe9; border: 1px solid #374447; }
"""
COULEURS = {moteur.BON: "#6fd6a5", moteur.PROBABLE: "#d9c07a", moteur.ABIME: "#ec8f80", moteur.ECRASE: "#ec8f80",
            moteur.NON_LU: "#ec8f80"}
AIDE_ETAT = {moteur.BON: "Le début et la structure du fichier sont corrects.",
             moteur.PROBABLE: "Ce fichier ne peut pas être vérifié avant la copie. Ouvre-le après la récupération.",
             moteur.ABIME: "Le contenu ne correspond plus au fichier d'origine.",
             moteur.ECRASE: "Un autre fichier a été enregistré au même endroit.",
             moteur.NON_LU: "Fichier compressé, chiffré ou resté en ligne : l'application ne sait pas le lire."}


def taille_lisible(n):
    for u in ("octets", "Ko", "Mo", "Go"):
        if n < 1024 or u == "Go":
            return f"{n} octets" if u == "octets" else f"{n:.1f} {u}".replace(".", ",")
        n /= 1024


def date_lisible(d):
    t = time.localtime(d)
    return f"{t.tm_mday:02d}/{t.tm_mon:02d}/{t.tm_year}"


def nombre(n, mot):
    return f"{n:,} {mot}{'s' if n > 1 else ''}".replace(",", "\u202f")


class Tache(QThread):
    progres = Signal(object, str)
    fini = Signal(object)
    erreur = Signal(str)
    annulee = Signal()

    def __init__(self, travail, parent=None):
        super().__init__(parent)
        self.travail, self.stop, self._dernier = travail, False, None

    def _prog(self, part, texte):
        cle = (None if part is None else int(part * 500), texte if part is None else None)
        if cle != self._dernier:                 # évite d'inonder l'interface
            self._dernier = cle
            self.progres.emit(part, texte)

    def run(self):
        try:
            self.fini.emit(self.travail(self._prog, lambda: self.stop))
        except moteur.Annule:
            self.annulee.emit()
        except moteur.ErreurRecup as e:
            self.erreur.emit(str(e))
        except PermissionError:
            self.erreur.emit("Windows refuse l'accès à cet emplacement. Relance l'application en tant "
                             "qu'administrateur, ou choisis un autre dossier.")
        except FileNotFoundError:
            self.erreur.emit("Cet emplacement n'existe plus. La clé a peut-être été débranchée.")
        except Exception as e:
            traceback.print_exc()
            self.erreur.emit(f"Une erreur imprévue est survenue : {type(e).__name__} : {e}")


class Ligne(QTreeWidgetItem):
    """Ligne triée par ses valeurs réelles (taille, date), les dossiers en premier."""

    def __init__(self, textes, taille=0, date=0):
        super().__init__(textes)
        t = [x.lower() for x in textes] + [""] * (5 - len(textes))
        self.dossier = len(textes) == 1
        self.cles = (t[0], taille, t[2], date, t[4])

    def __lt__(self, autre):
        if self.dossier != autre.dossier:
            return self.dossier
        c = self.treeWidget().sortColumn() if self.treeWidget() else 0
        return self.cles[c] < autre.cles[c]


class Fenetre(QMainWindow):
    def __init__(self, lettre=None):
        super().__init__()
        self.setWindowTitle("RécupClé")
        self.resize(1080, 780)
        self.setMinimumSize(1020, 640)
        self.elements, self.feuilles, self.tache = [], [], None
        self.dossiers = {}                       # chemin : ligne de l'arbre
        self.masques = set()                     # numéros des fichiers cachés par la recherche ou le filtre
        self.en_analyse = False
        self.diag = None                         # (Diagnostic, source) de la dernière analyse d'un disque RAW
        self.illisibles, self._vue = set(), None
        self.source = None                       # source des résultats affichés : (genre, chemin)

        page = QWidget()
        self.setCentralWidget(page)
        v = QVBoxLayout(page)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(12)
        v.addWidget(self._texte("Récupérer les fichiers d'une clé USB", "titre"))
        v.addWidget(self._texte("L'analyse et la copie n'écrivent jamais rien sur la clé.", "doux"))

        # --- source
        h = QHBoxLayout()
        self.liste = QComboBox()
        self.liste.setAccessibleName("Clé à analyser")
        self.b_actualiser = QPushButton("Actualiser")
        self.b_dossier = QPushButton("Dossier…")
        self.b_dossier.setToolTip("Choisir un dossier, par exemple une copie de FOUND.000")
        self.b_image = QPushButton("Ouvrir une image…")
        self.b_image.setToolTip("Choisir une copie complète de clé (.img, .dd, .bin)")
        self.b_creer = QPushButton("Créer une image…")
        self.b_creer.setToolTip("Copier toute la clé dans un fichier du PC, puis travailler sur cette copie.\n"
                                "Conseillé si la clé est lente, se déconnecte ou affiche des erreurs.")
        h.addWidget(self.liste, 1)
        for b in (self.b_actualiser, self.b_dossier, self.b_image, self.b_creer):
            h.addWidget(b)
        v.addLayout(h)

        # --- type d'analyse
        h = QHBoxLayout()
        h.setSpacing(12)
        self.r_rapide = self._choix(h, "Clé vide ou fichiers cachés",
                                    "Fichiers .CHK ou masqués par un virus. Rapide.")
        self.r_profond = self._choix(h, "Fichiers supprimés ou clé formatée",
                                     "Lit toute la clé, secteur par secteur. Plus long.")
        self.r_raw = self._choix(h, "Disque RAW ou illisible",
                                 "Windows demande de formater. Retrouve les fichiers avec leurs noms.")
        groupe = QButtonGroup(self)
        groupe.addButton(self.r_raw)
        groupe.addButton(self.r_rapide), groupe.addButton(self.r_profond)
        self.b_analyser = QPushButton("Analyser")
        self.b_analyser.setObjectName("principal")
        self.b_analyser.setMinimumWidth(110)
        h.addWidget(self.b_analyser, 0, Qt.AlignVCenter)
        v.addLayout(h)

        # --- diagnostic d'un disque RAW
        self.zone_diag = QFrame()
        self.zone_diag.setObjectName("diagnostic")
        h = QHBoxLayout(self.zone_diag)
        self.t_diag = self._texte("", "aide")
        self.b_reparer = QPushButton("Réparer le disque…")
        h.addWidget(self.t_diag, 1), h.addWidget(self.b_reparer)
        self.zone_diag.hide()
        v.addWidget(self.zone_diag)

        # --- résultats
        h = QHBoxLayout()
        self.resume = self._texte("Résultats", "etape")
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Rechercher un nom")
        self.recherche.setClearButtonEnabled(True)
        self.recherche.setMaximumWidth(230)
        self.filtre = QComboBox()
        self.filtre.setAccessibleName("Filtrer par type")
        self.b_tout, self.b_rien = QPushButton("Tout cocher"), QPushButton("Tout décocher")
        h.addWidget(self.resume, 1)
        for x in (self.recherche, self.filtre, self.b_tout, self.b_rien):
            h.addWidget(x)
        v.addLayout(h)

        self.arbre = QTreeWidget()
        self.arbre.setHeaderLabels(["Nom", "Taille", "État", "Modifié le", "Origine"])
        self.arbre.setUniformRowHeights(True)
        self.arbre.setSortingEnabled(True)
        self.arbre.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.arbre.header().setStretchLastSection(False)
        for c, l in ((1, 100), (2, 110), (3, 110), (4, 215)):
            self.arbre.setColumnWidth(c, l)
        self.vide = self._texte("", "vide")
        self.vide.setAlignment(Qt.AlignCenter)
        self.pile = QStackedWidget()
        cadre = QFrame()
        cadre.setObjectName("panneau")
        QVBoxLayout(cadre).addWidget(self.vide)
        self.pile.addWidget(cadre), self.pile.addWidget(self.arbre)
        v.addWidget(self.pile, 1)

        # --- progression
        self.zone_prog = QWidget()
        h = QHBoxLayout(self.zone_prog)
        h.setContentsMargins(0, 0, 0, 0)
        g = QVBoxLayout()
        self.t_prog, self.barre = self._texte("", "doux"), QProgressBar()
        self.barre.setTextVisible(False)
        self.barre.setRange(0, 1000)
        g.addWidget(self.t_prog), g.addWidget(self.barre)
        self.b_annuler = QPushButton("Annuler")
        h.addLayout(g, 1), h.addWidget(self.b_annuler)
        self.zone_prog.hide()
        v.addWidget(self.zone_prog)

        # --- destination
        h = QHBoxLayout()
        self.dest = QLineEdit(os.path.normpath(os.path.join(
            QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or os.path.expanduser("~"), "RecupCle")))
        self.dest.setAccessibleName("Dossier de destination")
        self.b_dest = QPushButton("Changer…")
        self.b_recup = QPushButton("Récupérer")
        self.b_recup.setObjectName("principal")
        h.addWidget(self._texte("Enregistrer dans", "doux"))
        h.addWidget(self.dest, 1), h.addWidget(self.b_dest), h.addWidget(self.b_recup)
        v.addLayout(h)

        self.b_actualiser.clicked.connect(lambda: self.actualiser())
        self.b_dossier.clicked.connect(self.choisir_dossier)
        self.b_image.clicked.connect(self.choisir_image)
        self.b_creer.clicked.connect(self.creer_image)
        for r in (self.r_rapide, self.r_profond, self.r_raw):
            r.toggled.connect(self._maj_choix)
        self.b_reparer.clicked.connect(self.reparer)
        self.b_analyser.clicked.connect(self.analyser)
        self.b_annuler.clicked.connect(self.annuler)
        self.recherche.textChanged.connect(self.filtrer)
        self.filtre.currentIndexChanged.connect(self.filtrer)
        self.b_tout.clicked.connect(lambda: self.cocher(True))
        self.b_rien.clicked.connect(lambda: self.cocher(False))
        self.differe = QTimer(self)              # cocher un dossier modifie chaque fichier : un seul recalcul
        self.differe.setSingleShot(True)
        self.differe.timeout.connect(self._maj_selection)
        self.arbre.itemChanged.connect(lambda *_: self.differe.start(0))
        self.b_dest.clicked.connect(self.choisir_dest)
        self.b_recup.clicked.connect(self.recuperer)
        self.liste.currentIndexChanged.connect(self._maj_source)

        self.r_rapide.setChecked(True)
        self.actualiser(lettre)
        self.montrer([])
        self.vide.setText("Choisis ta clé et le type d'analyse, puis clique sur « Analyser ».")
        if lettre:
            self.r_profond.setChecked(True)

    def reprendre(self, lettre, action=""):
        """Reprend l'action demandée avant la relance en administrateur."""
        if self.liste.currentData() == ("disque", lettre) and lecteurs.est_admin():
            if action == "--raw":
                self.r_raw.setChecked(True)
            self.creer_image() if action == "--image" else self.analyser()
        else:
            self.vide.setText(f"La clé {lettre} n'est plus accessible. Rebranche-la, clique sur « Actualiser », "
                              "puis recommence.")

    # ---- construction
    def _texte(self, t, nom):
        l = QLabel(t)
        l.setObjectName(nom)
        l.setWordWrap(True)
        return l

    def _choix(self, h, titre, aide):
        f = QFrame()
        f.setObjectName("choix")
        g = QVBoxLayout(f)
        g.setContentsMargins(14, 11, 14, 11)
        r = QRadioButton(titre)
        g.addWidget(r)
        a = self._texte(aide, "aide")
        a.setIndent(25)
        g.addWidget(a)
        f.mousePressEvent = lambda _e: r.setChecked(True) if r.isEnabled() else None
        h.addWidget(f, 1)
        r.cadre = f
        return r

    def _maj_choix(self):
        for r in (self.r_rapide, self.r_profond, self.r_raw):
            r.cadre.setProperty("actif", r.isChecked())
            r.cadre.style().unpolish(r.cadre), r.cadre.style().polish(r.cadre)

    # ---- source
    def actualiser(self, lettre=None):
        garde = lettre or (self.liste.currentData() or (None, None))[1]
        autres = [(self.liste.itemText(i), self.liste.itemData(i)) for i in range(self.liste.count())
                  if self.liste.itemData(i) and self.liste.itemData(i)[0] != "disque"]
        self.liste.blockSignals(True)
        self.liste.clear()
        self.illisibles.clear()
        for d in lecteurs.disques():
            if d.systeme == "illisible":
                self.illisibles.add(d.lettre)
            detail = ("illisible par Windows" if d.systeme == "illisible" else
                      f"{taille_lisible(d.total - d.libre)} occupés sur {taille_lisible(d.total)}" if d.total
                      else "contenu illisible par Windows")
            self.liste.addItem(f"{d.nom} ({d.lettre})  ·  {'RAW' if d.systeme == 'illisible' else d.systeme}  ·  {detail}", ("disque", d.lettre))
        for t, d in autres:
            self.liste.addItem(t, d)
        if not self.liste.count():
            self.liste.addItem("Aucune clé détectée : branche-la, puis clique sur « Actualiser »", None)
        for i in range(self.liste.count()):
            if garde and (self.liste.itemData(i) or (0, 0))[1] == garde:
                self.liste.setCurrentIndex(i)
        self.liste.blockSignals(False)
        self._maj_source()

    def _ajouter(self, genre, chemin):
        for i in range(self.liste.count() - 1, -1, -1):
            if self.liste.itemData(i) in (None, (genre, chemin)):
                self.liste.removeItem(i)
        self.liste.addItem(chemin, (genre, chemin))
        self.liste.setCurrentIndex(self.liste.count() - 1)
        self._maj_source()

    def _maj_source(self):
        s, libre = self.liste.currentData(), self.tache is None
        genre = s[0] if s else None
        self.r_rapide.setEnabled(libre and genre != "image")
        self.r_profond.setEnabled(libre and genre != "dossier")
        self.r_raw.setEnabled(libre and genre != "dossier")
        if s != self._vue:                       # nouvelle source : propose l'analyse la plus adaptée
            self._vue = s
            if genre == "disque" and s[1] in self.illisibles:
                self.r_raw.setChecked(True)
        if genre == "image" and self.r_rapide.isChecked():
            self.r_profond.setChecked(True)
        elif genre == "dossier":
            self.r_rapide.setChecked(True)
        self._maj_choix()
        self.b_analyser.setEnabled(libre and s is not None)
        self.b_creer.setEnabled(libre and genre == "disque")
        self.b_reparer.setEnabled(libre)

    def choisir_dossier(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier à analyser")
        if d:
            self._ajouter("dossier", os.path.normpath(d))

    def choisir_image(self):
        f, _ = QFileDialog.getOpenFileName(self, "Image disque", "", "Images disque (*.img *.dd *.bin *.raw);;Tous les fichiers (*)")
        if f:
            self._ajouter("image", os.path.normpath(f))

    def choisir_dest(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de destination", self.dest.text())
        if d:
            self.dest.setText(os.path.normpath(d))

    # ---- tâches
    def _lancer(self, travail, suite):
        self.tache = t = Tache(travail, self)
        t.progres.connect(self._progres)
        t.fini.connect(lambda r: (self._terminer(), suite(r)))
        t.erreur.connect(lambda m: (self._terminer(), QMessageBox.warning(self, "RécupClé", m)))
        t.annulee.connect(self._terminer)
        self._occuper(True)
        t.start()

    def _lancer_analyse(self, travail, suite):
        """Cache les anciens résultats ; ils reviennent si l'analyse est annulée ou échoue."""
        self.en_analyse = True
        self.vide.setText("Analyse en cours…")
        self.pile.setCurrentIndex(0)
        self.zone_diag.hide()
        self._lancer(travail, suite)

    def _occuper(self, oui):
        self.zone_prog.setVisible(oui)
        self.b_annuler.setEnabled(True)
        self.t_prog.setText("Démarrage…")
        self.barre.setValue(0)
        for w in (self.liste, self.b_actualiser, self.b_dossier, self.b_image, self.b_creer, self.dest, self.b_dest, self.arbre,
                  self.b_tout, self.b_rien, self.recherche, self.filtre):
            w.setEnabled(not oui)
        self._maj_source()
        self._maj_selection()

    def _terminer(self):
        t, self.tache = self.tache, None
        if t:
            t.wait()
            t.deleteLater()
        if self.en_analyse:
            self.en_analyse = False
            self.vide.setText("L'analyse n'est pas allée au bout. Clique sur « Analyser » pour recommencer.")
            self.pile.setCurrentIndex(1 if self.elements else 0)
            self._maj_diag()
        self._occuper(False)

    def _progres(self, part, texte):
        self.barre.setRange(0, 0 if part is None else 1000)
        if part is not None:
            self.barre.setValue(int(part * 1000))
        self.t_prog.setText(texte)

    def annuler(self):
        if self.tache:
            self.tache.stop = True
            self.b_annuler.setEnabled(False)
            self.t_prog.setText("Annulation…")

    def closeEvent(self, e):
        if self.tache:
            if QMessageBox.question(self, "RécupClé", "Une opération est en cours. L'arrêter et quitter ?") != QMessageBox.Yes:
                e.ignore()
                return
            if self.tache:
                self.tache.stop = True
                self.tache.wait()
        e.accept()

    def _admin_ok(self, lettre, *options):
        """True si la clé peut être lue directement ; sinon propose de relancer l'application."""
        if lecteurs.est_admin():
            return True
        if QMessageBox.question(self, "Droits administrateur",
                                "Pour lire toute la clé, Windows demande les droits administrateur.\n\n"
                                "Relancer l'application avec ces droits ?") == QMessageBox.Yes:
            if lecteurs.relancer_admin("--cle", lettre, *options):
                self.close()
            else:
                QMessageBox.information(self, "RécupClé", "Windows n'a pas accordé les droits. Rien n'a été lancé.")
        return False

    # ---- image de la clé
    def creer_image(self):
        s = self.liste.currentData()
        if not s or s[0] != "disque" or not self._admin_ok(s[1], "--image"):
            return
        disques = {d.lettre: d for d in lecteurs.disques()}
        nom = moteur.propre(disques[s[1]].nom if s[1] in disques else "") or "Clé USB"
        dossier = self.dest.text().strip()
        if not os.path.isdir(dossier):
            dossier = os.path.dirname(dossier)
        f, _ = QFileDialog.getSaveFileName(self, "Enregistrer l'image de la clé", os.path.join(
            dossier, f"{nom} {time.strftime('%Y-%m-%d')}.img"), "Image disque (*.img)")
        if not f:
            return
        f = os.path.normpath(f)
        if not os.path.splitext(f)[1]:
            f += ".img"
            if os.path.exists(f) and QMessageBox.question(
                    self, "RécupClé", f"{os.path.basename(f)} existe déjà. Le remplacer ?") != QMessageBox.Yes:
                return
        if moteur.risque_destination(s, f, []):
            QMessageBox.warning(self, "RécupClé", "Enregistre l'image sur le PC, pas sur la clé : cela pourrait écraser "
                                                  "les fichiers que tu veux récupérer.")
            return
        cible = disques.get(os.path.splitdrive(os.path.realpath(f))[0].upper())

        def travail(p, a):
            l = ouvrir(s)
            try:
                return moteur.creer_image(l, f, p, a, cible.systeme if cible else "")
            finally:
                l.fermer()

        self._lancer(travail, self._image_creee)

    def _image_creee(self, r):
        self._ajouter("image", r["image"])
        t = ["L'image de la clé est créée. Tu peux débrancher la clé et travailler sur cette copie."]
        if r["illisibles"]:
            t.append(f"{nombre(r['illisibles'], 'secteur')} illisible{'s' if r['illisibles'] > 1 else ''} : "
                     "les fichiers à cet endroit seront abîmés. La clé est probablement en fin de vie, ne l'utilise plus.")
        if r["interrompu"]:
            t.append("Tu as arrêté le nouvel essai des zones illisibles. Le reste de la clé est bien copié.")
        m = QMessageBox(QMessageBox.Information, "RécupClé", "\n\n".join(t), parent=self)
        b = m.addButton("Analyser l'image", QMessageBox.AcceptRole)
        m.addButton("Plus tard", QMessageBox.RejectRole)
        m.exec()
        if m.clickedButton() is b:
            self.analyser()

    # ---- analyse
    def analyser(self):
        s = self.liste.currentData()
        if not s:
            return
        genre, chemin = s
        if self.r_rapide.isChecked():
            racine = chemin + "\\" if genre == "disque" else chemin
            self._lancer_analyse(lambda p, a: moteur.analyse_rapide(racine, p, a), lambda r: self._resultats(r, s, False))
            return
        raw = self.r_raw.isChecked()
        if genre == "disque" and not self._admin_ok(chemin, *(["--raw"] if raw else [])):
            return

        def travail(p, a):
            l = ouvrir(s)
            try:
                r = systemes.explorer(l, p, a) if raw else (moteur.analyse_profonde(l, p, a), None)
                return *r, l.illisibles
            finally:
                l.fermer()

        self._lancer_analyse(travail, lambda r: self._resultats(r[0], s, True, r[2], r[1]))

    def _maj_diag(self):
        self.zone_diag.setVisible(self.diag is not None)
        if self.diag:
            d, source = self.diag
            self.t_diag.setText(d.message)
            self.b_reparer.setVisible(bool(d.reparation) and source[0] == "disque")

    def reparer(self):
        d, source = self.diag
        lettre, dossier = source[1], self.dest.text().strip()
        if not os.path.isabs(dossier) or moteur.risque_destination(source, dossier, []):
            QMessageBox.information(self, "RécupClé", "Choisis d'abord un dossier de destination sur le PC : les secteurs "
                                                      "d'origine y seront sauvegardés.")
            return
        if QMessageBox.warning(
                self, "Réparer le disque",
                f"La réparation écrit sur le disque {lettre} : elle remplace son secteur de démarrage par la copie de "
                f"secours ({d.systeme}). Les fichiers ne sont pas touchés, mais aucune réparation n'est sans risque.\n\n"
                "As-tu déjà récupéré tes fichiers importants, ou créé une image du disque ?\n\n"
                "Réparer maintenant ?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        sauvegarde = os.path.join(dossier, f"Secteurs d'origine {lettre[0]} {time.strftime('%Y-%m-%d %Hh%Mm%S')}.bin")

        def travail(p, _a):
            p(None, "Réparation du disque. Ne le débranche pas.")
            e = reparation.EcrivainVolume(lettre)
            try:
                return reparation.reparer(e, d, sauvegarde)
            finally:
                e.fermer()

        self._lancer(travail, lambda systeme: self._repare(lettre, systeme, sauvegarde))
        self.b_annuler.setEnabled(False)         # quelques secteurs : rien à interrompre au milieu

    def _repare(self, lettre, systeme, sauvegarde):
        self.diag = None
        self._maj_diag()
        self.actualiser()
        QMessageBox.information(
            self, "RécupClé", f"Le secteur de démarrage {systeme} du disque {lettre} est réparé et contrôlé.\n\n"
            "Débranche le disque, rebranche-le, puis ouvre-le dans Windows. S'il est encore illisible, d'autres parties "
            f"sont abîmées : récupère tes fichiers, puis formate-le.\n\nSecteurs d'origine gardés dans :\n{sauvegarde}")

    def _resultats(self, elements, source, profond, illisibles=0, diag=None):
        self.source, self.diag = source, (diag, source) if diag else None
        self._maj_diag()
        self.montrer(elements)
        if not elements:
            self.vide.setText(
                "Aucun fichier trouvé dans les dossiers de ce disque.\n\nEssaie l'analyse « Fichiers supprimés ou clé "
                "formatée »." if diag else
                "Aucun fichier récupérable trouvé.\n\nSi la clé a subi un formatage complet (et non rapide), "
                "son contenu a été effacé pour de bon." if profond else
                "Aucun fichier .CHK ni fichier masqué trouvé.\n\nSi les fichiers ont été supprimés ou la clé formatée, "
                "essaie l'autre analyse.")
        suspects = sum(e.suspect for e in elements)
        notes = []
        if suspects:
            notes.append(f"{nombre(suspects, 'programme')} suspect{'s' if suspects > 1 else ''} : décoché par sécurité. "
                         "Lance une analyse antivirus de ton PC et de la clé.")
        if illisibles:
            notes.append(f"{nombre(illisibles, 'secteur')} illisible{'s' if illisibles > 1 else ''} : la clé est "
                         "probablement en fin de vie. Récupère tes fichiers sans tarder.")
        if notes:
            QMessageBox.warning(self, "À savoir", "\n\n".join(notes))

    def montrer(self, elements):
        self.elements, self.feuilles, self.masques = elements, [], set()
        a = self.arbre
        a.blockSignals(True)
        a.setUpdatesEnabled(False)
        a.setSortingEnabled(False)
        a.clear()
        # L'arbre est construit à part puis ajouté d'un bloc : bien plus rapide avec des milliers de fichiers.
        premiers, dossiers = [], {}
        self.dossiers = dossiers

        def ranger(it, ch):
            if not ch:
                premiers.append(it)
                return
            if ch not in dossiers:
                parent, _, nom = ch.rpartition("/")
                d = dossiers[ch] = Ligne([nom])
                d.setFlags(d.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
                d.setCheckState(0, Qt.Unchecked)
                ranger(d, parent)
            dossiers[ch].addChild(it)

        # Valeurs communes à toutes les lignes, préparées une seule fois.
        options = (Ligne([""]).flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsAutoTristate
        droite = Qt.AlignRight | Qt.AlignVCenter
        couleurs = {k: QColor(c) for k, c in COULEURS.items()}
        rouge, clair = QColor("#ec8f80"), QColor("#e6ebe9")
        for e in elements:
            parent, _, nom = e.chemin.rpartition("/")
            etat = "Suspect" if e.suspect else e.etat
            date = date_lisible(e.date) if e.date else ""
            it = Ligne([nom, taille_lisible(e.taille), etat, date, e.origine], e.taille, e.date or 0)
            it.setTextAlignment(1, droite)
            it.setForeground(2, rouge if e.suspect else couleurs.get(e.etat, clair))
            it.setToolTip(0, e.chemin)
            it.setToolTip(2, "Programme ou raccourci, souvent utilisé par les virus de clé USB." if e.suspect
                          else AIDE_ETAT.get(e.etat, ""))
            it.setFlags(options)
            it.setCheckState(0, Qt.Checked if e.coche else Qt.Unchecked)
            ranger(it, parent)
            self.feuilles.append(it)
        a.addTopLevelItems(premiers)
        a.header().setSortIndicator(0, Qt.AscendingOrder)
        a.setSortingEnabled(True)                # trie selon l'indicateur
        if len(elements) < 300:
            a.expandAll()
        else:
            a.expandToDepth(0)
        a.setUpdatesEnabled(True)
        a.blockSignals(False)
        self.filtre.blockSignals(True)
        self.filtre.clear()
        self.filtre.addItem("Tous les types", None)
        for x in sorted({e.ext for e in elements if e.ext and len(e.ext) < 8}):
            self.filtre.addItem("." + x, x)
        self.filtre.blockSignals(False)
        self.recherche.clear()
        self.pile.setCurrentIndex(1 if elements else 0)
        self._maj_selection()

    def filtrer(self):
        mot, ext = self.recherche.text().lower().strip(), self.filtre.currentData()
        self.arbre.setUpdatesEnabled(False)
        masques, visibles = set(), set()
        for i, e in enumerate(self.elements):
            if (mot and mot not in e.chemin.lower()) or (ext and e.ext != ext):
                masques.add(i)
            else:
                ch = e.chemin.rpartition("/")[0]
                while ch and ch not in visibles:
                    visibles.add(ch)
                    ch = ch.rpartition("/")[0]
        for i in masques ^ self.masques:         # seulement les lignes qui changent
            self.feuilles[i].setHidden(i in masques)
        self.masques = masques
        for ch, it in self.dossiers.items():
            it.setHidden(ch not in visibles)
        if mot:
            self.arbre.expandAll()
        self.arbre.setUpdatesEnabled(True)
        self._maj_selection()

    def cocher(self, oui):
        """Agit sur les fichiers affichés ; « Tout cocher » laisse de côté suspects et fichiers perdus."""
        modele = self.arbre.model()              # sans cela, chaque case recalcule tout son dossier
        modele.blockSignals(True)
        for i, (it, e) in enumerate(zip(self.feuilles, self.elements)):
            if i not in self.masques:
                it.setCheckState(0, Qt.Checked if oui and e.coche else Qt.Unchecked)
        modele.blockSignals(False)
        self.arbre.viewport().update()
        self._maj_selection()

    def selection(self):
        """Fichiers cochés et affichés : on ne récupère jamais un fichier caché par le filtre."""
        return [e for i, (it, e) in enumerate(zip(self.feuilles, self.elements))
                if i not in self.masques and it.checkState(0) == Qt.Checked]

    def _maj_selection(self):
        s, libre = [] if self.en_analyse else self.selection(), self.tache is None
        t = "Résultats"
        if self.elements and not self.en_analyse:
            t = f"{nombre(len(self.elements), 'fichier')} trouvé{'s' if len(self.elements) > 1 else ''}"
            if self.masques:
                t += f", {nombre(len(self.elements) - len(self.masques), 'affiché')}"
        self.resume.setText(t)
        self.b_recup.setToolTip("Seuls les fichiers cochés et affichés sont récupérés." if self.masques else "")
        self.b_recup.setText(f"Récupérer {nombre(len(s), 'fichier')} ({taille_lisible(sum(e.taille for e in s))})"
                             if s else "Récupérer")
        self.b_recup.setEnabled(libre and bool(s))
        for w in (self.recherche, self.filtre, self.b_tout, self.b_rien):
            w.setEnabled(libre and bool(self.elements))

    # ---- récupération
    def recuperer(self):
        s, d, src = self.selection(), self.dest.text().strip(), self.source
        if not d or not os.path.isabs(d):
            QMessageBox.information(self, "RécupClé", "Choisis d'abord un dossier de destination.")
            return
        risque = moteur.risque_destination(src, d, lecteurs.disques())
        if risque == "interdit":
            QMessageBox.warning(self, "RécupClé", "Choisis un autre dossier, sur le PC. Enregistrer sur la clé ou dans le "
                                                  "dossier analysé pourrait écraser les fichiers que tu veux récupérer.")
            return
        if risque == "confirmer" and QMessageBox.question(
                self, "Même disque",
                "La destination est sur le même disque que les fichiers analysés. Si c'est le disque à récupérer, "
                "la copie pourrait écraser les fichiers perdus.\n\nContinuer seulement si c'est un disque du PC "
                "sans fichiers à récupérer ?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        risques = [e for e in s if e.suspect]
        if risques and QMessageBox.question(
                self, "Programmes suspects",
                f"Tu as coché {nombre(len(risques), 'programme')} qui peuvent contenir un virus. Ils seront copiés avec "
                "l'extension .suspect pour ne pas s'ouvrir par erreur.\n\nContinuer ?") != QMessageBox.Yes:
            return

        def travail(p, a):
            l = ouvrir(src) if any(e.source[0] in ("brut", "morceaux") for e in s) else None
            try:
                return moteur.recuperer(s, d, l, p, a)
            finally:
                if l:
                    l.fermer()

        self._lancer(travail, self._bilan)

    def _bilan(self, r):
        b = r["bilan"]
        t = ["Copie annulée." if r["annule"] else "Récupération terminée.", ""]
        for etat, mot in ((moteur.BON, "vérifié et complet"), (moteur.PROBABLE, "copié, à vérifier en l'ouvrant"),
                          (moteur.ABIME, "abîmé"), ("Échec", "non copié")):
            if b.get(etat):
                t.append(f"•  {nombre(b[etat], 'fichier')} : {mot}")
        t += ["", "Le détail est dans Rapport.csv. Ne formate pas la clé avant d'avoir ouvert tes fichiers importants."]
        m = QMessageBox(QMessageBox.Information, "RécupClé", "\n".join(t), parent=self)
        ouvrir_d = m.addButton("Ouvrir le dossier", QMessageBox.AcceptRole)
        m.addButton("Fermer", QMessageBox.RejectRole)
        m.exec()
        if m.clickedButton() is ouvrir_d:
            QDesktopServices.openUrl(QUrl.fromLocalFile(r["dossier"]))


def ouvrir(source):
    genre, chemin = source
    return moteur.LecteurVolume(chemin) if genre == "disque" else moteur.LecteurFichier(chemin)


def palette():
    p = QPalette()
    for role, c in ((QPalette.Window, "#5d7572"), (QPalette.Base, "#222b2d"), (QPalette.AlternateBase, "#1b2225"),
                    (QPalette.Button, "#283235"), (QPalette.Text, "#e6ebe9"), (QPalette.WindowText, "#e6ebe9"),
                    (QPalette.ButtonText, "#e6ebe9"), (QPalette.PlaceholderText, "#8b9a97"),
                    (QPalette.Highlight, "#2f5a4e"), (QPalette.HighlightedText, "#ffffff")):
        p.setColor(role, QColor(c))
    return p


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("RécupClé")
    app.setStyle("Fusion")
    app.setPalette(palette())
    app.setStyleSheet(STYLE)
    a = sys.argv
    lettre = a[a.index("--cle") + 1] if "--cle" in a[:-1] else None
    f = Fenetre(lettre)
    f.show()
    if lettre:
        QTimer.singleShot(0, lambda: f.reprendre(lettre, next((x for x in ("--image", "--raw") if x in a), "")))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
