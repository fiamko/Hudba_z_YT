"""Zastavitelné procesy a střih; tento modul nemění původní nahrávky."""
import array
import ctypes
from ctypes import wintypes
import json
import html
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import wave

ZAKLAD = Path(__file__).resolve().parent
SLOZKA_PROGRAMU = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else ZAKLAD
NASTROJE = ZAKLAD / 'hudba_nastroje'
sys.path.insert(0, str(NASTROJE))
import imageio_ffmpeg
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

# Windows Job Object vlastní celý strom procesů včetně FFmpeg a JavaScriptu.
# Zavření posledního popisovače ukončí i potomky při pádu hlavního programu.
class ZakladniLimity(ctypes.Structure):
    _fields_ = [('cas_procesu', ctypes.c_int64), ('cas_ulohy', ctypes.c_int64),
                ('priznaky', wintypes.DWORD), ('minimum', ctypes.c_size_t),
                ('maximum', ctypes.c_size_t), ('aktivnich', wintypes.DWORD),
                ('afinita', ctypes.c_size_t), ('priorita', wintypes.DWORD),
                ('planovani', wintypes.DWORD)]

class Pocitadla(ctypes.Structure):
    _fields_ = [(jmeno, ctypes.c_uint64) for jmeno in
                ('cteni', 'zapis', 'ostatni', 'bajty_cteni', 'bajty_zapis', 'bajty_ostatni')]

class RozsireneLimity(ctypes.Structure):
    _fields_ = [('zakladni', ZakladniLimity), ('pocitadla', Pocitadla),
                ('pamet_procesu', ctypes.c_size_t), ('pamet_ulohy', ctypes.c_size_t),
                ('maximum_procesu', ctypes.c_size_t), ('maximum_ulohy', ctypes.c_size_t)]

jadro = ctypes.WinDLL('kernel32', use_last_error=True)
jadro.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
jadro.CreateJobObjectW.restype = wintypes.HANDLE
jadro.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
jadro.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
jadro.CloseHandle.argtypes = [wintypes.HANDLE]

class Preruseno(Exception):
    pass

class Uloha:
    """Jedna zrušitelná operace. Po zrušení už nesmí spustit další proces."""
    def __init__(self):
        self.zamek = threading.Lock()
        self.zrusena = threading.Event()
        self.skupina = None
        self.proces = None

    def over(self):
        if self.zrusena.is_set():
            raise Preruseno('Operace byla zastavena.')

    def zrus(self):
        with self.zamek:
            self.zrusena.set()
            if self.skupina:
                jadro.CloseHandle(self.skupina)
                self.skupina = None

    def proved(self, prikaz, radek=None):
        # Hlídač čeká na jediný bajt. Skutečný nástroj tedy nezačne dříve,
        # než ho přiřadíme do skupiny, kterou lze celou spolehlivě ukončit.
        hlidac = ('import sys,json,subprocess; '
                  'sys.stdin.buffer.read(1); '
                  'sys.exit(subprocess.call(json.loads(sys.argv[1]),stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW))')
        nastaveni = os.environ.copy()
        nastaveni['PYTHONPATH'] = str(NASTROJE)
        nastaveni['PYTHONIOENCODING'] = 'utf-8'
        with self.zamek:
            self.over()
            skupina = jadro.CreateJobObjectW(None, None)
            if not skupina:
                raise ctypes.WinError(ctypes.get_last_error())
            limity = RozsireneLimity()
            limity.zakladni.priznaky = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            try:
                if not jadro.SetInformationJobObject(skupina, 9, ctypes.byref(limity), ctypes.sizeof(limity)):
                    raise ctypes.WinError(ctypes.get_last_error())
                spoustec = ([str(SLOZKA_PROGRAMU / 'Hudba_pomocnik.exe'), '--hlidac', json.dumps(prikaz)]
                    if getattr(sys, 'frozen', False) else [sys.executable, '-u', '-c', hlidac, json.dumps(prikaz)])
                proces = subprocess.Popen(spoustec,
                    env=nastaveni, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                    creationflags=subprocess.CREATE_NO_WINDOW)
                if not jadro.AssignProcessToJobObject(skupina, wintypes.HANDLE(int(proces._handle))):
                    chyba = ctypes.WinError(ctypes.get_last_error())
                    proces.kill()
                    proces.wait()
                    raise chyba
                self.skupina, self.proces = skupina, proces
                proces.stdin.write('\n')
                proces.stdin.flush()
                proces.stdin.close()
            except Exception:
                jadro.CloseHandle(skupina)
                raise
        vystup = []
        try:
            for text in proces.stdout:
                vystup.append(text)
                if radek:
                    radek(text)
            kod = proces.wait()
            self.over()
            if kod:
                raise RuntimeError('Nástroj operaci nedokončil:\n' + ''.join(vystup[-12:]))
            return ''.join(vystup)
        finally:
            proces.stdout.close()
            with self.zamek:
                if self.skupina:
                    jadro.CloseHandle(self.skupina)
                    self.skupina = None
                self.proces = None

def zaklad_stahovani():
    node = SLOZKA_PROGRAMU / 'nastroje' / 'node.exe'
    if not node.exists():
        node = Path(shutil.which('node') or r'C:\svoje_programy\node\node.exe')
    if not node.exists():
        raise RuntimeError('Chybí přibalený nastroje/node.exe. Rozbal celý přenositelný balíček.')
    prikaz = ([str(SLOZKA_PROGRAMU / 'Hudba_pomocnik.exe'), '--yt-dlp']
        if getattr(sys, 'frozen', False) else [sys.executable, '-m', 'yt_dlp'])
    return prikaz + ['--ignore-config', '--no-color', '--newline', '--js-runtimes', 'node:' + str(node)]

def over_adresu(adresa):
    from urllib.parse import urlparse
    adresa = adresa.strip()
    if urlparse(adresa).hostname not in ('youtube.com', 'www.youtube.com', 'music.youtube.com', 'm.youtube.com', 'youtu.be'):
        raise ValueError('Vlož adresu videa, playlistu nebo kanálu YouTube.')
    return adresa

def nacti_seznam(adresa, uloha):
    # Výpis po položkách zvládá i kanál. Načítají se jen názvy, nikoli hudba.
    vystup = uloha.proved(zaklad_stahovani() + ['--yes-playlist', '--flat-playlist',
                             '--dump-json', '--skip-download', '--', over_adresu(adresa)])
    polozky, zname = [], set()
    def pridej(zaznam):
        if 'entries' in zaznam:
            for vnoreny in zaznam['entries'] or []:
                if vnoreny:
                    pridej(vnoreny)
            return
        identifikator = zaznam.get('id', '')
        if re.fullmatch(r'[A-Za-z0-9_-]{11}', identifikator) and identifikator not in zname:
            zname.add(identifikator)
            polozky.append({'id': identifikator, 'nazev': zaznam.get('title') or identifikator,
                            'sekund': zaznam.get('duration'), 'poradi': len(polozky) + 1})
    for radek in vystup.splitlines():
        if radek.startswith('{'):
            pridej(json.loads(radek))
    if not polozky:
        raise ValueError('Na této adrese nebyla nalezena žádná dostupná videa. Zkus adresu konkrétního playlistu nebo záložky Videa.')
    return polozky

def stahni_polozku(polozka, cil, uloha, radek):
    cil = Path(cil)
    cil.mkdir(parents=True, exist_ok=True)
    uloha.over()
    archiv = cil / '.stazene_hudba.txt'
    zaznam = 'youtube ' + polozka['id']
    hotove = [p for p in cil.glob('*.mp3') if '[' + polozka['id'] + ']' in p.name]
    if hotove and archiv.exists() and zaznam in archiv.read_text(encoding='utf-8').splitlines():
        radek('Tato položka už je stažená.\n')
        return hotove[0]
    # Rozpracovaný převod je oddělený od hotových MP3. Stop/přeskočení jej uklidí.
    with tempfile.TemporaryDirectory(prefix='.hudba_rozpracovano_', dir=cil) as pracovni:
        prikaz = zaklad_stahovani() + ['--no-playlist', '--ffmpeg-location', FFMPEG,
            '--format', 'bestaudio/best', '--extract-audio', '--audio-format', 'mp3',
            '--audio-quality', '192K', '--no-overwrites', '--windows-filenames',
            '--output', str(Path(pracovni) / (f'{polozka["poradi"]:02d} - %(title)s [%(id)s].%(ext)s')),
            '--', 'https://www.youtube.com/watch?v=' + polozka['id']]
        uloha.proved(prikaz, radek)
        uloha.over()
        soubory = list(Path(pracovni).glob('*.mp3'))
        if len(soubory) != 1:
            raise RuntimeError('Nástroj nevytvořil právě jeden dokončený MP3 soubor.')
        os.rename(soubory[0], cil / soubory[0].name)
        # Evidenci zapisujeme až po bezpečném zveřejnění dokončeného souboru.
        with archiv.open('a', encoding='utf-8') as proud:
            proud.write(zaznam + '\n')
        return cil / soubory[0].name

def nacti_cas(text):
    # Formát min:sek:milisekundy; minuty mohou přesáhnout 59 u dlouhých alb.
    shoda = re.fullmatch(r'\s*(\d+):([0-5]?\d)(?::(\d{1,3}))?\s*', text)
    if not shoda:
        raise ValueError('Čas zadej jako min:sek:ms, například 03:25:500.')
    minuty, sekundy, milisekundy = shoda.groups()
    if milisekundy and len(milisekundy) != 3:
        raise ValueError('Milisekundy zadej třemi číslicemi, například 03:25:050.')
    return int(minuty) * 60 + int(sekundy) + int(milisekundy or 0) / 1000

def zapis_cas(sekundy):
    hodnota = max(0, round(sekundy * 1000))
    return f'{hodnota // 60000:02d}:{hodnota // 1000 % 60:02d}:{hodnota % 1000:03d}'

def over_usek(od, do, delka):
    if not (0 <= od < do <= delka + 0.001):
        raise ValueError('Musí platit: 0 ≤ OD < DO ≤ délka nahrávky.')

def nazev_souboru(text):
    text = text.strip()
    if not text or re.search(r'[<>:"/\\|?*\x00-\x1f]', text) or text.endswith(('.', ' ')):
        raise ValueError('Název skladby nesmí být prázdný ani obsahovat znaky < > : " / \\ | ? *.')
    if re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', text, re.I):
        raise ValueError('Tento název je vyhrazený systémem Windows.')
    return text if text.lower().endswith('.mp3') else text + '.mp3'

def nacti_vyrezy(text, delka):
    vysledek, jmena = [], set()
    for cislo, radek in enumerate(text.splitlines(), 1):
        if not radek.strip():
            continue
        casti = radek.split(';', 2)
        try:
            if len(casti) != 3:
                raise ValueError('Použij OD ; DO ; název skladby.')
            od, do = nacti_cas(casti[0]), nacti_cas(casti[1])
            over_usek(od, do, delka)
            jmeno = nazev_souboru(casti[2])
            if jmeno.casefold() in jmena:
                raise ValueError('Dvě skladby mají stejný název.')
            jmena.add(jmeno.casefold())
            vysledek.append((od, do, jmeno))
        except ValueError as chyba:
            raise ValueError(f'Řádek {cislo}: {chyba}') from chyba
    if not vysledek:
        raise ValueError('Nejprve přidej alespoň jeden výřez do seznamu.')
    return vysledek

def importuj_zacatky(text, delka):
    """Popis videa používá MM:SS nebo HH:MM:SS, nikdy milisekundy."""
    zacatky = []
    vzor = re.compile(r'^\s*(?:[-*]\s+)?(?:\[(\d+:\d{2}(?::\d{2})?)\](?:\([^\n]*?\))?|(\d+:\d{2}(?::\d{2})?))(?![\d:])\s*(?:[-–—]\s*)?(.*)$')
    for cislo, radek in enumerate(html.unescape(text).splitlines(), 1):
        radek = radek.strip().rstrip('\\').strip()
        if not radek:
            continue
        shoda = vzor.fullmatch(radek)
        if not shoda:
            raise ValueError(f'Řádek {cislo}: očekávám začátek skladby a její název, například 1:25-Název.')
        casti = (shoda[1] or shoda[2]).split(':')
        cisla = [int(cast) for cast in casti]
        if cisla[-1] >= 60 or (len(cisla) == 3 and cisla[-2] >= 60):
            raise ValueError(f'Řádek {cislo}: sekundy (a minuty za hodinami) musí být menší než 60.')
        sekundy = cisla[0] * 60 + cisla[1] if len(cisla) == 2 else cisla[0] * 3600 + cisla[1] * 60 + cisla[2]
        if not 0 <= sekundy < delka:
            raise ValueError(f'Řádek {cislo}: začátek leží mimo délku otevřené nahrávky.')
        if zacatky and sekundy <= zacatky[-1][0]:
            raise ValueError(f'Řádek {cislo}: začátky skladeb musí být v rostoucím pořadí a nesmí se opakovat.')
        try:
            jmeno = nazev_souboru(ocisti_nazev(shoda[3]))
        except ValueError as chyba:
            raise ValueError(f'Řádek {cislo}: {chyba}') from chyba
        zacatky.append((sekundy, jmeno))
    if not zacatky:
        raise ValueError('Vlož alespoň jeden řádek se začátkem a názvem skladby.')
    # Stejná validace názvů a duplicit jako u ručně zadaného seznamu.
    vystup = '\n'.join(f'{zapis_cas(od)} ; {zapis_cas(zacatky[i + 1][0] if i + 1 < len(zacatky) else delka)} ; {jmeno[:-4]}'
                         for i, (od, jmeno) in enumerate(zacatky))
    nacti_vyrezy(vystup, delka)
    return vystup + '\n'

def ocisti_nazev(text):
    """Při importu převede interpunkci zakázanou ve Windows na čitelný název."""
    # Ručně psané názvy nadále ověřujeme; import ukáže upravený název před exportem.
    text = text.translate(str.maketrans({':': ' - ', '/': ' - ', '\\': ' - ',
        '|': ' - ', '"': '“', '<': '(', '>': ')', '?': '', '*': ''}))
    text = re.sub(r'[\x00-\x1f]', '', text)
    text = re.sub(r'\s+', ' ', text).strip().rstrip('. ')
    if re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', text, re.I):
        text = '_' + text
    return text

def rozpracovany_radek(text):
    """Seznam může obsahovat samotný název i výřez s jedním chybějícím časem."""
    casti = text.strip().split(';', 2)
    if len(casti) == 1:
        return None, None, nazev_souboru(ocisti_nazev(casti[0]))
    if len(casti) != 3:
        raise ValueError('Použij samotný název, nebo OD ; DO ; název.')
    return (nacti_cas(casti[0]) if casti[0].strip() else None,
            nacti_cas(casti[1]) if casti[1].strip() else None,
            nazev_souboru(ocisti_nazev(casti[2])))

def zapis_rozpracovany(od, do, jmeno):
    nazev = jmeno[:-4] if jmeno.lower().endswith('.mp3') else jmeno
    if od is None and do is None:
        return nazev
    return f'{zapis_cas(od) if od is not None else ""} ; {zapis_cas(do) if do is not None else ""} ; {nazev}'

def sluc_vylouceni(intervaly):
    """Spojí překrývající se intervaly na původní, neposunuté časové ose."""
    vysledek = []
    for od, do in sorted(intervaly):
        if not 0 <= od < do:
            raise ValueError('Vynechávaný úsek musí mít kladnou délku a nezáporný začátek.')
        if vysledek and od <= vysledek[-1][1]:
            vysledek[-1] = (vysledek[-1][0], max(do, vysledek[-1][1]))
        else:
            vysledek.append((od, do))
    return vysledek

def zachovane_useky(od, do, vyloucene):
    vysledek, zacatek = [], od
    for vlevo, vpravo in sluc_vylouceni(vyloucene):
        if vpravo <= zacatek or vlevo >= do:
            continue
        if vlevo > zacatek:
            vysledek.append((zacatek, min(vlevo, do)))
        zacatek = max(zacatek, vpravo)
        if zacatek >= do:
            break
    if zacatek < do:
        vysledek.append((zacatek, do))
    return vysledek

def nacti_prubeh(zdroj, uloha, wav_poslech=None):
    # Pracovní WAV slouží pouze k náhledu; originál zůstává beze změny.
    with tempfile.TemporaryDirectory(prefix='hudba_prubeh_') as slozka:
        wav = Path(slozka) / 'nahled.wav'
        prikaz = [FFMPEG, '-nostdin', '-v', 'error', '-i', str(zdroj), '-vn',
                  '-ac', '1', '-ar', '8000', '-c:a', 'pcm_s16le', str(wav)]
        if wav_poslech is not None:
            # PCM WAV poskytuje spolehlivé přehrávání, pauzu i přesné hledání
            # bez závislosti na kodecích Windows. Připravuje se na pozadí.
            prikaz += ['-vn', '-ac', '2', '-ar', '44100', '-c:a', 'pcm_s16le', str(wav_poslech)]
        uloha.proved(prikaz)
        vrcholy = array.array('h')
        with wave.open(str(wav), 'rb') as proud:
            delka = proud.getnframes() / proud.getframerate()
            while blok := proud.readframes(160):
                uloha.over()
                vzorky = array.array('h', blok)
                vrcholy.extend((min(vzorky), max(vzorky)))
    return delka, vrcholy  # Jedna dvojice minimum/maximum na 20 ms.

def filtr_hlasitosti(prechody, zacatek, konec):
    """Levý klik má zisk 1, pravý 0; časy zůstávají v původní nahrávce."""
    vyrazy = []
    for plna, nula in prechody:
        if plna == nula:
            raise ValueError('Přechod hlasitosti musí mít nenulovou délku.')
        od, do = sorted((plna, nula))
        if od < konec and do > zacatek:
            # Výpočet po jednotlivých vzorcích funguje i při střihu uprostřed
            # přechodu a před vynecháním části nahrávky. Mimo úsek je zisk 1.
            cas = f'(t+{zacatek:.6f})'
            vyrazy.append(f'if(between({cas},{od:.6f},{do:.6f}),({nula:.6f}-{cas})/({nula-plna:.6f}),1)')
    return "aeval='val(ch)*" + '*'.join(vyrazy) + "':c=same" if vyrazy else 'anull'


def uloz_vyrez(zdroj, od, do, cil, uloha, vyloucene=(), prechody=()):
    cil = Path(cil)
    if cil.resolve() == Path(zdroj).resolve() or cil.exists():
        raise ValueError('Cílový soubor již existuje. Zvol jiný název: ' + cil.name)
    casti = zachovane_useky(od, do, vyloucene)
    if not casti:
        raise ValueError('Celá skladba je označená k vynechání: ' + cil.name)
    cil.parent.mkdir(parents=True, exist_ok=True)
    popisovac, docasny = tempfile.mkstemp(prefix='.rozpracovano_', suffix='.mp3', dir=cil.parent)
    os.close(popisovac)
    try:
        # Překódování umožňuje přesný střih, nezávislý na hranicích MP3 rámců.
        if len(casti) == 1:
            zacatek, konec = casti[0]
            prikaz = [FFMPEG, '-nostdin', '-v', 'error', '-y', '-ss', f'{zacatek:.3f}',
                      '-i', str(zdroj), '-t', f'{konec - zacatek:.3f}', '-vn', '-map', '0:a:0']
            if prechody:
                prikaz += ['-af', filtr_hlasitosti(prechody, zacatek, konec)]
        else:
            # Jedna skladba může mít vynechaný i prostředek. Zbylé části spojíme
            # v jednom průchodu; časy filtrů jsou relativní vůči začátku skladby.
            pocet = len(casti)
            filtry = [f'[0:a:0]{filtr_hlasitosti(prechody, od, do)},asplit={pocet}' + ''.join(f'[a{i}]' for i in range(pocet))]
            for i, (zacatek, konec) in enumerate(casti):
                filtry.append(f'[a{i}]atrim=start={zacatek - od:.3f}:end={konec - od:.3f},asetpts=PTS-STARTPTS[v{i}]')
            filtry.append(''.join(f'[v{i}]' for i in range(pocet)) + f'concat=n={pocet}:v=0:a=1[vystup]')
            prikaz = [FFMPEG, '-nostdin', '-v', 'error', '-y', '-ss', f'{od:.3f}',
                      '-t', f'{do - od:.3f}', '-i', str(zdroj), '-filter_complex', ';'.join(filtry), '-map', '[vystup]']
        uloha.proved(prikaz + ['-c:a', 'libmp3lame', '-b:a', '192k', '-ar', '44100',
                               '-metadata', 'title=' + cil.stem, docasny])
        uloha.over()
        # Na Windows rename nepřepisuje existující cíl. Zveřejní se jen hotový soubor.
        os.rename(docasny, cil)
    finally:
        if os.path.exists(docasny):
            os.unlink(docasny)

