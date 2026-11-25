"""Přibalí původní licenční texty závislostí a inventář verzí."""
import importlib.metadata
from pathlib import Path
import shutil
import sys
import subprocess
import imageio_ffmpeg

cil = Path(__file__).resolve().parent / 'dist' / 'Hudba_do_auta' / 'licence'
cil.mkdir(exist_ok=True)
inventar = []
for balicek in sorted(importlib.metadata.distributions(), key=lambda b: b.metadata['Name'].lower()):
    jmeno = balicek.metadata['Name']
    inventar.append(f'{jmeno}=={balicek.version}')
    for soubor in balicek.files or []:
        if any(klic in soubor.name.lower() for klic in ('license', 'licence', 'copying', 'notice')):
            zdroj = Path(balicek.locate_file(soubor))
            if zdroj.is_file():
                slozka = cil / jmeno
                slozka.mkdir(exist_ok=True)
                shutil.copy2(zdroj, slozka / (str(soubor).replace('/', '_').replace('\\', '_')))
python_licence = Path(sys.base_prefix) / 'LICENSE.txt'
if python_licence.exists():
    shutil.copy2(python_licence, cil / 'Python-LICENSE.txt')
for soubor in (Path(sys.base_prefix) / 'tcl').rglob('license.terms'):
    shutil.copy2(soubor, cil / ('TclTk-' + soubor.parent.name + '-license.txt'))
for volba, jmeno in (('-L', 'FFmpeg-licence.txt'), ('-version', 'FFmpeg-sestaveni.txt')):
    vystup = subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(), volba], stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    (cil / jmeno).write_bytes(vystup)
gpl = Path(__file__).resolve().parent / 'GPL-3.0.txt'
if gpl.exists():
    shutil.copy2(gpl, cil / gpl.name)
(cil / 'verze-zavislosti.txt').write_text('\n'.join(inventar) + '\n', encoding='utf-8')
