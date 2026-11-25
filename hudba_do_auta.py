"""Spouštěč českého stahovače a editoru hudby."""
import argparse
import sys
from hudba_pomocnik import spust_pomocnika

# Pomocník potřebuje standardní proudy a nevytváří žádné okno Tk.
if __name__ == '__main__' and sys.argv[1:2] in (['--hlidac'], ['--yt-dlp'], ['--overit-balicek']):
    sys.exit(spust_pomocnika())

from hudba_okno import okno
from hudba_zpracovani import Uloha, nacti_seznam, stahni_polozku

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='České stahování a střih hudby.')
    parser.add_argument('--adresa')
    parser.add_argument('--slozka')
    argumenty = parser.parse_args()
    if argumenty.adresa and argumenty.slozka:
        # Zachování původního příkazového rozhraní; okno navíc nabízí výběr položek.
        for polozka in nacti_seznam(argumenty.adresa, Uloha()):
            stahni_polozku(polozka, argumenty.slozka, Uloha(), print)
    elif argumenty.adresa or argumenty.slozka:
        parser.error('Zadej společně --adresa a --slozka.')
    else:
        okno()
