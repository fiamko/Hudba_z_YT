"""Vlastní jednoduchá vektorová značka: volant a nota, bez cizích grafických podkladů."""
from pathlib import Path
from PIL import Image, ImageDraw

slozka = Path(__file__).resolve().parent
# Velký pracovní rozměr zajistí hladké hrany i v malých velikostech ICO.
obrazek = Image.new('RGBA', (256, 256))
kresba = ImageDraw.Draw(obrazek)
kresba.rounded_rectangle((8, 8, 248, 248), radius=54, fill='#142839')
kresba.ellipse((36, 36, 220, 220), outline='#65d6c4', width=13)
kresba.line((55, 154, 103, 154), fill='#65d6c4', width=12)
kresba.line((153, 154, 201, 154), fill='#65d6c4', width=12)
kresba.line((128, 190, 128, 216), fill='#65d6c4', width=12)
kresba.line((143, 79, 143, 159), fill='white', width=13)
kresba.polygon([(143, 73), (181, 87), (181, 109), (143, 95)], fill='white')
kresba.ellipse((100, 144, 150, 177), fill='white')
obrazek.save(slozka / 'ikona.png')
obrazek.save(slozka / 'ikona.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
(slozka / 'ikona.svg').write_text('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">
<rect x="8" y="8" width="240" height="240" rx="54" fill="#142839"/>
<circle cx="128" cy="128" r="86" fill="none" stroke="#65d6c4" stroke-width="13"/>
<path d="M55 154H103 M153 154H201 M128 190V216" stroke="#65d6c4" stroke-width="12"/>
<path d="M143 79V159" stroke="white" stroke-width="13"/><path d="M143 73L181 87V109L143 95Z" fill="white"/>
<ellipse cx="125" cy="160.5" rx="25" ry="16.5" fill="white"/></svg>''', encoding='utf-8')
