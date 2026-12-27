"""RécupClé : interface graphique (PySide6)."""
import os
import sys
import time
import traceback

from PySide6.QtCore import QBuffer, QByteArray, QRectF, QSize, QStandardPaths, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QImage, QImageReader, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressBar,
                               QPushButton, QRadioButton, QScrollArea, QSplitter, QStackedWidget, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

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
QScrollArea, QWidget#page { background: transparent; border: 0; }
QLabel#question { font-size: 17px; font-weight: 600; }
QLabel#nom { font-size: 15px; font-weight: 600; }
QLabel#alerte { color: #d9c07a; }
QLabel#image { background: #14191b; border-radius: 6px; color: #9fb0ac; }
QFrame#attente { border: 1px dashed #46575a; border-radius: 10px; }
QPushButton#plat { background: transparent; border: 1px solid transparent; color: #7fd6bd; padding: 6px 8px; }
QPushButton#plat:hover { color: #a9ecd9; }
QPushButton#plat:focus { border: 1px solid #4fc3a1; }
QPushButton#plat:disabled { color: #6c7a77; }
QPushButton#plat::menu-indicator { width: 0; }
QPushButton#famille { border-radius: 16px; padding: 6px 14px; background: transparent; }
QPushButton#famille:hover { background: #283235; }
QPushButton#famille:checked { background: #234a40; border-color: #4fc3a1; }
QProgressBar#jauge { max-height: 6px; min-height: 6px; border-radius: 3px; background: #2d383b; }
QProgressBar#jauge::chunk { background: #7f928e; border-radius: 3px; }
QMenu { background: #22292c; border: 1px solid #374447; padding: 4px; }
QMenu::item { padding: 7px 18px; border-radius: 5px; }
QMenu::item:selected { background: #2f5a4e; }
QSplitter::handle { background: transparent; }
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


FAMILLES = {
    "Photos": "jpg jpeg jfif png gif webp bmp heic heif tif tiff raw cr2 cr3 nef arw dng psd svg",
    "Documents": "pdf doc docx docm dot dotx xls xlsx xlsm xlt xltx ppt pptx pptm pps ppsx pot potx odt ods odp odg "
                 "rtf txt csv md epub msg pub",
    "Vidéos": "mp4 mov avi mkv 3gp m4v wmv mts m2ts webm mpg mpeg flv",
    "Musique": "mp3 wav m4a flac ogg opus aac wma",
}
FAMILLE = {x: f for f, l in FAMILLES.items() for x in l.split()}
IMAGES = {"jpg", "jpeg", "jfif", "png", "gif", "webp", "bmp"}
TEXTES = {"txt", "csv", "md", "log", "ini", "json", "xml"}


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


def duree_lisible(s):
    if s < 60:
        return "moins d'une minute"
    m = round(s / 60)
    return f"environ {m} min" if m < 60 else f"environ {m // 60} h {m % 60:02d}"


class Apercu(QThread):
    """Lit le début d'un fichier trouvé, sans bloquer la fenêtre si la clé est lente."""
    pret = Signal(int, object)
    COTE, MAXI = 640, 60 << 20

    def __init__(self, jeton, element, source, parent=None):
        super().__init__(parent)
        self.jeton, self.element, self.source = jeton, element, source

    def lire(self):
        e, image = self.element, self.element.ext in IMAGES
        if e.suspect or not e.taille or e.source[0] == "impossible" or not (image or e.ext in TEXTES) or \
                (image and e.taille > self.MAXI):
            return None
        n = e.taille if image else min(e.taille, 3000)
        if e.source[0] == "fichier":
            with open(e.source[1], "rb") as h:
                d = h.read(n)
        elif e.source[0] == "octets":
            d = e.source[1][:n]
        else:
            l = ouvrir(self.source)
            try:
                d = moteur.lire_source(l, e.source, 0, n)
            finally:
                l.fermer()
        if not image:
            for codage in ("utf-16" if d[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp1252"):
                try:
                    return d.decode(codage, "strict" if n == e.taille else "ignore")
                except UnicodeDecodeError:
                    pass
            return None
        octets = QByteArray(d)
        tampon = QBuffer(octets)
        tampon.open(QBuffer.ReadOnly)
        lecteur = QImageReader(tampon)
        lecteur.setAutoTransform(True)
        t = lecteur.size()
        if t.isValid() and max(t.width(), t.height()) > self.COTE:
            lecteur.setScaledSize(t.scaled(QSize(self.COTE, self.COTE), Qt.KeepAspectRatio))
        i = lecteur.read()
        return None if i.isNull() else i

    def run(self):
        try:
            r = self.lire()
        except Exception:                        # un aperçu impossible n'est pas une panne
            r = None
        self.pret.emit(self.jeton, r)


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
        self.dossier, self.numero = len(textes) == 1, None
        self.cles = (t[0], taille, t[2], date, t[4])

    def __lt__(self, autre):
        if self.dossier != autre.dossier:
            return self.dossier
        c = self.treeWidget().sortColumn() if self.treeWidget() else 0
        return self.cles[c] < autre.cles[c]


class Fenetre(QMainWindow):
    """Deux écrans : choisir le disque et le problème, puis trier et récupérer les fichiers."""

    def __init__(self, lettre=None):
        super().__init__()
        self.setWindowTitle("RécupClé")
        self.resize(1080, 780)
        self.setMinimumSize(900, 680)
        self.elements, self.feuilles, self.tache = [], [], None
        self.dossiers = {}                       # chemin : ligne de l'arbre
        self.masques = set()                     # numéros des fichiers cachés par la recherche ou le filtre
        self.diag = None                         # (Diagnostic, source) de la dernière analyse d'un disque RAW
        self.source, self.titre = None, ""       # source des résultats affichés : (genre, chemin)
        self.choisie = None                      # source choisie sur le premier écran
        self.disques, self.autres, self.cartes, self.lettres = [], [], {}, None
        self.famille, self.familles = None, []
        self.jeton, self.fil, self.attente = 0, None, None      # aperçu en cours et suivant
        self.debut = 0.0

        centre = QWidget()
        self.setCentralWidget(centre)
        v = QVBoxLayout(centre)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(12)
        self.ecrans = QStackedWidget()
        self.ecrans.addWidget(self._ecran_choix())
        self.ecrans.addWidget(self._ecran_resultats())
        v.addWidget(self.ecrans, 1)

        # --- progression, commune aux deux écrans
        self.zone_prog = QWidget()
        h = QHBoxLayout(self.zone_prog)
        h.setContentsMargins(0, 0, 0, 0)
        g, ligne = QVBoxLayout(), QHBoxLayout()
        self.t_prog, self.t_reste, self.barre = self._texte("", "doux"), self._texte("", "doux"), QProgressBar()
        self.t_reste.setWordWrap(False)
        self.barre.setTextVisible(False)
        self.barre.setRange(0, 1000)
        ligne.addWidget(self.t_prog, 1), ligne.addWidget(self.t_reste)
        g.addLayout(ligne), g.addWidget(self.barre)
        self.b_annuler = QPushButton("Annuler")
        self.b_annuler.clicked.connect(self.annuler)
        h.addLayout(g, 1), h.addWidget(self.b_annuler)
        self.zone_prog.hide()
        v.addWidget(self.zone_prog)

        self.r_rapide.setChecked(True)
        self.montrer([])
        self.actualiser(lettre)
        if lettre:
            self.r_profond.setChecked(True)
        self.veille = QTimer(self)               # une clé branchée apparaît toute seule
        self.veille.timeout.connect(self.surveiller)
        self.veille.start(1500)

    # ---- construction
    def _texte(self, t, nom):
        l = QLabel(t)
        l.setObjectName(nom)
        l.setTextFormat(Qt.PlainText)
        l.setWordWrap(True)
        return l

    def _bouton(self, t, action, nom="", aide=""):
        b = QPushButton(t)
        b.setObjectName(nom)
        b.setToolTip(aide)
        if action:
            b.clicked.connect(lambda *_: action())
        return b

    def _ecran_choix(self):
        zone, page, colonne = QScrollArea(), QWidget(), QWidget()
        zone.setWidgetResizable(True)
        zone.setFrameShape(QFrame.NoFrame)
        page.setObjectName("page")
        zone.setWidget(page)
        zone.viewport().setAutoFillBackground(False)
        colonne.setMaximumWidth(900)
        h = QHBoxLayout(page)
        h.setContentsMargins(0, 0, 0, 0)
        h.addStretch(1), h.addWidget(colonne, 100), h.addStretch(1)
        v = QVBoxLayout(colonne)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)

        h = QHBoxLayout()
        h.addWidget(self._texte("Récupérer des fichiers perdus", "titre"), 1)
        self.b_derniers = self._bouton("Voir les derniers résultats", lambda: self.ecrans.setCurrentIndex(1), "plat")
        h.addWidget(self.b_derniers)
        v.addLayout(h)
        v.addWidget(self._texte("L'analyse et la copie n'écrivent jamais rien sur le disque à récupérer.", "doux"))
        v.addSpacing(12)

        v.addWidget(self._texte("Où étaient tes fichiers ?", "question"))
        self.grille = QGridLayout()
        self.grille.setSpacing(10)
        v.addLayout(self.grille)
        self.g_source = QButtonGroup(self)
        h = QHBoxLayout()
        h.setSpacing(2)
        self.b_interne = self._bouton("Disque interne", None, "plat")
        self.menu = QMenu(self)
        self.b_interne.setMenu(self.menu)
        self.b_dossier = self._bouton("Dossier…", self.choisir_dossier, "plat", "Par exemple une copie de FOUND.000")
        self.b_image = self._bouton("Image de disque…", self.choisir_image, "plat", "Copie complète d'une clé (.img, .dd, .bin)")
        self.b_actualiser = self._bouton("Actualiser", self.actualiser, "plat", "Chercher à nouveau les disques branchés")
        h.addWidget(self._court("Ailleurs :"))
        for b in (self.b_interne, self.b_dossier, self.b_image):
            h.addWidget(b)
        h.addStretch(1), h.addWidget(self.b_actualiser)
        v.addLayout(h)
        v.addSpacing(12)

        v.addWidget(self._texte("Que s'est-il passé ?", "question"))
        self.r_rapide = self._choix(v, "Mes fichiers ont disparu ou sont cachés",
                                    "La clé semble vide, un virus est passé, ou Windows a créé un dossier FOUND.000. Rapide.")
        self.r_profond = self._choix(v, "J'ai supprimé des fichiers ou formaté",
                                     "Lit tout le disque à la recherche des fichiers effacés. Plus long.")
        self.r_raw = self._choix(v, "Windows demande de formater, ou mes fichiers ne s'ouvrent plus",
                                 "Disque RAW, illisible ou abîmé. Retrouve les fichiers avec leurs noms et leurs dossiers.")
        self.g_type = QButtonGroup(self)
        for r in (self.r_rapide, self.r_profond, self.r_raw):
            self.g_type.addButton(r)
            r.toggled.connect(self._maj_choix)
        v.addSpacing(8)

        h = QHBoxLayout()
        self.b_creer = self._bouton("Créer une image d'abord…", self.creer_image, "",
                                    "Copier tout le disque dans un fichier du PC, puis travailler sur cette copie.\n"
                                    "Conseillé si le disque est lent, se déconnecte ou affiche des erreurs.")
        self.t_info = self._texte("", "alerte")
        self.t_info.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.b_analyser = self._bouton("Analyser", self.analyser, "principal")
        self.b_analyser.setMinimumWidth(150)
        h.addWidget(self.b_creer), h.addWidget(self.t_info, 1), h.addWidget(self.b_analyser)
        v.addLayout(h)
        v.addStretch(1)
        return zone

    def _court(self, t):
        l = self._texte(t, "doux")
        l.setWordWrap(False)
        return l

    def _ecran_resultats(self):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)

        h = QHBoxLayout()
        self.b_retour = self._bouton("Retour", self.retour, "", "Choisir un autre disque ou une autre analyse")
        t = QVBoxLayout()
        t.setSpacing(0)
        self.t_titre, self.resume = self._texte("", "question"), self._texte("", "doux")
        t.addWidget(self.t_titre), t.addWidget(self.resume)
        self.filtre = QComboBox()
        self.filtre.setAccessibleName("Filtrer par état")
        self.b_tout = self._bouton("Tout cocher", lambda: self.cocher(True), "",
                                   "Coche les fichiers affichés, sauf ceux qui sont suspects ou perdus")
        self.b_rien = self._bouton("Tout décocher", lambda: self.cocher(False))
        h.addWidget(self.b_retour), h.addSpacing(8), h.addLayout(t, 1)
        for x in (self.filtre, self.b_tout, self.b_rien):
            h.addWidget(x)
        v.addLayout(h)

        # --- diagnostic d'un disque RAW
        self.zone_diag = QFrame()
        self.zone_diag.setObjectName("diagnostic")
        h = QHBoxLayout(self.zone_diag)
        self.t_diag = self._texte("", "aide")
        self.b_reparer = self._bouton("Réparer le disque…", self.reparer)
        h.addWidget(self.t_diag, 1), h.addWidget(self.b_reparer)
        self.zone_diag.hide()
        v.addWidget(self.zone_diag)

        h = QHBoxLayout()
        h.setSpacing(6)
        self.g_famille, self.b_familles = QButtonGroup(self), {}
        for f in (None, *FAMILLES, "Autres"):
            b = self.b_familles[f] = self._bouton(f or "Tous", lambda f=f: self.choisir_famille(f), "famille")
            b.setCheckable(True)
            self.g_famille.addButton(b)
            h.addWidget(b)
        self.recherche = QLineEdit()
        self.recherche.setPlaceholderText("Rechercher un nom")
        self.recherche.setClearButtonEnabled(True)
        self.recherche.setMinimumWidth(190)
        self.recherche.setMaximumWidth(320)
        h.addStretch(1), h.addWidget(self.recherche, 2)
        self.zone_filtres = QWidget()
        h.setContentsMargins(0, 0, 0, 0)
        self.zone_filtres.setLayout(h)
        v.addWidget(self.zone_filtres)

        self.arbre = QTreeWidget()
        self.arbre.setHeaderLabels(["Nom", "Taille", "État", "Modifié le"])
        self.arbre.setUniformRowHeights(True)
        self.arbre.setSortingEnabled(True)
        self.arbre.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.arbre.header().setStretchLastSection(False)
        for c, l in ((1, 95), (2, 105), (3, 105)):
            self.arbre.setColumnWidth(c, l)
        cote = QFrame()
        cote.setObjectName("panneau")
        cote.setMinimumWidth(250)
        g = QVBoxLayout(cote)
        g.setContentsMargins(14, 14, 14, 14)
        self.a_image, self.a_nom, self.a_infos = (self._texte("", n) for n in ("image", "nom", "aide"))
        self.a_image.setAlignment(Qt.AlignCenter)
        self.a_image.setMinimumHeight(210)
        self.a_image.setMaximumHeight(320)
        g.addWidget(self.a_image, 1), g.addWidget(self.a_nom), g.addWidget(self.a_infos), g.addStretch(1)
        partage = QSplitter()
        partage.setChildrenCollapsible(False)
        partage.setHandleWidth(12)
        partage.addWidget(self.arbre), partage.addWidget(cote)
        partage.setStretchFactor(0, 1), partage.setStretchFactor(1, 0)
        partage.setSizes([740, 280])

        self.vide = self._texte("", "vide")
        self.vide.setAlignment(Qt.AlignCenter)
        cadre = QFrame()
        cadre.setObjectName("panneau")
        QVBoxLayout(cadre).addWidget(self.vide)
        self.pile = QStackedWidget()
        self.pile.addWidget(cadre), self.pile.addWidget(partage)
        v.addWidget(self.pile, 1)

        # --- destination
        self.zone_dest = QWidget()
        h = QHBoxLayout(self.zone_dest)
        h.setContentsMargins(0, 0, 0, 0)
        self.dest = QLineEdit(os.path.normpath(os.path.join(
            QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or os.path.expanduser("~"), "RecupCle")))
        self.dest.setAccessibleName("Dossier de destination")
        self.b_dest = self._bouton("Changer…", self.choisir_dest)
        self.b_recup = self._bouton("Récupérer", self.recuperer, "principal")
        h.addWidget(self._court("Enregistrer dans"))
        h.addWidget(self.dest, 1), h.addWidget(self.b_dest), h.addWidget(self.b_recup)
        v.addWidget(self.zone_dest)

        self.recherche.textChanged.connect(self.filtrer)
        self.filtre.currentIndexChanged.connect(self.filtrer)
        self.differe = QTimer(self)              # cocher un dossier modifie chaque fichier : un seul recalcul
        self.differe.setSingleShot(True)
        self.differe.timeout.connect(self._maj_selection)
        self.arbre.itemChanged.connect(lambda *_: self.differe.start(0))
        self.arbre.currentItemChanged.connect(lambda it, _avant: self.apercevoir(it))
        return page

    def _carte(self, titre, aide):
        """Carte dont toute la surface est cliquable ; renvoie (bouton radio, disposition)."""
        f = QFrame()
        f.setObjectName("choix")
        g = QVBoxLayout(f)
        g.setContentsMargins(14, 10, 14, 10)
        g.setSpacing(3)
        r = QRadioButton(titre.replace("&", "&&"))
        a = self._texte(aide, "aide")
        a.setIndent(25)
        g.addWidget(r), g.addWidget(a)
        f.mousePressEvent = lambda _e: r.setChecked(True) if r.isEnabled() else None
        r.cadre, r.aide = f, a
        return r, g

    def _choix(self, v, titre, aide):
        r, _ = self._carte(titre, aide)
        v.addWidget(r.cadre)
        return r

    def _maj_choix(self):
        for r in (self.r_rapide, self.r_profond, self.r_raw, *self.cartes.values()):
            if r.cadre.property("actif") != r.isChecked():
                r.cadre.setProperty("actif", r.isChecked())
                r.cadre.style().unpolish(r.cadre), r.cadre.style().polish(r.cadre)

    # ---- source
    def reprendre(self, lettre, action=""):
        """Reprend l'action demandée avant la relance en administrateur."""
        if self.choisie == ("disque", lettre) and (lecteurs.est_admin() or lisible(lettre)):
            if action == "--raw":
                self.r_raw.setChecked(True)
            self.creer_image() if action == "--image" else self.analyser()
        else:
            self.t_info.setText(f"Le disque {lettre} n'est plus accessible. Rebranche-le, puis recommence.")

    def surveiller(self):
        if self.tache is None and lecteurs.lettres() != self.lettres:
            self.actualiser()

    def nom_source(self, source):
        genre, chemin = source
        if genre == "disque":
            d = next((d for d in self.disques if d.lettre == chemin), None)
            return f"{d.nom} ({chemin})" if d else f"Disque {chemin}"
        return os.path.basename(chemin) or chemin

    def actualiser(self, lettre=None):
        """Relit les disques. Les disques internes restent dans leur menu, sauf s'ils sont illisibles."""
        self.lettres = lecteurs.lettres()
        self.disques = lecteurs.disques()
        presents = {("disque", d.lettre) for d in self.disques}
        self.autres = [a for a in self.autres if a[0] != "disque" or a in presents]
        voulue = ("disque", lettre) if lettre else self.choisie
        visibles = [("disque", d.lettre) for d in self.disques if d.externe or d.systeme == "illisible"]
        if voulue in presents and voulue not in visibles and voulue not in self.autres:
            self.autres.append(voulue)
        sources = visibles + [a for a in self.autres if a not in visibles]
        if voulue not in sources:                # un seul disque externe : pas d'hésitation possible
            voulue = sources[0] if len(sources) == 1 and not lettre else None
        self._dessiner(sources, voulue)
        self.menu.clear()
        for d in self.disques:
            if ("disque", d.lettre) not in visibles:
                self.menu.addAction(self.nom_source(("disque", d.lettre)).replace("&", "&&"),
                                    lambda l=d.lettre: self._ajouter("disque", l))
        self.b_interne.setVisible(not self.menu.isEmpty())

    def _dessiner(self, sources, voulue):
        while self.grille.count():
            w = self.grille.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        self.cartes = {}
        infos = {("disque", d.lettre): d for d in self.disques}
        for i, s in enumerate(sources):
            d = infos.get(s)
            if d and d.systeme == "illisible":
                aide = "RAW : illisible par Windows"
            elif d:
                aide = f"{d.systeme}, {taille_lisible(d.total - d.libre)} occupés sur {taille_lisible(d.total)}"
            else:
                aide = "Dossier" if s[0] == "dossier" else "Image de disque"
            r, g = self._carte(self.nom_source(s), aide)
            r.cadre.setToolTip("" if d else s[1])
            if d and d.systeme == "illisible":
                r.aide.setObjectName("alerte")
            elif d and d.total:
                j = QProgressBar()
                j.setObjectName("jauge")
                j.setTextVisible(False)
                j.setRange(0, 1000)
                j.setValue(int((d.total - d.libre) / d.total * 1000))
                h = QHBoxLayout()
                h.setContentsMargins(25, 4, 0, 2)
                h.addWidget(j)
                g.addLayout(h)
            g.addStretch(1)
            self.cartes[s] = r
            self.g_source.addButton(r)
            r.toggled.connect(lambda oui, s=s: self._choisir(s) if oui else self._maj_choix())
            self.grille.addWidget(r.cadre, i // 3, i % 3)
        for c in range(3):
            self.grille.setColumnStretch(c, 1 if c < max(2, len(sources)) else 0)
        if not sources:
            f = QFrame()
            f.setObjectName("attente")
            t = self._texte("Branche ta clé ou ton disque externe : il apparaîtra ici tout seul.", "doux")
            t.setAlignment(Qt.AlignCenter)
            g = QVBoxLayout(f)
            g.setContentsMargins(14, 22, 14, 22)
            g.addWidget(t)
            self.grille.addWidget(f, 0, 0, 1, 3)
        change = voulue != self.choisie
        self.choisie = voulue
        if voulue:
            self.cartes[voulue].blockSignals(True)
            self.cartes[voulue].setChecked(True)
            self.cartes[voulue].blockSignals(False)
        self._maj_source(change)

    def _choisir(self, s):
        change, self.choisie = s != self.choisie, s
        self._maj_source(change)

    def _ajouter(self, genre, chemin):
        s = (genre, chemin)
        if s not in self.cartes:
            self.autres.append(s)
            self._dessiner([*self.cartes, s], s)
        else:
            self.cartes[s].setChecked(True)

    def _maj_source(self, nouvelle=False):
        """Adapte les questions au disque choisi ; « nouvelle » : propose l'analyse la plus adaptée."""
        s = self.choisie
        genre = s[0] if s else None
        self.r_rapide.setEnabled(genre != "image")
        self.r_profond.setEnabled(genre != "dossier")
        self.r_raw.setEnabled(genre != "dossier")
        if nouvelle:
            self.t_info.setText("")
            if any(s == ("disque", d.lettre) and d.systeme == "illisible" for d in self.disques):
                self.r_raw.setChecked(True)
        if genre == "image" and self.r_rapide.isChecked():
            self.r_profond.setChecked(True)
        elif genre == "dossier":
            self.r_rapide.setChecked(True)
        self._maj_choix()
        self.b_analyser.setEnabled(s is not None)
        self.b_creer.setEnabled(genre == "disque")

    def choisir_dossier(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier à analyser")
        if d:
            self._ajouter("dossier", os.path.normpath(d))

    def choisir_image(self):
        f, _ = QFileDialog.getOpenFileName(self, "Image de disque", "", "Images de disque (*.img *.dd *.bin *.raw);;Tous les fichiers (*)")
        if f:
            self._ajouter("image", os.path.normpath(f))

    def choisir_dest(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de destination", self.dest.text())
        if d:
            self.dest.setText(os.path.normpath(d))

    def retour(self):
        self.b_derniers.setVisible(bool(self.elements))
        self.ecrans.setCurrentIndex(0)

    # ---- tâches
    def _lancer(self, travail, suite, echec=""):
        self._arreter_apercu()
        self.t_info.setText("")
        self.debut = time.monotonic()
        self.tache = t = Tache(travail, self)
        t.progres.connect(self._progres)
        t.fini.connect(lambda r: (self._terminer(), suite(r)))
        t.erreur.connect(lambda m: (self._terminer(echec), QMessageBox.warning(self, "RécupClé", m)))
        t.annulee.connect(lambda: self._terminer(echec))
        self._occuper(True)
        t.start()

    def _lancer_analyse(self, travail, suite):
        self.ecrans.setCurrentIndex(0)
        self._lancer(travail, suite, "L'analyse n'est pas allée au bout.")

    def _occuper(self, oui):
        self.zone_prog.setVisible(oui)
        self.b_annuler.setEnabled(True)
        self.t_prog.setText("Démarrage…")
        self.t_reste.setText("")
        self.barre.setValue(0)
        for i in range(self.ecrans.count()):
            self.ecrans.widget(i).setEnabled(not oui)

    def _terminer(self, message=""):
        t, self.tache = self.tache, None
        if t:
            t.wait()
            t.deleteLater()
        self._occuper(False)
        self.t_info.setText(message)

    def _progres(self, part, texte):
        self.barre.setRange(0, 0 if part is None else 1000)
        self.t_prog.setText(texte)
        reste, ecoule = "", time.monotonic() - self.debut
        if part is not None:
            self.barre.setValue(int(part * 1000))
            if ecoule > 5 and .01 < part < 1:    # trop tôt, l'estimation n'a pas de sens
                reste = f"Encore {duree_lisible(ecoule * (1 - part) / part)}"
        self.t_reste.setText(reste)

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
        self._arreter_apercu()
        e.accept()

    def _admin_ok(self, lettre, *options):
        """True si la clé peut être lue directement ; sinon propose de relancer l'application."""
        if lecteurs.est_admin() or lisible(lettre):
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
        s = self.choisie
        if not s or s[0] != "disque" or not self._admin_ok(s[1], "--image"):
            return
        disques = {d.lettre: d for d in self.disques}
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
        s = self.choisie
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
                r = systemes.explorer(l, p, a) if raw else (systemes.analyse_complete(l, p, a), None)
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
        self.retour()
        QMessageBox.information(
            self, "RécupClé", f"Le secteur de démarrage {systeme} du disque {lettre} est réparé et contrôlé.\n\n"
            "Débranche le disque, rebranche-le, puis ouvre-le dans Windows. S'il est encore illisible, d'autres parties "
            f"sont abîmées : récupère tes fichiers, puis formate-le.\n\nSecteurs d'origine gardés dans :\n{sauvegarde}")

    def _resultats(self, elements, source, profond, illisibles=0, diag=None):
        self.source, self.diag = source, (diag, source) if diag else None
        self.titre = self.nom_source(source)
        self._maj_diag()
        self.montrer(elements)
        self.ecrans.setCurrentIndex(1)
        if not elements:
            self.vide.setText(
                "Aucun fichier trouvé dans les dossiers de ce disque.\n\nReviens en arrière et essaie "
                "« J'ai supprimé des fichiers ou formaté »." if diag else
                "Aucun fichier récupérable trouvé.\n\nSi la clé a subi un formatage complet (et non rapide), "
                "son contenu a été effacé pour de bon." if profond else
                "Aucun fichier caché trouvé.\n\nSi les fichiers ont été supprimés ou la clé formatée, reviens en arrière "
                "et choisis « J'ai supprimé des fichiers ou formaté ».")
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
        self._arreter_apercu()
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
        for i, e in enumerate(elements):
            parent, _, nom = e.chemin.rpartition("/")
            etat = "Suspect" if e.suspect else e.etat
            date = date_lisible(e.date) if e.date else ""
            it = Ligne([nom, taille_lisible(e.taille), etat, date], e.taille, e.date or 0)
            it.numero = i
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
        self.familles = [FAMILLE.get(e.ext, "Autres") for e in elements]
        self.famille = None
        self.b_familles[None].setChecked(True)
        for f, b in self.b_familles.items():
            n = self.familles.count(f) if f else len(elements)
            b.setText(f"{f or 'Tous'} ({n:,})".replace(",", "\u202f"))
            b.setVisible(f is None or n > 0)
        self.filtre.blockSignals(True)
        self.filtre.clear()
        self.filtre.addItem("Tous les états", None)
        for x in sorted({"Suspect" if e.suspect else e.etat for e in elements}):
            self.filtre.addItem(x, x)
        self.filtre.blockSignals(False)
        self.recherche.blockSignals(True)
        self.recherche.clear()
        self.recherche.blockSignals(False)
        self.pile.setCurrentIndex(1 if elements else 0)
        for w in (self.zone_filtres, self.zone_dest, self.filtre, self.b_tout, self.b_rien):
            w.setVisible(bool(elements))         # rien à trier : rien à montrer
        self.b_derniers.setVisible(bool(elements))
        self.t_titre.setText(self.titre)
        self.apercevoir(None)
        self._maj_selection()

    def choisir_famille(self, f):
        self.famille = f
        self.b_familles[f].setChecked(True)
        self.filtrer()

    def filtrer(self):
        mot, etat = self.recherche.text().lower().strip(), self.filtre.currentData()
        self.arbre.setUpdatesEnabled(False)
        masques, visibles = set(), set()
        for i, e in enumerate(self.elements):
            if (mot and mot not in e.chemin.lower()) or (self.famille and self.familles[i] != self.famille) or \
                    (etat and etat != ("Suspect" if e.suspect else e.etat)):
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
        s = self.selection()
        t = f"{nombre(len(self.elements), 'fichier')} trouvé{'s' if len(self.elements) > 1 else ''}" if self.elements \
            else "Aucun fichier trouvé"
        if self.masques:
            t += f", {nombre(len(self.elements) - len(self.masques), 'affiché')}"
        self.resume.setText(t)
        self.b_recup.setToolTip("Seuls les fichiers cochés et affichés sont récupérés." if self.masques else "")
        self.b_recup.setText(f"Récupérer {nombre(len(s), 'fichier')} ({taille_lisible(sum(e.taille for e in s))})"
                             if s else "Récupérer")
        self.b_recup.setEnabled(bool(s))

    # ---- aperçu
    def apercevoir(self, it):
        self.jeton += 1                          # un aperçu encore en route pour un autre fichier sera ignoré
        self.attente = None
        self.a_image.setPixmap(QPixmap())
        self.a_image.setAlignment(Qt.AlignCenter)
        if it is None or it.numero is None:
            self.a_image.setText("Clique sur un fichier pour le voir ici.")
            self.a_nom.setText(""), self.a_infos.setText("")
            return
        e = self.elements[it.numero]
        self.a_nom.setText(e.chemin.rpartition("/")[2])
        aide = "Programme ou raccourci, souvent utilisé par les virus de clé USB." if e.suspect else AIDE_ETAT.get(e.etat, "")
        self.a_infos.setText("\n".join(x for x in (
            f"{taille_lisible(e.taille)}" + (f", modifié le {date_lisible(e.date)}" if e.date else ""), e.origine, "", aide) if x or aide))
        self.a_image.setText("Lecture…")
        self.attente = (self.jeton, e)
        self._apercu_suivant()

    def _apercu_suivant(self):
        if self.fil or not self.attente or self.tache:
            return
        (jeton, e), self.attente = self.attente, None
        self.fil = t = Apercu(jeton, e, self.source, self)
        t.pret.connect(self._apercu_pret)

        def fini():
            t.deleteLater()
            if self.fil is t:
                self.fil = None
                self._apercu_suivant()
        t.finished.connect(fini)
        t.start()

    def _apercu_pret(self, jeton, r):
        if jeton != self.jeton:
            return
        if isinstance(r, QImage):
            self.a_image.setPixmap(QPixmap.fromImage(r).scaled(
                self.a_image.contentsRect().size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        elif isinstance(r, str):
            self.a_image.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            self.a_image.setText("\n".join(l[:60] for l in r.splitlines()[:11]))
        else:
            self.a_image.setText("Pas d'aperçu pour ce fichier.")

    def _arreter_apercu(self):
        self.attente = None
        self.jeton += 1
        t, self.fil = self.fil, None
        if t:
            t.wait()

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


def lisible(lettre):
    """Windows laisse souvent lire une clé USB directement, sans droits administrateur."""
    try:
        moteur.LecteurVolume(lettre).fermer()
        return True
    except (moteur.ErreurRecup, OSError):
        return False


def icone():
    """Clé USB claire sur fond vert, dessinée ici pour ne dépendre d'aucun fichier."""
    p = QPixmap(64, 64)
    p.fill(Qt.transparent)
    d = QPainter(p)
    d.setRenderHint(QPainter.Antialiasing)
    d.setPen(Qt.NoPen)
    for couleur, x, y, l, h, rayon in (("#4fc3a1", 2, 2, 60, 60, 14), ("#0d1f1a", 24, 10, 16, 16, 2),
                                       ("#4fc3a1", 28, 15, 3, 5, 0), ("#4fc3a1", 33, 15, 3, 5, 0),
                                       ("#0d1f1a", 18, 24, 28, 30, 6)):
        d.setBrush(QColor(couleur))
        d.drawRoundedRect(QRectF(x, y, l, h), rayon, rayon)
    d.end()
    return QIcon(p)


def palette():
    p = QPalette()
    for role, c in ((QPalette.Window, "#5d7572"), (QPalette.Base, "#222b2d"), (QPalette.AlternateBase, "#1b2225"),
                    (QPalette.Button, "#283235"), (QPalette.Text, "#e6ebe9"), (QPalette.WindowText, "#e6ebe9"),
                    (QPalette.ButtonText, "#e6ebe9"), (QPalette.PlaceholderText, "#8b9a97"),
                    (QPalette.Highlight, "#2f5a4e"), (QPalette.HighlightedText, "#ffffff")):
        p.setColor(role, QColor(c))
    return p


def main():
    if os.name == "nt":                          # icône propre dans la barre des tâches, pas celle de Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RecupCle")
    app = QApplication(sys.argv)
    app.setWindowIcon(icone())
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
