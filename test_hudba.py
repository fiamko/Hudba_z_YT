"""Regresní ověření zastavení, přeskočení a přesného nedestruktivního střihu."""
import ctypes
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import unittest
import wave
from unittest.mock import patch
import hudba_zpracovani as zpracovani
import hudba_okno

class OvereniHudby(unittest.TestCase):
    def test_rozpracovane_stahovani_se_nezverejni(self):
        with tempfile.TemporaryDirectory() as slozka:
            cil = Path(slozka)
            polozka = {'id': 'test1234567', 'poradi': 1}
            uloha = zpracovani.Uloha()
            def prerus(prikaz, radek):
                pracovni = Path(prikaz[prikaz.index('--output') + 1]).parent
                (pracovni / 'neuplny.mp3').write_bytes(b'nedokonceny prevod')
                uloha.zrus()
                raise zpracovani.Preruseno()
            with patch.object(uloha, 'proved', prerus):
                with self.assertRaises(zpracovani.Preruseno):
                    zpracovani.stahni_polozku(polozka, cil, uloha, lambda text: None)
            self.assertEqual(list(cil.iterdir()), [])

    def test_casy_a_neplatne_vyrezy(self):
        self.assertEqual(zpracovani.nacti_cas('61:02:345'), 3662.345)
        self.assertEqual(zpracovani.zapis_cas(3662.345), '61:02:345')
        for hodnota in ('-1:00:000', '00:60:000', '00:00:5', 'abc'):
            with self.assertRaises(ValueError):
                zpracovani.nacti_cas(hodnota)
        for text in ('00:03:000;00:02:000;x', '00:00:000;00:08:000;x',
                     '00:00:000;00:01:000;../x', '00:00:000;00:01:000;CON',
                     '00:00:000;00:01:000;x\n00:01:000;00:02:000;X'):
            with self.assertRaises(ValueError):
                zpracovani.nacti_vyrezy(text, 7)

    def test_strih_a_ochrana_originalu(self):
        with tempfile.TemporaryDirectory() as slozka:
            wav_zdroj = Path(slozka) / 'puvodni.wav'
            zdroj = Path(slozka) / 'puvodni.mp3'
            # Dva tóny oddělené sekundou ticha umožní ověřit i průběh mezery.
            zpracovani.Uloha().proved([zpracovani.FFMPEG, '-v', 'error', '-f', 'lavfi',
                '-i', r'aevalsrc=if(between(t\,3\,4)\,0\,0.4*sin(2*PI*440*t)):s=44100:d=7', str(wav_zdroj)])
            zpracovani.Uloha().proved([zpracovani.FFMPEG, '-v', 'error', '-i', str(wav_zdroj), '-c:a', 'libmp3lame', str(zdroj)])
            otisk = hashlib.sha256(zdroj.read_bytes()).digest()
            delka, vrcholy = zpracovani.nacti_prubeh(zdroj, zpracovani.Uloha())
            self.assertAlmostEqual(delka, 7, places=2)
            self.assertLess(max(abs(x) for x in vrcholy[320:380]), 10)
            self.assertGreater(max(vrcholy[:200]), 5000)
            vyrezy = zpracovani.nacti_vyrezy('00:00:500 ; 00:02:250 ; První\n00:04:125 ; 00:06:875 ; Druhá', delka)
            for od, do, jmeno in vyrezy:
                cil = Path(slozka) / jmeno
                zpracovani.uloz_vyrez(zdroj, od, do, cil, zpracovani.Uloha())
                wav = Path(slozka) / (jmeno + '.wav')
                zpracovani.Uloha().proved([zpracovani.FFMPEG, '-v', 'error', '-i', str(cil), '-c:a', 'pcm_s16le', str(wav)])
                with wave.open(str(wav)) as proud:
                    self.assertAlmostEqual(proud.getnframes() / proud.getframerate(), do - od, delta=0.003)
                smazany_otisk = hashlib.sha256(cil.read_bytes()).digest()
                with self.assertRaises(ValueError):
                    zpracovani.uloz_vyrez(zdroj, od, do, cil, zpracovani.Uloha())
                self.assertEqual(hashlib.sha256(cil.read_bytes()).digest(), smazany_otisk)
            self.assertEqual(hashlib.sha256(zdroj.read_bytes()).digest(), otisk)
            zrusena = zpracovani.Uloha()
            zrusena.zrus()
            with self.assertRaises(zpracovani.Preruseno):
                zpracovani.uloz_vyrez(zdroj, 0, 1, Path(slozka) / 'zruseny.mp3', zrusena)
            self.assertFalse((Path(slozka) / 'zruseny.mp3').exists())
            self.assertFalse(list(Path(slozka).glob('.rozpracovano_*')))

    def test_zastaveni_vcetne_potomka(self):
        uloha = zpracovani.Uloha()
        identifikatory = []
        pripraveno = threading.Event()
        chyby = []
        kod = 'import subprocess,sys,time; p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"]); print(p.pid,flush=True); time.sleep(60)'
        def radek(text):
            identifikatory.append(int(text))
            pripraveno.set()
        def pracuj():
            try:
                uloha.proved([sys.executable, '-u', '-c', kod], radek)
            except zpracovani.Preruseno:
                chyby.append('zastaveno')
        vlakno = threading.Thread(target=pracuj)
        vlakno.start()
        self.assertTrue(pripraveno.wait(10))
        jadro = ctypes.WinDLL('kernel32', use_last_error=True)
        jadro.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        jadro.OpenProcess.restype = ctypes.c_void_p
        jadro.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        jadro.CloseHandle.argtypes = [ctypes.c_void_p]
        popisovac = jadro.OpenProcess(0x100000, False, identifikatory[0])
        self.assertTrue(popisovac)
        uloha.zrus()
        vlakno.join(5)
        self.assertFalse(vlakno.is_alive())
        self.assertEqual(chyby, ['zastaveno'])
        self.assertEqual(jadro.WaitForSingleObject(popisovac, 3000), 0)
        jadro.CloseHandle(popisovac)

    def test_preskoceni_a_zastaveni_fronty(self):
        koren = tk.Tk()
        koren.withdraw()
        pamet_slozka = tempfile.TemporaryDirectory()
        self.addCleanup(pamet_slozka.cleanup)
        aplikace = hudba_okno.HudbaDoAuta(koren, Path(pamet_slozka.name) / 'pamet.json')
        zahajene = []
        def nahrada(polozka, cil, uloha, radek):
            zahajene.append(polozka['id'])
            if polozka['id'] == 'prvni':
                uloha.proved([sys.executable, '-u', '-c', 'import time; print("běží",flush=True); time.sleep(60)'], radek)
        def cekej(podminka):
            konec = time.monotonic() + 10
            while not podminka() and time.monotonic() < konec:
                koren.update()
                time.sleep(0.02)
            self.assertTrue(podminka())
        for cislo, identifikator in enumerate(('prvni', 'druhy'), 1):
            aplikace.polozky.append({'id': identifikator, 'nazev': identifikator, 'poradi': cislo, 'sekund': 60})
            aplikace.seznam.insert('', 'end', iid=identifikator, values=(cislo, identifikator, '', ''))
        aplikace.seznam.selection_set(('prvni', 'druhy'))
        try:
            with patch.object(hudba_okno, 'stahni_polozku', nahrada):
                aplikace.stahuj()
                cekej(lambda: 'běží' in aplikace.vypis.get('1.0', 'end'))
                aplikace.preskoc()
                cekej(lambda: not aplikace.bezi)
                self.assertEqual(zahajene, ['prvni', 'druhy'])
                self.assertEqual(aplikace.seznam.set('prvni', 'stav'), 'Přeskočeno')
                zahajene.clear()
                aplikace.vypis.delete('1.0', 'end')
                aplikace.stahuj()
                cekej(lambda: 'běží' in aplikace.vypis.get('1.0', 'end'))
                aplikace.zastav()
                cekej(lambda: not aplikace.bezi)
                self.assertEqual(zahajene, ['prvni'])
                # Křížek při běžící úloze musí rovněž zastavit frontu.
                zahajene.clear()
                aplikace.vypis.delete('1.0', 'end')
                aplikace.stahuj()
                cekej(lambda: 'běží' in aplikace.vypis.get('1.0', 'end'))
                aplikace.zavri()
                cekej(lambda: not aplikace.bezi)
                self.assertEqual(zahajene, ['prvni'])
        finally:
            if not aplikace.zavirani:
                aplikace.zavri()

if __name__ == '__main__':
    unittest.main(verbosity=2)
