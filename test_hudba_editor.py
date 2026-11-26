"""Import popisů, nedestruktivní vynechání, skutečné MCI a návaznost editoru."""
import array
import hashlib
from pathlib import Path
import tempfile
import time
import sys
import tkinter as tk
from types import SimpleNamespace
import unittest
import wave
from unittest.mock import patch
from hudba_zpracovani import (Uloha, FFMPEG, nacti_cas, importuj_zacatky, nacti_vyrezy,
    sluc_vylouceni, zachovane_useky, uloz_vyrez, nacti_prubeh, stahni_polozku)
from hudba_prehravac import Prehravac
from hudba_okno import HudbaDoAuta

ODKAZY = '''[01:38](https://www.youtube.com/watch?v=C3-j8hnxac8&t=98s) Zvedněte kotvy (Sloop John B.)
[04:52](https://www.youtube.com/watch?v=C3-j8hnxac8&t=292s) Láska je věc kouzelná (Love Is Kind, Love Is Wine)
[07:37](https://www.youtube.com/watch?v=C3-j8hnxac8&t=457s&pp=0gcJCWMAwfN6Pr3D) Kingston Town (Jamaica Farewell)&#x20;
[12:33](https://www.youtube.com/watch?v=C3-j8hnxac8&t=753s) Tennessee Waltz
[16:17](https://www.youtube.com/watch?v=C3-j8hnxac8&t=977s) Smutné psaní (A Letter Edged in Black)'''
POMLCKY = '''0:00-From Me To You (Lennon-McCartney)
1:25-I Saw Her Standing There (McCartney)
4:37-All My Loving (McCartney)'''
HODINY = '''[00:00:00]  -  01. Yesterday - The Beatles
[00:02:03]  -  02. The Beatles - Don't Let Me Down
[00:05:20]  -  03. The Beatles - Let It Be
[00:09:22]  -  04. The Beatles - Hello, Goodbye
[00:12:44]  -  05. The Beatles - Come Together
[00:16:56]  -  06. The Beatles - Hey Jude
[00:23:56]  -  07. The Beatles - A Day In The Life'''

def vytvor_ticho(cesta, sekund=10):
    with wave.open(str(cesta), 'wb') as proud:
        proud.setparams((2, 2, 44100, 0, 'NONE', 'not compressed'))
        proud.writeframes(b'\0' * (sekund * 44100 * 4))

class ImportAVynechani(unittest.TestCase):
    def test_import_ocisti_interpunkci_a_hlida_kolize(self):
        vystup = nacti_vyrezy(importuj_zacatky('0:00 Josef Zíma : Chtěl bych si výt?\n0:10 A/B | <živě>*\n0:20 CON', 30), 30)
        self.assertEqual(vystup[0][2], 'Josef Zíma - Chtěl bych si výt.mp3')
        self.assertEqual(vystup[1][2], 'A - B - (živě).mp3')
        self.assertEqual(vystup[2][2], '_CON.mp3')
        with self.assertRaises(ValueError):
            importuj_zacatky('0:00 A?\n0:10 A', 30)

    def test_pomocny_proces_nema_konzoli(self):
        # Kontrolujeme skutečně spuštěného potomka, ne pouze nastavení hlídače.
        vystup = Uloha().proved([sys.executable, '-c',
            'import ctypes; print(ctypes.windll.kernel32.GetConsoleWindow())'])
        self.assertEqual(vystup.strip(), '0')

    def test_vsechny_tri_uzivatelovy_formaty(self):
        prvni = nacti_vyrezy(importuj_zacatky(ODKAZY, 1200), 1200)
        self.assertEqual([r[0] for r in prvni], [98, 292, 457, 753, 977])
        self.assertEqual(prvni[0], (98, 292, 'Zvedněte kotvy (Sloop John B.).mp3'))
        self.assertEqual(prvni[-1][1], 1200)
        druhe = nacti_vyrezy(importuj_zacatky(POMLCKY, 500), 500)
        self.assertEqual([r[0] for r in druhe], [0, 85, 277])
        self.assertIn('Lennon-McCartney', druhe[0][2])
        treti = nacti_vyrezy(importuj_zacatky(HODINY, 1800), 1800)
        self.assertEqual([r[0] for r in treti], [0, 123, 320, 562, 764, 1016, 1436])
        self.assertEqual(treti[1][2], "02. The Beatles - Don't Let Me Down.mp3")
        # Importovaný čas HH:MM:SS se nesmí zaměnit s ručním MM:SS:ms.
        self.assertEqual(nacti_vyrezy(importuj_zacatky('01:02:03 Dlouhé album', 4000), 4000)[0][0], 3723)
        self.assertAlmostEqual(nacti_cas('01:02:003'), 62.003)

    def test_neplatny_import_se_neodhaduje(self):
        for text in ('0:00 Jedna\n0:00 Dvě', '1:00 Jedna\n0:30 Dvě',
                     '00:60 Špatně', '[00:60:00] Špatně', '00:00:000 Chybný formát',
                     '0:00', '10:00 Mimo nahrávku', 'Bez času',
                     '0:00 Stejný název\n0:30 Stejný název'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                importuj_zacatky(text, 600)

    def test_pruniky_a_slouceni(self):
        self.assertEqual(sluc_vylouceni([(3, 6), (1, 4), (6, 8)]), [(1, 8)])
        self.assertEqual(zachovane_useky(2, 9, [(0, 3), (5, 6), (8, 12)]), [(3, 5), (6, 8)])
        self.assertEqual(zachovane_useky(2, 9, [(0, 2), (9, 12)]), [(2, 9)])
        self.assertEqual(zachovane_useky(2, 9, [(0, 12)]), [])

    def test_export_spoji_casti_a_zachova_original(self):
        with tempfile.TemporaryDirectory() as slozka:
            zdroj = Path(slozka) / 'album.wav'
            Uloha().proved([FFMPEG, '-v', 'error', '-f', 'lavfi', '-i',
                'sine=frequency=440:sample_rate=44100:duration=10', str(zdroj)])
            puvodni = hashlib.sha256(zdroj.read_bytes()).digest()
            vyloucene = [(0, 2.5), (4, 5.25), (7.5, 10)]
            for cislo, (od, do) in enumerate(((2, 9), (3, 6), (6, 9))):
                cil = Path(slozka) / f'část {cislo}.mp3'
                uloz_vyrez(zdroj, od, do, cil, Uloha(), vyloucene)
                wav = cil.with_suffix('.wav')
                Uloha().proved([FFMPEG, '-v', 'error', '-i', str(cil), '-c:a', 'pcm_s16le', str(wav)])
                with wave.open(str(wav)) as proud:
                    skutecna_delka = proud.getnframes() / proud.getframerate()
                ocekavana = sum(konec - zacatek for zacatek, konec in zachovane_useky(od, do, vyloucene))
                self.assertAlmostEqual(skutecna_delka, ocekavana, delta=.003)
            self.assertEqual(hashlib.sha256(zdroj.read_bytes()).digest(), puvodni)
            with self.assertRaises(ValueError):
                uloz_vyrez(zdroj, 0, 1, Path(slozka) / 'vse_pryc.mp3', Uloha(), [(0, 2)])
            self.assertFalse((Path(slozka) / 'vse_pryc.mp3').exists())
            self.assertFalse(list(Path(slozka).glob('.rozpracovano_*')))

    def test_stazeni_vraci_jen_dokonceny_soubor(self):
        with tempfile.TemporaryDirectory() as slozka:
            polozka = {'id': 'test1234567', 'poradi': 1}
            uloha = Uloha()
            def dokonceni(prikaz, radek):
                cil = Path(prikaz[prikaz.index('--output') + 1]).parent / '01 - Test [test1234567].mp3'
                cil.write_bytes(b'hotovy soubor')
            with patch.object(uloha, 'proved', dokonceni):
                cesta = stahni_polozku(polozka, slozka, uloha, lambda text: None)
            self.assertTrue(cesta.is_file())
            self.assertEqual(cesta.parent, Path(slozka))
            with patch.object(Uloha, 'proved', side_effect=AssertionError('Znovu se nesmí stahovat')):
                self.assertEqual(stahni_polozku(polozka, slozka, Uloha(), lambda text: None), cesta)

class SkutecnyPrehravac(unittest.TestCase):
    def test_pauza_pokracovani_skoceni_a_stop(self):
        # Tiché PCM: test prověří skutečný zvukový ovladač, ale neruší uživatele.
        with tempfile.TemporaryDirectory() as slozka:
            wav = Path(slozka) / 'tiché ověření.wav'
            vytvor_ticho(wav)
            prehravac = Prehravac()
            try:
                prehravac.otevri(wav)
                self.assertAlmostEqual(prehravac.delka, 10, places=2)
                prehravac.presun(1.25)
                self.assertAlmostEqual(prehravac.pozice(), 1.25, delta=.03)
                prehravac.prehraj()
                # Zvukový ovladač může začít s prodlevou; ověřujeme postup,
                # nikoli rychlost inicializace na právě vytíženém počítači.
                termin = time.monotonic() + 2
                while prehravac.pozice() <= 1.35 and time.monotonic() < termin:
                    time.sleep(.02)
                prehravac.pauza()
                pozice = prehravac.pozice()
                self.assertGreater(pozice, 1.3)
                time.sleep(.15)
                self.assertAlmostEqual(prehravac.pozice(), pozice, delta=.03)
                prehravac.presun(pozice + 5)
                self.assertEqual(prehravac.stav, 'pauza')
                self.assertAlmostEqual(prehravac.pozice(), pozice + 5, delta=.03)
                prehravac.prehraj()
                termin = time.monotonic() + 2
                while prehravac.pozice() <= pozice + 5.1 and time.monotonic() < termin:
                    time.sleep(.02)
                prehravac.presun(prehravac.pozice() - 5)
                self.assertEqual(prehravac.stav, 'hraje')
                zastaveno = prehravac.zastav()
                time.sleep(.15)
                self.assertAlmostEqual(prehravac.pozice(), zastaveno, delta=.03)
                self.assertGreater(zastaveno, pozice)
                prehravac.presun(-100)
                self.assertEqual(prehravac.pozice(), 0)
                prehravac.presun(100)
                self.assertEqual(prehravac.pozice(), 10)
            finally:
                prehravac.zavri()

class NavaznostOkna(unittest.TestCase):
    def setUp(self):
        self.koren = tk.Tk()
        self.koren.withdraw()
        self.pamet_slozka = tempfile.TemporaryDirectory()
        self.aplikace = HudbaDoAuta(self.koren, Path(self.pamet_slozka.name) / 'pamet.json')
        self.koren.update_idletasks()

    def tearDown(self):
        self.aplikace.zavri()
        self.pamet_slozka.cleanup()

    def test_cislovani_se_posouva_s_textem(self):
        self.koren.deiconify()
        self.aplikace.zalozky.select(1)
        pole = self.aplikace.vyrezy
        pole.insert('1.0', '\n'.join(f'Řádek {i}' for i in range(1, 101)))
        self.koren.update()
        pole.yview_moveto(.5)
        self.koren.update()
        prvni = int(pole.index('@0,0').split('.')[0])
        self.assertGreater(prvni, 1)
        self.assertEqual(pole.cisla.itemcget(pole.cisla.find_all()[0], 'text'), str(prvni))
        # Zůstává viditelná celá spodní lišta i při nižším okně.
        self.assertLess(pole.winfo_rooty() + pole.winfo_height(), self.koren.winfo_rooty() + self.koren.winfo_height() - 25)

    def test_poslech_ani_mikrotah_neposune_znacky(self):
        a = self.aplikace
        a.zdroj, a.delka, a.rozsah = Path('album.wav'), 100, 100
        a.od.set('00:10:000')
        a.do.set('00:40:000')
        with patch.object(a.platno, 'winfo_width', return_value=1000), patch.object(a.prehravac, 'presun', side_effect=lambda cas: cas):
            a.zacni_vyber(SimpleNamespace(x=300))
            a.tahni_vyber(SimpleNamespace(x=301))
            a.nastav_konec(SimpleNamespace(x=800))
        self.assertEqual((a.od.get(), a.do.get()), ('00:10:000', '00:40:000'))
        self.assertEqual(a.kurzor, 30)
        a.uloz_znacku(False)
        self.assertEqual(a.do.get(), '00:30:000')

    def test_nazvy_bez_casu_a_prepismi_na_miste(self):
        a = self.aplikace
        a.zdroj, a.delka = Path('album.wav'), 100
        a.pouzij_import('První\nDruhá\nTřetí', pouze_nazvy=True)
        a.od.set('00:10:000')
        a.do.set('00:20:000')
        with patch.object(a.vyrezy, 'index', return_value='2.0'):
            a.vyber_radek(SimpleNamespace(x=5, y=5))
        self.assertEqual(a.jmeno.get(), 'Druhá')
        self.assertEqual(a.od.get(), '00:10:000')
        a.pridej_vyrez()
        a.do.set('00:25:000')
        with patch.object(a, 'exportuj') as export:
            a.uloz_jeden()
            export.assert_called_once_with([(10, 25, 'Druhá.mp3')])
        radky = a.vyrezy.get('1.0', 'end').strip().splitlines()
        self.assertEqual(radky, ['První', '00:10:000 ; 00:25:000 ; Druhá', 'Třetí'])

    def test_mazani_jen_znacek_v_rozsahu(self):
        a = self.aplikace
        a.zdroj, a.delka = Path('album.wav'), 100
        a.vyrezy.insert('1.0', '00:00:000 ; 00:10:000 ; První\n00:20:000 ; 00:30:000 ; Druhá')
        a.vyber_od, a.vyber_do = 5, 25
        a.od.set('00:20:000')
        a.do.set('00:30:000')
        a.smaz_znacky()
        self.assertEqual(a.vyrezy.get('1.0', 'end').strip(), '00:00:000 ;  ; První\n ; 00:30:000 ; Druhá')
        self.assertEqual((a.od.get(), a.do.get()), ('', '00:30:000'))
        self.assertEqual(a.vyloucene, [])

    def test_novy_vyrez_se_vlozi_chronologicky(self):
        a = self.aplikace
        a.zdroj, a.delka = Path('album.wav'), 100
        a.vyrezy.insert('1.0', '00:00:000 ; 00:10:000 ; První\n00:30:000 ; 00:40:000 ; Třetí')
        a.od.set('00:10:000')
        a.do.set('00:20:000')
        a.jmeno.set('Druhá')
        a.pridej_vyrez()
        self.assertIn('Druhá', a.vyrezy.get('2.0', '2.end'))

    def test_nova_operace_vycisti_vypis(self):
        self.aplikace.vypis.insert('1.0', 'Starý výpis')
        with patch('hudba_okno.threading.Thread'):
            self.assertTrue(self.aplikace.spust_praci('seznam', lambda: 'Hotovo'))
        self.assertEqual(self.aplikace.vypis.get('1.0', 'end').strip(), '')
        self.aplikace.bezi = False

    def test_kolecko_drzi_bod_pod_mysi(self):
        aplikace = self.aplikace
        aplikace.zdroj = Path('test.mp3')
        aplikace.delka, aplikace.rozsah, aplikace.zacatek = 600, 200, 100
        with patch.object(aplikace.platno, 'winfo_width', return_value=1000):
            kotva = aplikace.cas_na_x(250)
            aplikace.kolecko(SimpleNamespace(x=250, delta=120))
            self.assertLess(aplikace.rozsah, 200)
            self.assertAlmostEqual(aplikace.cas_na_x(250), kotva)
            aplikace.kolecko(SimpleNamespace(x=250, delta=-120))
            self.assertAlmostEqual(aplikace.rozsah, 200)
            self.assertAlmostEqual(aplikace.zacatek, 100)

    def test_automaticke_nacteni_a_odmitnuti_ztraty_uprav(self):
        aplikace = self.aplikace
        aplikace.posledni_stazeny = Path('posledni.mp3')
        with patch.object(aplikace, 'nacti_zvuk', return_value=True) as nacti:
            aplikace.zkus_automaticky_nacist()
            nacti.assert_not_called()
            aplikace.zalozky.select(1)
            aplikace.bezi = True
            aplikace.zkus_automaticky_nacist()
            nacti.assert_not_called()
            aplikace.bezi = False
            aplikace.zkus_automaticky_nacist()
            nacti.assert_called_once_with(Path('posledni.mp3'))
        aplikace.zdroj = Path('rozpracovany.mp3')
        aplikace.delka = 600
        aplikace.vyrezy.insert('1.0', '00:00:000 ; 01:00:000 ; Moje skladba\n')
        aplikace.vyloucene = [(2, 4)]
        aplikace.posledni_stazeny = Path('nove_stazeny.mp3')
        with patch('hudba_okno.messagebox.askyesno', return_value=False) as dotaz:
            aplikace.zkus_automaticky_nacist()
            aplikace.zkus_automaticky_nacist()
            dotaz.assert_called_once()
        self.assertEqual(aplikace.zdroj, Path('rozpracovany.mp3'))
        self.assertIn('Moje skladba', aplikace.vyrezy.get('1.0', 'end'))
        self.assertEqual(aplikace.vyloucene, [(2, 4)])

    def test_import_a_obnoveni_vylouceneho_useku(self):
        aplikace = self.aplikace
        aplikace.zdroj = Path('album.mp3')
        aplikace.delka = aplikace.rozsah = 1200
        aplikace.vrcholy = array.array('h', [0, 0] * 60000)
        aplikace.pouzij_import(ODKAZY)
        self.assertIn('01:38:000 ; 04:52:000', aplikace.vyrezy.get('1.0', 'end'))
        aplikace.od.set('02:00:000')
        aplikace.do.set('02:05:000')
        aplikace.vylouc_vyber()
        self.assertEqual(aplikace.vyloucene, [(120, 125)])
        aplikace.seznam_vylouceni.selection_set(0)
        aplikace.obnov_vylouceni()
        self.assertEqual(aplikace.vyloucene, [])
        with patch('hudba_okno.messagebox.askyesno', return_value=False):
            self.assertFalse(aplikace.pouzij_import(POMLCKY))
        self.assertIn('Zvedněte kotvy', aplikace.vyrezy.get('1.0', 'end'))

if __name__ == '__main__':
    unittest.main(verbosity=2)
