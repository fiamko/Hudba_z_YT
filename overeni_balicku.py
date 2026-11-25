"""Ověření přenositelného vydání na syntetickém zvuku, bez uživatelských nahrávek."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import wave
from hudba_zpracovani import Uloha, Preruseno, FFMPEG, SLOZKA_PROGRAMU, uloz_vyrez, nacti_prubeh, zaklad_stahovani
from hudba_prehravac import Prehravac

def over_balicek():
    with tempfile.TemporaryDirectory(prefix='hudba_test_') as slozka:
        zdroj, wav, cil = [Path(slozka) / jmeno for jmeno in ('zdroj.wav', 'poslech.wav', 'výřez.mp3')]
        uloha = Uloha()
        uloha.proved([FFMPEG, '-v', 'error', '-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo', '-t', '3', str(zdroj)])
        otisk = hashlib.sha256(zdroj.read_bytes()).hexdigest()
        delka, vrcholy = nacti_prubeh(zdroj, Uloha(), wav)
        assert abs(delka - 3) < .01 and vrcholy
        uloz_vyrez(zdroj, 0, 3, cil, Uloha(), [(1, 2)])
        kontrola = Path(slozka) / 'kontrola.wav'
        Uloha().proved([FFMPEG, '-v', 'error', '-i', str(cil), str(kontrola)])
        with wave.open(str(kontrola)) as proud:
            assert abs(proud.getnframes() / proud.getframerate() - 2) < .003
        assert hashlib.sha256(zdroj.read_bytes()).hexdigest() == otisk
        prehravac = Prehravac()
        try:
            prehravac.otevri(wav)
            prehravac.presun(1)
            prehravac.prehraj()
            time.sleep(.5)
            prehravac.pauza()
            assert prehravac.pozice() > 1
            prehravac.zastav()
        finally:
            prehravac.zavri()
        # Ověření zastavení skutečného FFmpeg běžícího přes zabaleného hlídače.
        zrusitelna, vysledek = Uloha(), []
        def cekani():
            try:
                zrusitelna.proved([FFMPEG, '-v', 'error', '-re', '-f', 'lavfi', '-i', 'anullsrc', '-f', 'null', '-'])
            except Preruseno:
                vysledek.append('zastaveno')
        vlakno = threading.Thread(target=cekani)
        vlakno.start()
        time.sleep(.7)
        zrusitelna.zrus()
        vlakno.join(5)
        assert not vlakno.is_alive() and vysledek == ['zastaveno']
        verze = Uloha().proved(zaklad_stahovani() + ['--version']).strip()
        node = subprocess.check_output([str(SLOZKA_PROGRAMU/'nastroje'/'node.exe'), '--version'], creationflags=subprocess.CREATE_NO_WINDOW).decode().strip()
        print(json.dumps({'vysledek': 'OK', 'yt_dlp': verze, 'node': node, 'strih_sekund': 2, 'original_zachovan': True, 'stop': True}, ensure_ascii=False))
    return 0
