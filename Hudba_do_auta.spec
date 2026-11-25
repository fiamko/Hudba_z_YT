# -*- mode: python ; coding: utf-8 -*-
# Dva vstupy sdílejí knihovny: okno bez konzole a skrytý pomocník s proudy.
from PyInstaller.utils.hooks import collect_all, copy_metadata

data, knihovny, importy = [], [], []
for balicek in ('yt_dlp', 'yt_dlp_ejs', 'imageio_ffmpeg'):
    d, k, i = collect_all(balicek)
    data += d
    knihovny += k
    importy += i
data += [('ikona.ico', '.')]
data += copy_metadata('yt-dlp') + copy_metadata('yt-dlp-ejs')
a = Analysis(['hudba_do_auta.py'], pathex=[], binaries=knihovny, datas=data,
             hiddenimports=importy, hookspath=[], hooksconfig={}, runtime_hooks=[],
             excludes=['PIL', 'unittest'], noarchive=False)
pyz = PYZ(a.pure)
okno = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Hudba_do_auta',
           debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
           console=False, icon='ikona.ico', version='verze_windows.txt')
pomocnik = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Hudba_pomocnik',
           debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
           console=True, icon='ikona.ico', version='verze_windows.txt')
balicek = COLLECT(okno, pomocnik, a.binaries, a.datas, strip=False, upx=False, name='Hudba_do_auta')
