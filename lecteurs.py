"""Liste des disques et droits administrateur (Windows uniquement)."""
import os
import subprocess
import sys
from dataclasses import dataclass


@dataclass
class Disque:
    lettre: str
    nom: str
    systeme: str
    total: int
    libre: int
    amovible: bool


def disques() -> list[Disque]:
    if os.name != "nt":
        return []
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32")
    k.SetErrorMode(1)                            # pas de fenêtre « insérez un disque »
    k.GetDriveTypeW.argtypes = [w.LPCWSTR]
    k.GetVolumeInformationW.argtypes = [w.LPCWSTR, w.LPWSTR, w.DWORD, w.LPVOID, w.LPVOID, w.LPVOID, w.LPWSTR, w.DWORD]
    k.GetDiskFreeSpaceExW.argtypes = [w.LPCWSTR, w.LPVOID, w.LPVOID, w.LPVOID]
    res, masque = [], k.GetLogicalDrives()
    for i in range(26):
        if not masque >> i & 1:
            continue
        lettre = chr(65 + i) + ":"
        genre = k.GetDriveTypeW(lettre + "\\")
        if genre not in (2, 3) or lettre == os.environ.get("SystemDrive", "C:").upper():
            continue                             # 2 : amovible, 3 : disque fixe ou USB
        nom, fs = ctypes.create_unicode_buffer(261), ctypes.create_unicode_buffer(261)
        lisible = k.GetVolumeInformationW(lettre + "\\", nom, 261, None, None, None, fs, 261)
        total, libre = ctypes.c_ulonglong(0), ctypes.c_ulonglong(0)
        k.GetDiskFreeSpaceExW(lettre + "\\", None, ctypes.byref(total), ctypes.byref(libre))
        if fs.value.upper() == "RAW":
            lisible = 0
        res.append(Disque(lettre, nom.value or ("Clé USB" if genre == 2 else "Disque"),
                          fs.value if lisible else "illisible", total.value, libre.value, genre == 2))
    return sorted(res, key=lambda d: (not d.amovible, d.lettre))


def est_admin() -> bool:
    if os.name != "nt":
        return True
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def relancer_admin(*arguments) -> bool:
    """Relance l'application avec la demande d'autorisation de Windows. False si refusé."""
    import ctypes
    from ctypes import wintypes as w
    s = ctypes.windll.shell32
    s.ShellExecuteW.argtypes = [w.HWND, w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, ctypes.c_int]
    s.ShellExecuteW.restype = ctypes.c_void_p
    a = list(arguments) if getattr(sys, "frozen", False) else [os.path.abspath(sys.argv[0]), *arguments]
    return (s.ShellExecuteW(None, "runas", sys.executable, subprocess.list2cmdline(a), None, 1) or 0) > 32
