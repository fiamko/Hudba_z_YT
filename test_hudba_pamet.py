"""Regrese paměti, myši a skutečné amplitudy přechodů hlasitosti."""
import array
import hashlib
import math
from pathlib import Path
import tempfile
import time
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave
from hudba_okno import HudbaDoAuta
from hudba_pamet import nacti_pamet
from hudba_zpracovani import Uloha, FFMPEG, uloz_vyrez

class OvladaniAPamet(unittest.TestCase):
    def setUp(self):
        self.slozka = tempfile.TemporaryDirectory()
        self.cesta = Path(self.slozka.name) / 'pamet.json'
        self.koren = tk.Tk()
        self.koren.withdraw()
        self.a = HudbaDoAuta(self.koren, self.cesta)
        self.koren.update_idletasks()

    def tearDown(self):
        self.a.zavri()
        self.slozka.cleanup()

    def test_menu_kopiruje_vyber_a_vklada(self):
        pole = self.a.vyrezy
        pole.insert('1.0', 'České časy 01:23:456')
        pole.tag_add('sel', '1.0', '1.5')
        pole.textove_menu.invoke(1)
        self.assertEqual(self.koren.clipboard_get(), 'České')
        pole.tag_remove('sel', '1.0', 'end')
        pole.mark_set('insert', 'end-1c')
        pole.textove_menu.invoke(2)
        self.assertTrue(pole.get('1.0', 'end-1c').endswith('České'))

    def test_pravy_tah_nezmeni_vyber_klik_ano(self):
        a = self.a
        a.zdroj, a.delka, a.zacatek, a.rozsah = Path('album.wav'), 100, 30, 20
        a.vyber_od, a.vyber_do = 35, 40
        with patch.object(a.platno, 'winfo_width', return_value=1000):
            a.zacni_posun(SimpleNamespace(x=500))
            a.tahni_posun(SimpleNamespace(x=700))
            a.dokonci_posun(SimpleNamespace(x=700))
            self.assertEqual(a.zacatek, 26)
            self.assertEqual((a.vyber_od, a.vyber_do), (35, 40))
            a.zacni_posun(SimpleNamespace(x=500))
            a.tahni_posun(SimpleNamespace(x=501))
            a.dokonci_posun(SimpleNamespace(x=501))
            self.assertAlmostEqual(a.vyber_do, 36.02)

    def test_dlouhy_seznam_neodskoci(self):
        a = self.a
        self.koren.deiconify()
        a.zalozky.select(1)
        a.zdroj, a.delka = Path('album.wav'), 1000
        a.vyrezy.insert('1.0', '\n'.join(f'Skladba {i}' for i in range(100)))
        self.koren.update()
        a.vyrezy.yview_moveto(.7)
        self.koren.update()
        pohled = a.vyrezy.index('@0,0')
        a.jmeno.set('Skladba 75')
        a.od.set('01:00:000'); a.do.set('01:10:000')
        a.pridej_vyrez()
        self.koren.update()
        self.assertEqual(a.vyrezy.index('@0,0'), pohled)
        self.assertIn('01:00:000', a.vyrezy.get('76.0', '76.end'))

    def test_prechod_pouzije_smer_kliku_a_jde_vratit(self):
        a = self.a
        a.zdroj, a.delka = Path('album.wav'), 100
        a.od.set('00:01:000'); a.do.set('00:02:000')
        a.vyber_od, a.vyber_do = 20, 10
        a.pridej_prechod()
        self.assertEqual(a.prechody, [(20, 10)])
        a.obnov_vylouceni()
        self.assertEqual(a.prechody, [])

    def test_restart_obnovi_praci_a_slozky(self):
        a = self.a
        wav = Path(self.slozka.name) / 'album.wav'
        with wave.open(str(wav), 'wb') as proud:
            proud.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
            proud.writeframes(b'\0' * 8000 * 2 * 4)
        a.zdroj, a.delka, a.rozsah, a.zacatek, a.kurzor = wav, 4, 2, 1, 1.5
        a.cil.set(str(Path(self.slozka.name) / 'Stahování'))
        a.cil_strihu.set(str(Path(self.slozka.name) / 'Výřezy'))
        a.vyrezy.insert('1.0', '00:00:000 ; 00:04:000 ; Moje skladba')
        a.od.set('00:01:000'); a.do.set('00:03:000'); a.jmeno.set('Rozepsané')
        a.vyloucene, a.prechody = [(2, 2.5)], [(3, 4)]
        a.vyber_od, a.vyber_do = 3, 4
        a.zalozky.select(1)
        a.zavri()
        self.koren = tk.Tk(); self.koren.withdraw()
        self.a = HudbaDoAuta(self.koren, self.cesta)
        termin = time.monotonic() + 10
        while time.monotonic() < termin:
            self.koren.update()
            if self.a.zdroj and not self.a.bezi:
                break
            time.sleep(.02)
        b = self.a
        self.assertEqual(b.zdroj, wav)
        self.assertEqual(b.cil_strihu.get(), str(Path(self.slozka.name) / 'Výřezy'))
        self.assertEqual(b.cil.get(), str(Path(self.slozka.name) / 'Stahování'))
        self.assertIn('Moje skladba', b.vyrezy.get('1.0', 'end'))
        self.assertEqual((b.od.get(), b.do.get(), b.jmeno.get()), ('00:01:000','00:03:000','Rozepsané'))
        self.assertAlmostEqual(b.kurzor, 1.5, places=2)
        self.assertEqual((b.zacatek, b.rozsah), (1, 2))
        self.assertEqual(b.prechody, [[3, 4]])
        self.assertEqual(b.vyloucene, [[2, 2.5]])
        self.assertEqual(b.prehravac.stav, 'zastaveno')
        b.uloz_pamet()
        self.assertEqual(nacti_pamet(self.cesta)['editor']['jmeno'], 'Rozepsané')

class HlasitostZvuku(unittest.TestCase):
    def test_obema_smery_i_pres_vynechani_a_castecny_vyrez(self):
        with tempfile.TemporaryDirectory() as slozka:
            slozka = Path(slozka)
            zdroj = slozka / 'ton.wav'
            Uloha().proved([FFMPEG, '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=400:sample_rate=44100:duration=6', str(zdroj)])
            puvodni = hashlib.sha256(zdroj.read_bytes()).digest()
            def zmer(cil, cas):
                wav = cil.with_suffix('.wav')
                if not wav.exists():
                    Uloha().proved([FFMPEG,'-v','error','-i',str(cil),'-ac','1',str(wav)])
                with wave.open(str(wav)) as proud:
                    proud.setpos(int(cas*proud.getframerate()))
                    vzorky = array.array('h', proud.readframes(2205))
                return math.sqrt(sum(v*v for v in vzorky)/len(vzorky))
            proste = slozka/'proste.mp3'
            uloz_vyrez(zdroj,0,6,proste,Uloha())
            plna = zmer(proste,1)
            for cislo, prechod in enumerate(((1,5),(5,1))):
                cil = slozka/f'prechod{cislo}.mp3'
                uloz_vyrez(zdroj,2,5,cil,Uloha(),[(3,4)],[prechod])
                # Výstupní .1 s = původní 2.1 s, 1.1 s = původní 4.1 s.
                for vystupni, puvodni_cas in ((.1,2.125),(1.1,4.125)):
                    zisk = (prechod[1]-puvodni_cas)/(prechod[1]-prechod[0])
                    self.assertAlmostEqual(zmer(cil,vystupni)/plna,zisk,delta=.025)
                kratky=slozka/f'kratky{cislo}.mp3'
                uloz_vyrez(zdroj,2,3,kratky,Uloha(),(),[prechod])
                self.assertAlmostEqual(zmer(kratky,.1)/plna,(prechod[1]-2.125)/(prechod[1]-prechod[0]),delta=.025)
            self.assertEqual(hashlib.sha256(zdroj.read_bytes()).digest(),puvodni)

if __name__ == '__main__':
    unittest.main()
