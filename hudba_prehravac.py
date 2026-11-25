"""Přehrávání místního PCM WAV přes Windows MCI, řízené z hlavního vlákna."""
import ctypes
from ctypes import wintypes
from pathlib import Path
import uuid

multimedia = ctypes.WinDLL('winmm')
multimedia.mciSendStringW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.UINT, wintypes.HWND]
multimedia.mciSendStringW.restype = wintypes.DWORD
multimedia.mciGetErrorStringW.argtypes = [wintypes.DWORD, wintypes.LPWSTR, wintypes.UINT]

def prikaz_mci(prikaz):
    odpoved = ctypes.create_unicode_buffer(512)
    chyba = multimedia.mciSendStringW(prikaz, odpoved, len(odpoved), None)
    if chyba:
        popis = ctypes.create_unicode_buffer(512)
        multimedia.mciGetErrorStringW(chyba, popis, len(popis))
        raise RuntimeError('Přehrávač: ' + (popis.value or f'chyba {chyba}'))
    return odpoved.value

class Prehravac:
    def __init__(self):
        self.alias = None
        self.delka = 0
        self.stav = 'zastaveno'

    def otevri(self, cesta):
        novy = 'hudba_' + uuid.uuid4().hex
        prikaz_mci(f'open "{Path(cesta).resolve()}" type waveaudio alias {novy}')
        try:
            prikaz_mci(f'set {novy} time format milliseconds')
            delka = int(prikaz_mci(f'status {novy} length')) / 1000
        except Exception:
            prikaz_mci(f'close {novy}')
            raise
        self.zavri()
        self.alias, self.delka, self.stav = novy, delka, 'zastaveno'

    def pozice(self):
        if not self.alias:
            return 0
        poloha = int(prikaz_mci(f'status {self.alias} position')) / 1000
        if self.stav == 'hraje' and prikaz_mci(f'status {self.alias} mode') != 'playing':
            self.stav = 'zastaveno'
        return min(self.delka, max(0, poloha))

    def prehraj(self):
        if not self.alias:
            raise ValueError('Nejprve otevři nahrávku.')
        poloha = self.pozice()
        if poloha >= self.delka:
            poloha = 0
        prikaz_mci(f'play {self.alias} from {round(poloha * 1000)}')
        self.stav = 'hraje'

    def pauza(self):
        if self.alias and self.stav == 'hraje':
            prikaz_mci(f'pause {self.alias}')
            self.stav = 'pauza'

    def zastav(self):
        if self.alias:
            poloha = self.pozice()
            prikaz_mci(f'stop {self.alias}')
            prikaz_mci(f'seek {self.alias} to {round(poloha * 1000)}')
            self.stav = 'zastaveno'
        return self.pozice()

    def presun(self, sekundy):
        if not self.alias:
            return 0
        self.pozice()  # Zohlední i přirozený konec přehrávání.
        puvodni_stav = self.stav
        poloha = min(self.delka, max(0, sekundy))
        prikaz_mci(f'stop {self.alias}')
        prikaz_mci(f'seek {self.alias} to {round(poloha * 1000)}')
        self.stav = puvodni_stav
        if puvodni_stav == 'hraje' and poloha < self.delka:
            self.prehraj()
        elif poloha >= self.delka:
            self.stav = 'zastaveno'
        return self.pozice()

    def zavri(self):
        if self.alias:
            prikaz_mci(f'close {self.alias}')
        self.alias, self.delka, self.stav = None, 0, 'zastaveno'
