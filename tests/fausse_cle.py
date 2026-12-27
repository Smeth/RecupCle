"""Fabrique de petites clés FAT32 en mémoire, pour tester sans toucher à une vraie clé."""
import datetime
import io
import random
import struct
import zipfile
import zlib


def docx(n=20000, graine=1):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", random.Random(graine).randbytes(n))
    return b.getvalue()


def pdf(n=9000, graine=2):
    corps = b"%PDF-1.4\n1 0 obj\n<<>>\nstream\n" + random.Random(graine).randbytes(n).replace(b"%", b"x") + b"\nendstream\nendobj\n"
    return corps + b"xref\n0 1\ntrailer\n<<>>\nstartxref\n%d\n%%%%EOF\n" % len(corps)


def png(n=7000, graine=3):
    def bloc(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", bytes(13)) + bloc(b"IDAT", random.Random(graine).randbytes(n)) + bloc(b"IEND", b"")


def jpg(n=12000, graine=4):
    d = random.Random(graine).randbytes(n).replace(b"\xff", b"\xfe")
    return b"\xff\xd8\xff\xe0\0\x10JFIF" + bytes(10) + b"\xff\xda\0\x04\0\0" + d + b"\xff\xd9"


def mp4(n=30000, graine=5):
    def boite(t, d):
        return struct.pack(">I", len(d) + 8) + t + d
    return boite(b"ftyp", b"isom\0\0\0\0") + boite(b"moov", bytes(200)) + boite(b"mdat", random.Random(graine).randbytes(n))


class Cle:
    def __init__(self, grappes=70000, g=1024, reserve=32):
        self.g, self.nb, self.reserve = g, grappes, reserve
        self.fs = ((grappes + 2) * 4 + 511) // 512
        self.donnees = (reserve + 2 * self.fs) * 512
        self.img = bytearray(self.donnees + grappes * g)
        self.fat = [0x0FFFFFF8, 0x0FFFFFFF] + [0] * grappes
        self.prochaine = 2
        self._boot()
        self.racine = self._allouer(1)[0]
        self.dossiers = {(): [self.racine, 0]}

    def _boot(self):
        b = bytearray(512)
        b[0:11] = b"\xebX\x90MSDOS5.0"
        struct.pack_into("<HBHBHHBH", b, 11, 512, self.g // 512, self.reserve, 2, 0, 0, 0xF8, 0)
        struct.pack_into("<II", b, 32, len(self.img) // 512, self.fs)
        struct.pack_into("<I", b, 44, 2)
        b[82:90], b[510:512] = b"FAT32   ", b"\x55\xaa"
        struct.pack_into("<HH", b, 48, 1, 6)
        self.img[:512] = self.img[6 * 512:7 * 512] = b

    def pos(self, c):
        return self.donnees + (c - 2) * self.g

    def _allouer(self, n):
        cs = list(range(self.prochaine, self.prochaine + n))
        self.prochaine += n
        for a, b in zip(cs, cs[1:] + [0x0FFFFFFF]):
            self.fat[a] = b
        return cs

    def _entree(self, dossier, nom, attr, c, taille):
        court = (b"F%06d" % (random.randrange(10**6)) + b" ")[:8] + b"BIN"
        somme = 0
        for x in court:
            somme = ((somme & 1) << 7 | somme >> 1) + x & 0xFF
        u = nom.encode("utf-16le")
        u += b"\0\0" if len(u) % 26 else b""
        u += b"\xff" * (-len(u) % 26)
        lots = [u[i:i + 26] for i in range(0, len(u), 26)]
        s = b""
        for i in range(len(lots), 0, -1):
            x = lots[i - 1]
            s += bytes([i | (0x40 if i == len(lots) else 0)]) + x[:10] + b"\x0f\0" + bytes([somme]) + x[10:22] + b"\0\0" + x[22:]
        d = datetime.datetime(2025, 9, 5, 10, 30)
        s += court + bytes([attr]) + bytes(8) + struct.pack(
            "<HHHHI", c >> 16, d.hour << 11 | d.minute << 5, (d.year - 1980) << 9 | d.month << 5 | d.day, c & 0xFFFF, taille)
        r = self.dossiers[dossier]
        assert r[1] + len(s) <= self.g, "dossier de test plein"
        p = self.pos(r[0]) + r[1]
        self.img[p:p + len(s)] = s
        r[1] += len(s)
        return p, len(s)

    def dossier(self, *chemin):
        c = self._allouer(1)[0]
        ref = self._entree(chemin[:-1], chemin[-1], 0x10, c, 0)
        parent = 0 if len(chemin) == 1 else self.dossiers[chemin[:-1]][0]
        for i, (n, v) in enumerate(((b".", c), (b"..", parent))):
            e = n.ljust(11) + b"\x10" + bytes(8) + struct.pack("<HIHI", v >> 16, 0, v & 0xFFFF, 0)
            self.img[self.pos(c) + 32 * i:self.pos(c) + 32 * i + 32] = e
        self.dossiers[chemin] = [c, 64]
        return ref + ([c],)

    def fichier(self, d, *chemin):
        cs = self._allouer((len(d) + self.g - 1) // self.g)
        self.img[self.pos(cs[0]):self.pos(cs[0]) + len(d)] = d
        return self._entree(chemin[:-1], chemin[-1], 0x20, cs[0], len(d)) + (cs,)

    def supprimer(self, ref, efface_haut=True):
        """Comme Windows : 0xE5, table libérée, 16 bits hauts de la position effacés."""
        p, n, cs = ref
        for q in range(p, p + n, 32):
            self.img[q] = 0xE5
        if efface_haut:
            self.img[p + n - 12:p + n - 10] = b"\0\0"
        for c in cs:
            self.fat[c] = 0

    def formater(self):
        """Formatage rapide : table et dossier racine remis à zéro, données intactes."""
        self.fat = [0x0FFFFFF8, 0x0FFFFFFF] + [0] * (len(self.fat) - 2)
        self.fat[2] = 0x0FFFFFFF
        self.img[self.pos(2):self.pos(2) + self.g] = bytes(self.g)

    def image(self):
        f = b"".join(struct.pack("<I", v) for v in self.fat).ljust(self.fs * 512, b"\0")
        for i in range(2):
            a = (self.reserve + i * self.fs) * 512
            self.img[a:a + len(f)] = f
        return bytes(self.img)
