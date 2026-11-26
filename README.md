# Hudba do auta 1.1.0

Český program pro výběrové stahování zvuku z YouTube a nedestruktivní dělení nahrávek do MP3.

## Spuštění přenositelné verze

Rozbal **celý ZIP** do libovolné složky a spusť `Hudba_do_auta.exe`.
Python, Node.js ani FFmpeg se nemusí instalovat. Windows 10/11, 64 bitů.
Přenášej celou složku včetně `_internal`, `nastroje` a `Hudba_pomocnik.exe`.
Samotné EXE bez přibalených souborů nestačí. Nahrávky mohou být uloženy kdekoliv.
Program nevyžaduje správce. Pro stažení potřebuje internet, místní střih funguje offline.

Zástupce: pravým tlačítkem na `Hudba_do_auta.exe` → Zobrazit další možnosti →
Odeslat → Plocha (vytvořit zástupce). Po přesunu složky zástupce vytvoř znovu.

## Ovládání

- Stahování: vlož adresu, načti seznam, označ položky a spusť stahování.
- Zastavit ukončí celou frontu včetně pomocných procesů; Přeskočit pouze aktuální položku.
- Editor nabídne poslední dokončené MP3. Rozpracované výřezy nezahodí bez dotazu.
- Levý klik ve stopě posune poslechový kurzor. **⊢ Začátek** a **⊣ Konec** zafixují čas výřezu.
- Levý a pravý klik vymezí pomocný výběr. **× Značky** odstraní jen značky uvnitř, nikoliv zvuk ani názvy.
- Pravé tažení posouvá přiblíženou stopu; samotný pravý klik označuje druhý okraj výběru.
- Kolečko přibližuje kolem myši. Přehrávání má pauzu, pokračování, stop na místě a skok ±5 sekund.
- Import přijímá časové odkazy, `0:00-Název` i `[00:00:00] - Název`, případně samotné názvy.
- Import používá `min:sek` nebo `hod:min:sek`. Ruční pole používají `min:sek:milisekundy`.
- Dvojklik na název bez časů vybere název. Přidat výřez doplní či aktualizuje řádek se shodným názvem.
- Vynechat označený úsek odstraní balast až při exportu. Časová osa originálu se nemění.
- Neúplné časy a duplicitní názvy je nutné před hromadným exportem opravit.
- Pravý klik v textovém poli nabízí Vyjmout, Kopírovat, Vložit a Vybrat vše.
- **Hlasitost** použije šedý výběr: levý klik = 100 %, pravý klik = 0 %. Levý bod před pravým
  znamená zeslabení, opačné pořadí bodů zesílení. Potvrď jedním tlačítkem Hlasitost.
  Žlutá šikmá čára ukazuje přechod. Použije se při exportu, poslech v editoru přehrává originál.
  Mimo označený úsek je původní hlasitost; konec výřezu proto nastav na konec zeslabení,
  případně navazující potlesk vynech. Úpravy lze vybrat v seznamu a vrátit.
- Hotové soubory se nepřepisují a originální nahrávka se nemění.

Paměť v souboru `hudba_pamet.json` vedle programu průběžně (každé 3 sekundy) a při zavření
ukládá nahrávku, výřezy, úpravy, pozici, přiblížení, rozměry okna a pracovní složky.
Po otevření obnoví práci, ale sama nespouští přehrávání ani stahování. Paměť neobsahuje zvuk;
původní nahrávka musí zůstat dostupná na stejné cestě. Při odpojeném disku výřezy nezahodí.
Složka programu musí být zapisovatelná. Paměť se neposílá do GitHubu. Dočasný PCM zvuk pro poslech se vytváří v dočasné složce Windows
a při běžném ukončení se uklidí. Dlouhá alba proto potřebují volné místo na systémovém disku.

## Vývoj a sestavení

1. Windows x64, Python 3.14: `python -m venv .venv`.
2. `.venv\Scripts\python -m pip install -r requirements-lock.txt` (přesné verze vydání).
3. Do `nastroje` vlož oficiální `node.exe` verze 24.11.0 a jeho soubor `LICENSE`.
4. `.venv\Scripts\python -m unittest -v test_hudba test_hudba_editor test_hudba_pamet`.
5. Spusť `sestav.ps1`. Výsledkem je složka v `dist`, ZIP v `vydani` a SHA-256.
6. `dist\Hudba_do_auta\Hudba_pomocnik.exe --overit-balicek` ověří střih, poslech a Stop na syntetickém zvuku.

Zdrojový repozitář neobsahuje uživatelskou hudbu, historii stahování ani údaje z auditu disků.
Vydání a úplný zdrojový archiv mají shodné číslo verze. Podrobnosti závislostí jsou v `TRETI_STRANY.md`.
