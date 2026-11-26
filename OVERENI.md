# Ověření vydání 1.1.0

Datum: 26. listopadu 2026. Platforma: Windows x64, Python 3.14.

- 28 regresních testů: původní zastavení potomků, přeskočení fronty, skryté konzole,
  import časů, bezpečné soubory, přesný střih, vynechání, poslech a značky.
- Nové testy: pravé menu Kopírovat/Vložit, pravé tažení oproti kliknutí,
  zachování polohy dlouhého seznamu a vrácení přechodu hlasitosti.
- Restart editoru obnovil nahrávku, texty, složky, kurzor, přiblížení i efekty.
- Skutečný export sinusového zvuku ověřil RMS amplitudu zeslabení i zesílení,
  výřez uprostřed přechodu a přechod přes vynechaný interval (tolerance zisku 0,025).
- SHA-256 zdroje zůstal beze změny.
- Zabalený pomocník prošel zkouškou --overit-balicek: přesný střih,
  nativní přehrávání, pauza a zastavení FFmpeg pomocí Windows Job Object.
- Zabalené okno nastartovalo s testovací pamětí a průběžně ji uložilo.
- Geometrie byla ověřena programově. Vizuální kontrola nového okna nebyla dokončena,
  protože služba pro ovládání plochy neodpovídala.

Přechody hlasitosti se uplatní při exportu; poslech v editoru přehrává originál.
Testy nebyly provedeny na druhém čistém fyzickém počítači.
