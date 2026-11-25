# Přibalené nástroje a licence

Původní licenční texty a inventář verzí jsou ve složce `licence` vydání.
Nástroje zůstávají samostatnými komponentami se svými licencemi.

- Python 3.14: https://www.python.org/ — licence PSF.
- Tcl/Tk: https://www.tcl.tk/ — licence Tcl/Tk (součást běhového prostředí Pythonu).
- yt-dlp 2026.11.23: https://github.com/yt-dlp/yt-dlp — Unlicense; další závislosti mají vlastní licence.
- yt-dlp-ejs 0.8.0: https://github.com/yt-dlp/ejs — licenční text je přiložen.
- imageio-ffmpeg 0.6.0: https://github.com/imageio/imageio-ffmpeg — BSD; samotné FFmpeg má samostatnou licenci.
- FFmpeg 7.1: https://ffmpeg.org/ — GPL v3 nebo novější, přibalená Windows sestava z balíčku imageio-ffmpeg.
  Použité volby sestavení vypíše `ffmpeg -version`; licenční podmínky `ffmpeg -L`.
  Zdrojové kódy a recept sestavení distribuované binárky: https://github.com/imageio/imageio-ffmpeg/tree/v0.6.0/binaries.
- Node.js 24.11.0: https://nodejs.org/dist/v24.11.0/ — MIT a licence přibalených komponent, v `nastroje/LICENSE`.
- PyInstaller: https://pyinstaller.org/ — GPL s výjimkou pro distribuci vytvořených aplikací.

Ikona je vlastní geometrická kresba projektu, zdroj je `ikona.svg` a `vytvor_ikonu.py`.
Repozitář je soukromý; tím se nemění licence přibalených komponent.
