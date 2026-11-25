# Ověření vydání 1.0.0

Datum: 25. listopadu 2026. Platforma: Windows x64, Python 3.14.

- Všechny 22 regresní testy prošly v čistém sestavovacím virtuálním prostředí.
- Zabalený `Hudba_pomocnik.exe --overit-balicek` prošel ze složky `C:\Windows\Temp`.
- Přibalené FFmpeg vytvořilo syntetický zvuk a exportovalo 2sekundový MP3 z 3sekundového
  zdroje s vynechaným prostředním intervalem. Dekódovaná délka ověřena s tolerancí 3 ms.
- SHA-256 originálu se nezměnil.
- Nativní přehrávač otevřel připravený zvuk a provedl přehrání, pauzu a zastavení.
- Zabalený hlídač zastavil běžící FFmpeg pomocí Windows Job Object.
- Zabalené yt-dlp hlásí 2026.11.23, přibalený Node.js v24.11.0.
- Původní zdrojová verze má samostatné testy pro mikropohyb myši, značky, import,
  aktualizaci názvů na místě, skryté konzole a ochranu hotových souborů.

Nejde o test na druhém čistém fyzickém počítači. Při testu přenositelného pomocníka
nebyl použit systémový Python ani Node.js. Přehrávání vyžaduje dostupné zvukové zařízení.
