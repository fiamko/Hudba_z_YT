"""Malý atomický soubor paměti; neobsahuje zvuk ani přihlašovací údaje."""
import json
import os
import sys
from pathlib import Path


def cesta_pameti():
    # Přenosná verze nosí paměť vedle EXE, zdrojová vedle skriptu.
    slozka = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent
    return slozka / 'hudba_pamet.json'


def nacti_pamet(cesta):
    if not cesta.exists():
        return {}
    obsah = json.loads(cesta.read_text(encoding='utf-8'))
    if not isinstance(obsah, dict) or obsah.get('verze') != 1:
        raise ValueError('Neznámý formát paměti programu.')
    return obsah


def zapis_pamet(cesta, obsah):
    # Náhrada až po úplném zápisu zachová předchozí paměť při přerušení.
    docasny = cesta.with_suffix('.tmp')
    with docasny.open('w', encoding='utf-8') as proud:
        json.dump({'verze': 1, **obsah}, proud, ensure_ascii=False, indent=2, allow_nan=False)
        proud.flush()
        os.fsync(proud.fileno())
    os.replace(docasny, cesta)
