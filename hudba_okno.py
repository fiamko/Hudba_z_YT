"""České okno pro výběr stahování a nedestruktivní střih hudby."""
from pathlib import Path
import queue
import json
import tempfile
import threading
import tkinter as tk
import uuid
from tkinter import ttk, filedialog, messagebox, font
from tkinter.scrolledtext import ScrolledText
from hudba_zpracovani import (Uloha, Preruseno, nacti_seznam, stahni_polozku,
    nacti_cas, zapis_cas, over_usek, nazev_souboru, nacti_vyrezy, nacti_prubeh,
    uloz_vyrez, importuj_zacatky, sluc_vylouceni, zachovane_useky,
    rozpracovany_radek, zapis_rozpracovany, ocisti_nazev)
from hudba_prehravac import Prehravac
from hudba_pamet import cesta_pameti, nacti_pamet, zapis_pamet

class CislovanyText(ScrolledText):
    """Čísla patří k původním řádkům textu a posouvají se společně s nimi."""
    def __init__(self, rodic, **volby):
        super().__init__(rodic, **volby)
        self.cisla = tk.Canvas(self.frame, width=42, height=1, highlightthickness=0, background='#e8e8e8')
        self.cisla.pack(side='left', fill='y', before=self._w)
        self.configure(yscrollcommand=self.posun_cisel)
        self.bind('<Configure>', self.prekresli_cisla, add=True)
        self.bind('<<Modified>>', self.zmena_textu, add=True)

    def posun_cisel(self, zacatek, konec):
        self.vbar.set(zacatek, konec)
        self.after_idle(self.prekresli_cisla)

    def zmena_textu(self, udalost=None):
        if self.edit_modified():
            self.edit_modified(False)
            self.after_idle(self.prekresli_cisla)

    def prekresli_cisla(self, udalost=None):
        self.cisla.delete('all')
        radek = int(self.index('@0,0').split('.')[0])
        while True:
            misto = self.dlineinfo(f'{radek}.0')
            if misto is None:
                break
            self.cisla.create_text(36, misto[1], anchor='ne', text=str(radek), font=self.cget('font'), fill='#555555')
            radek += 1

class HudbaDoAuta:
    def __init__(self, hlavni, pamet=None):
        self.hlavni = hlavni
        self.cesta_pameti = Path(pamet) if pamet is not None else cesta_pameti()
        self.obnovovana_pamet = None
        self.posledni_slozka = ''
        self.posledni_zapis = None
        self.chyba_pameti = False
        hlavni.title('Hudba do auta 1.1.0 – stahování a střih')
        ikona = Path(__file__).resolve().parent / 'ikona.ico'
        if ikona.exists():
            hlavni.iconbitmap(str(ikona))
        # Necháme místo na záhlaví a hlavní panel Windows i na nižší obrazovce.
        vyska_okna = min(740, hlavni.winfo_screenheight() - 100)
        hlavni.geometry(f'1120x{vyska_okna}')
        hlavni.minsize(1000, min(650, vyska_okna))
        self.tucne = font.nametofont('TkDefaultFont').copy()
        self.tucne.configure(weight='bold')
        self.cas_pismo = self.tucne.copy()
        self.cas_pismo.configure(size=-(font.nametofont('TkDefaultFont').metrics('linespace') + 2))
        self.zpravy = queue.Queue()
        self.zamek = threading.Lock()
        self.zastaveno = threading.Event()
        self.aktualni = None
        self.bezi = False
        self.druh = ''
        self.zavirani = False
        self.docasne = tempfile.TemporaryDirectory(prefix='hudba_poslech_')
        self.prehravac = Prehravac()
        self.wav_poslech = None
        self.posledni_stazeny = None
        self.automaticky_reseny = None
        self.chyba_poslechu = False
        self.stav = tk.StringVar(value='Načti seznam videí, nebo otevři nahrávku na záložce Střih hudby.')
        lista = ttk.Frame(hlavni, padding=(10, 5))
        lista.pack(fill='x')
        ttk.Label(lista, textvariable=self.stav, wraplength=730, font=self.tucne).pack(side='left', fill='x', expand=True)
        self.preskocit = ttk.Button(lista, text='Přeskočit aktuální', command=self.preskoc, state='disabled')
        self.preskocit.pack(side='right', padx=6)
        ttk.Button(lista, text='■ Zastavit', command=self.zastav).pack(side='right', padx=6)
        zalozky = ttk.Notebook(hlavni)
        self.zalozky = zalozky
        zalozky.pack(fill='both', expand=True, padx=10, pady=(0, 10))
        stahovani, strih = ttk.Frame(zalozky, padding=10), ttk.Frame(zalozky, padding=10)
        zalozky.add(stahovani, text='  Stahování z YouTube  ')
        zalozky.add(strih, text='  Střih hudby  ')
        self.sestav_stahovani(stahovani)
        self.sestav_strih(strih)
        zalozky.bind('<<NotebookTabChanged>>', lambda udalost: self.zkus_automaticky_nacist(pri_prepnuti=True))
        hlavni.protocol('WM_DELETE_WINDOW', self.zavri)
        self.pridej_textova_menu(hlavni)
        hlavni.after_idle(self.obnov_pamet)
        hlavni.after(3000, self.prubezne_uloz)
        hlavni.after(100, self.aktualizuj)

    def pridej_textova_menu(self, prvek):
        """Pravý klik zachová označený text, místo aby přesouval kurzor."""
        if isinstance(prvek, (tk.Text, tk.Entry, ttk.Entry)):
            menu = tk.Menu(prvek, tearoff=False)
            for popis, udalost in [('Vyjmout', '<<Cut>>'), ('Kopírovat', '<<Copy>>'),
                                   ('Vložit', '<<Paste>>'), ('Vybrat vše', '<<SelectAll>>')]:
                menu.add_command(label=popis, command=lambda u=udalost, p=prvek: p.event_generate(u))
            def otevri(udalost):
                prvek.focus_set()
                try:
                    menu.tk_popup(udalost.x_root, udalost.y_root)
                finally:
                    menu.grab_release()
                return 'break'
            prvek.bind('<Button-3>', otevri)
            prvek.textove_menu = menu
        for potomek in prvek.winfo_children():
            self.pridej_textova_menu(potomek)

    def stav_editoru(self):
        if self.obnovovana_pamet is not None:
            pamet = dict(self.obnovovana_pamet)
            if not self.bezi:
                pamet['vyrezy'] = self.vyrezy.get('1.0', 'end-1c')
            return pamet
        return dict(zdroj=str(self.zdroj) if self.zdroj else '',
            vyrezy=self.vyrezy.get('1.0', 'end-1c'), od=self.od.get(), do=self.do.get(),
            jmeno=self.jmeno.get(), vyloucene=self.vyloucene, prechody=self.prechody,
            kurzor=self.kurzor, zacatek=self.zacatek, rozsah=self.rozsah,
            vyber_od=self.vyber_od, vyber_do=self.vyber_do,
            pohled=self.vyrezy.yview()[0], radek=self.radek_vyrezu)

    def uloz_pamet(self):
        obsah = dict(editor=self.stav_editoru(), cil=self.cil.get(), cil_strihu=self.cil_strihu.get(),
            adresa=self.adresa.get(), slozka=self.posledni_slozka,
            zalozka=self.zalozky.index(self.zalozky.select()), geometrie=self.hlavni.geometry(),
            posledni=str(self.posledni_stazeny) if self.posledni_stazeny else '')
        try:
            if obsah != self.posledni_zapis:
                zapis_pamet(self.cesta_pameti, obsah)
                # Kopie zabrání tomu, aby další změna seznamu skryla změnu paměti.
                self.posledni_zapis = json.loads(json.dumps(obsah))
            self.chyba_pameti = False
            return True
        except (OSError, ValueError) as chyba:
            if not self.chyba_pameti:
                self.stav.set('Paměť se nepodařilo uložit: ' + str(chyba))
            self.chyba_pameti = True
            return False

    def prubezne_uloz(self):
        if not self.zavirani:
            self.uloz_pamet()
            self.hlavni.after(3000, self.prubezne_uloz)

    def obnov_pamet(self):
        try:
            obsah = nacti_pamet(self.cesta_pameti)
            if not obsah:
                return
            self.cil.set(obsah['cil'])
            self.cil_strihu.set(obsah['cil_strihu'])
            self.adresa.set(obsah['adresa'])
            self.posledni_slozka = obsah['slozka']
            self.zalozky.select(obsah['zalozka'])
            # Obnovujeme rozměry, ne souřadnice mimo případně odpojený monitor.
            rozmery = obsah['geometrie'].split('+')[0].split('-')[0]
            sirka, vyska = map(int, rozmery.split('x'))
            self.hlavni.geometry(f'{min(sirka, self.hlavni.winfo_screenwidth())}x{min(vyska, self.hlavni.winfo_screenheight()-80)}')
            posledni = obsah.get('posledni')
            if posledni and Path(posledni).is_file():
                self.posledni_stazeny = self.automaticky_reseny = Path(posledni)
                self.posledni_text.set('Poslední dokončené: ' + Path(posledni).name)
            editor = obsah['editor']
            if editor.get('zdroj'):
                self.obnovovana_pamet = editor
                if Path(editor['zdroj']).is_file():
                    self.nacti_zvuk(Path(editor['zdroj']), obnoveni=True)
                else:
                    # Nic nezahodíme ani při odpojeném přenosném disku.
                    self.vyrezy.insert('1.0', editor['vyrezy'])
                    self.stav.set('Poslední nahrávka není dostupná: ' + editor['zdroj'])
        except (OSError, ValueError, KeyError, TypeError, tk.TclError) as chyba:
            self.stav.set('Paměť nelze obnovit: ' + str(chyba))
            # Vadný soubor zachováme pro případnou ruční obnovu.
            if self.cesta_pameti.exists():
                self.cesta_pameti.replace(self.cesta_pameti.with_suffix('.poskozena.json'))

    def obnov_editor(self, pamet):
        self.vyrezy.delete('1.0', 'end')
        self.vyrezy.insert('1.0', pamet['vyrezy'])
        self.od.set(pamet['od'])
        self.do.set(pamet['do'])
        self.jmeno.set(pamet['jmeno'])
        self.vyloucene = pamet['vyloucene']
        self.prechody = pamet.get('prechody', [])
        self.rozsah = min(self.delka, max(.1, pamet['rozsah']))
        self.zacatek = max(0, min(self.delka-self.rozsah, pamet['zacatek']))
        self.vyber_od, self.vyber_do = pamet['vyber_od'], pamet['vyber_do']
        self.radek_vyrezu = pamet['radek']
        self.nastav_kurzor(pamet['kurzor'])
        self.obnov_seznam_vylouceni()
        self.vyrezy.after_idle(lambda: self.vyrezy.yview_moveto(pamet['pohled']))

    # Tk používá pouze hlavní vlákno; pracovní vlákna posílají události do fronty.
    def oznam(self, druh, hodnota):
        self.zpravy.put((druh, hodnota))

    def nova_uloha(self):
        with self.zamek:
            if self.zastaveno.is_set():
                raise Preruseno()
            self.aktualni = Uloha()
            return self.aktualni

    def spust_praci(self, druh, prace):
        if self.bezi:
            messagebox.showinfo('Probíhá operace', 'Nejprve dokonči nebo zastav aktuální operaci.')
            return False
        self.bezi, self.druh = True, druh
        if druh in ('seznam', 'stahovani'):
            self.vypis.delete('1.0', 'end')
        self.zastaveno.clear()
        self.stav.set('Pracuji…')
        def pracovnik():
            try:
                zprava = prace()
            except Preruseno:
                zprava = 'Zastaveno. Hotové soubory zůstaly zachované.'
            except Exception as chyba:
                self.oznam('chyba', str(chyba))
                zprava = 'Operace se nezdařila; viz podrobnosti.'
            finally:
                with self.zamek:
                    self.aktualni = None
            self.oznam('hotovo', zprava)
        threading.Thread(target=pracovnik, daemon=True).start()
        return True

    def zastav(self):
        self.zastaveno.set()
        self.zastav_poslech()
        with self.zamek:
            if self.aktualni:
                self.aktualni.zrus()
        self.preskocit.config(state='disabled')
        self.stav.set('Zastavuji…' if self.bezi else 'Zastaveno.')

    def preskoc(self):
        with self.zamek:
            if self.druh == 'stahovani' and self.aktualni:
                self.aktualni.zrus()
                self.stav.set('Přeskakuji aktuální položku…')
        self.preskocit.config(state='disabled')

    def zavri(self):
        # Křížek zastaví práci a počká na úklid; nezanechá stahovač na pozadí.
        if not self.zavirani and not self.uloz_pamet():
            if not messagebox.askyesno('Paměť se neuložila', 'Rozpracovanou práci se nepodařilo uložit. Přesto zavřít program?'):
                return
        self.zavirani = True
        self.zastav()
        if not self.bezi:
            self.uklid_okno()

    def uklid_okno(self):
        # Zrušíme časovače ještě před zničením Tk, včetně průběžné paměti.
        for identifikator in self.hlavni.tk.call('after', 'info'):
            self.hlavni.after_cancel(identifikator)
        self.prehravac.zavri()
        self.docasne.cleanup()
        self.hlavni.destroy()

    def aktualizuj(self):
        while not self.zpravy.empty():
            druh, hodnota = self.zpravy.get_nowait()
            if druh == 'log':
                self.vypis.insert('end', hodnota)
                self.vypis.see('end')
            elif druh == 'stav':
                self.stav.set(hodnota)
            elif druh == 'polozka':
                identifikator, stav = hodnota
                if self.seznam.exists(identifikator):
                    self.seznam.set(identifikator, 'stav', stav)
                self.preskocit.config(state='normal' if stav == 'Stahuji' and not self.zastaveno.is_set() else 'disabled')
            elif druh == 'seznam':
                self.polozky = hodnota
                self.seznam.delete(*self.seznam.get_children())
                for polozka in hodnota:
                    delka = zapis_cas(polozka['sekund']) if polozka['sekund'] else 'neznámá'
                    self.seznam.insert('', 'end', iid=polozka['id'], values=(polozka['poradi'], polozka['nazev'], delka, 'Čeká'))
            elif druh == 'prubeh':
                try:
                    self.prijmi_prubeh(hodnota)
                except (OSError, RuntimeError) as chyba:
                    self.oznam('chyba', str(chyba))
            elif druh == 'stazeno':
                self.posledni_stazeny = Path(hodnota)
                self.posledni_text.set('Poslední dokončené: ' + self.posledni_stazeny.name)
            elif druh == 'chyba':
                self.vypis.insert('end', '\nCHYBA: ' + hodnota + '\n')
                self.stav.set('Operaci se nepodařilo dokončit.')
                if not self.zavirani:
                    messagebox.showerror('Operaci nelze dokončit', hodnota)
            elif druh == 'hotovo':
                self.bezi, self.druh = False, ''
                self.preskocit.config(state='disabled')
                self.stav.set(hodnota)
        if self.zavirani and not self.bezi:
            self.uklid_okno()
        else:
            self.obnov_poslech()
            self.zkus_automaticky_nacist()
            self.hlavni.after(100, self.aktualizuj)

    def sestav_stahovani(self, ramec):
        self.adresa = tk.StringVar()
        self.cil = tk.StringVar(value=str(Path.home() / 'Music'))
        self.polozky = []
        radek = ttk.Frame(ramec)
        radek.pack(fill='x', pady=5)
        ttk.Label(radek, text='Adresa:').pack(side='left')
        ttk.Entry(radek, textvariable=self.adresa).pack(side='left', fill='x', expand=True, padx=8)
        ttk.Button(radek, text='Načíst seznam', command=self.nacti).pack(side='left')
        radek = ttk.Frame(ramec)
        radek.pack(fill='x', pady=5)
        ttk.Label(radek, text='Uložit do:').pack(side='left')
        ttk.Entry(radek, textvariable=self.cil).pack(side='left', fill='x', expand=True, padx=8)
        ttk.Button(radek, text='Vybrat složku…', command=lambda: self.vyber_slozku(self.cil)).pack(side='left')
        obal = ttk.Frame(ramec)
        obal.pack(fill='x', pady=(4, 0))
        self.seznam = ttk.Treeview(obal, height=7, columns=('cislo', 'nazev', 'delka', 'stav'), show='headings', selectmode='extended')
        for klic, nadpis, sirka in [('cislo', 'Č.', 45), ('nazev', 'Název videa / alba', 590), ('delka', 'Délka', 100), ('stav', 'Stav', 150)]:
            self.seznam.heading(klic, text=nadpis)
            self.seznam.column(klic, width=sirka, stretch=klic == 'nazev')
        posuvnik = ttk.Scrollbar(obal, command=self.seznam.yview)
        self.seznam.configure(yscrollcommand=posuvnik.set)
        posuvnik.pack(side='right', fill='y')
        self.seznam.pack(fill='both', expand=True)
        radek = ttk.Frame(ramec)
        radek.pack(fill='x', pady=8)
        ttk.Button(radek, text='Vybrat vše', command=lambda: self.seznam.selection_set(self.seznam.get_children())).pack(side='left')
        ttk.Button(radek, text='Zrušit výběr', command=lambda: self.seznam.selection_remove(self.seznam.selection())).pack(side='left', padx=6)
        ttk.Button(radek, text='Stáhnout vybrané do MP3', command=self.stahuj).pack(side='right')
        ttk.Label(ramec, text='MP3 192 kb/s. Hotové soubory se nepřepisují. Zastavení uklidí rozpracovanou položku.').pack(anchor='w')
        ttk.Label(ramec, text='Podrobný výpis nástroje (může obsahovat původní anglické zprávy):').pack(anchor='w', pady=(8, 2))
        self.vypis = ScrolledText(ramec, height=12, wrap='word')
        self.vypis.pack(fill='both', expand=True)

    def vyber_slozku(self, promenna):
        cesta = filedialog.askdirectory(initialdir=promenna.get() or None)
        if cesta:
            promenna.set(cesta)

    def nacti(self):
        adresa = self.adresa.get()
        def prace():
            self.oznam('seznam', nacti_seznam(adresa, self.nova_uloha()))
            return 'Seznam načten. Označ požadované položky a klikni na Stáhnout vybrané.'
        self.spust_praci('seznam', prace)

    def stahuj(self):
        vybrane = set(self.seznam.selection())
        polozky = [p.copy() for p in self.polozky if p['id'] in vybrane]
        cil = self.cil.get().strip()
        if not polozky or not cil:
            messagebox.showinfo('Vyber položky', 'Označ alespoň jednu položku a vyber cílovou složku.')
            return
        def prace():
            hotovo = preskoceno = chyb = 0
            for poradi, polozka in enumerate(polozky, 1):
                uloha = self.nova_uloha()
                self.oznam('stav', f'{poradi}/{len(polozky)}: {polozka["nazev"]}')
                self.oznam('polozka', (polozka['id'], 'Stahuji'))
                try:
                    dokonceny = stahni_polozku(polozka, cil, uloha, lambda radek: self.oznam('log', radek))
                    if dokonceny:
                        self.oznam('stazeno', dokonceny)
                    hotovo += 1
                    self.oznam('polozka', (polozka['id'], 'Hotovo / již staženo'))
                except Preruseno:
                    self.oznam('polozka', (polozka['id'], 'Zastaveno' if self.zastaveno.is_set() else 'Přeskočeno'))
                    if self.zastaveno.is_set():
                        raise
                    preskoceno += 1
                except Exception as chyba:
                    chyb += 1
                    self.oznam('log', '\n' + str(chyba) + '\n')
                    self.oznam('polozka', (polozka['id'], 'Chyba'))
            return f'Dokončeno: {hotovo}, přeskočeno: {preskoceno}, chyby: {chyb}.'
        self.spust_praci('stahovani', prace)

    def sestav_strih(self, ramec):
        self.zdroj = None
        self.delka, self.zacatek, self.rozsah = 0, 0, 1
        self.vrcholy = []
        self.kurzor = 0
        self.vyber_od = self.vyber_do = None
        self.vyloucene = []
        self.prechody = []
        self.radek_vyrezu = None
        self.pozice_text = tk.StringVar(value='00:00:000 / 00:00:000')
        self.posledni_text = tk.StringVar(value='Po stažení se zde při přepnutí otevře poslední dokončené MP3.')
        self.zdroj_text = tk.StringVar(value='Není otevřená žádná nahrávka.')
        self.od, self.do = tk.StringVar(value='00:00:000'), tk.StringVar(value='00:00:000')
        self.jmeno = tk.StringVar(value='Skladba 01')
        self.cil_strihu = tk.StringVar()
        radek = ttk.Frame(ramec)
        radek.pack(fill='x', pady=4)
        ttk.Button(radek, text='Otevřít MP3 / nahrávku…', command=self.otevri_zvuk).pack(side='left')
        ttk.Label(radek, textvariable=self.zdroj_text, wraplength=760).pack(side='left', padx=10)
        radek = ttk.Frame(ramec)
        radek.pack(fill='x', pady=2)
        ttk.Button(radek, text='Otevřít poslední stažené', command=self.otevri_posledni).pack(side='left')
        ttk.Label(radek, textvariable=self.posledni_text, wraplength=760).pack(side='left', padx=10)
        ttk.Label(ramec, textvariable=self.pozice_text, font=self.cas_pismo).pack(anchor='e')
        self.platno = tk.Canvas(ramec, height=150, background='#132335', highlightthickness=0)
        self.platno.pack(fill='x')
        self.platno.bind('<Configure>', lambda udalost: self.kresli())
        self.platno.bind('<Button-1>', self.zacni_vyber)
        self.platno.bind('<B1-Motion>', self.tahni_vyber)
        self.platno.bind('<Button-3>', self.zacni_posun)
        self.platno.bind('<B3-Motion>', self.tahni_posun)
        self.platno.bind('<ButtonRelease-3>', self.dokonci_posun)
        self.platno.bind('<MouseWheel>', self.kolecko)
        self.posuvnik = ttk.Scrollbar(ramec, orient='horizontal', command=self.posun)
        self.posuvnik.pack(fill='x')
        radek = ttk.Frame(ramec)
        radek.pack(fill='x', pady=(4, 2))
        nabidka = ttk.Menubutton(radek, text='Zobrazení ▾', width=12)
        menu = tk.Menu(nabidka, tearoff=False)
        for text, prikaz in [('Zvětšit +', lambda: self.pribliz(.5)), ('Zmenšit −', lambda: self.pribliz(2)), ('Zvětšit výběr', self.pribliz_vyber), ('Celá nahrávka', self.cely_prubeh)]:
            menu.add_command(label=text, command=prikaz)
        nabidka.configure(menu=menu)
        nabidka.pack(side='left', padx=(0, 6))
        ttk.Button(radek, text='−5 s', width=6, command=lambda: self.skok(-5)).pack(side='left')
        self.tlacitko_prehrat = ttk.Button(radek, text='▶ Přehrát', command=self.prehraj_pauza)
        self.tlacitko_prehrat.pack(side='left', padx=2)
        ttk.Button(radek, text='+5 s', width=6, command=lambda: self.skok(5)).pack(side='left', padx=(0, 8))
        ttk.Button(radek, text='⊢ Začátek', width=10, command=lambda: self.uloz_znacku(True)).pack(side='left', padx=2)
        ttk.Button(radek, text='⊣ Konec', width=9, command=lambda: self.uloz_znacku(False)).pack(side='left', padx=2)
        ttk.Button(radek, text='× Značky', width=9, command=self.smaz_znacky).pack(side='left', padx=2)
        ttk.Button(radek, text='Přidat výřez ↓', command=self.pridej_vyrez).pack(side='left', padx=(8, 0))
        # Úpravy celé nahrávky mají jeden nízký řádek a lze je vrátit.
        radek = ttk.Frame(ramec)
        radek.pack(fill='x', pady=2)
        ttk.Button(radek, text='Vynechat úsek', command=self.vylouc_vyber).pack(side='left')
        ttk.Button(radek, text='◢ Hlasitost ◣', command=self.pridej_prechod).pack(side='left', padx=4)
        self.seznam_vylouceni = tk.Listbox(radek, height=1, width=27, exportselection=False)
        self.seznam_vylouceni.pack(side='left', padx=4)
        ttk.Button(radek, text='↶ Vrátit vybrané', command=self.obnov_vylouceni).pack(side='left', padx=2)
        ttk.Button(radek, text='Vrátit vše', command=self.obnov_vsechna_vylouceni).pack(side='left', padx=2)
        radek = ttk.Frame(ramec)
        radek.pack(fill='x', pady=5)
        for popis, promenna in [('OD', self.od), ('DO', self.do)]:
            ttk.Label(radek, text=popis).pack(side='left', padx=(0, 5))
            vstup = ttk.Entry(radek, textvariable=promenna, width=13)
            vstup.pack(side='left', padx=(0, 12))
            vstup.bind('<Return>', lambda udalost: self.kresli())
            vstup.bind('<FocusOut>', lambda udalost: self.kresli())
        ttk.Label(radek, text='min:sek:ms     Název:').pack(side='left', padx=5)
        ttk.Entry(radek, textvariable=self.jmeno).pack(side='left', fill='x', expand=True)
        radek = ttk.Frame(ramec)
        radek.pack(fill='x', pady=(6, 3))
        ttk.Button(radek, text='Vložit časy z popisu videa…', command=self.import_z_popisu).pack(side='left')
        ttk.Label(radek, text='Výřezy: OD ; DO ; název. Dvojklik na řádek nastaví jeho úsek.').pack(side='left', padx=10)
        self.vyrezy = CislovanyText(ramec, height=8, wrap='none', undo=True)
        self.vyrezy.bind('<Double-Button-1>', self.vyber_radek)
        radek = ttk.Frame(ramec)
        radek.pack(side='bottom', fill='x', pady=4)
        ttk.Label(radek, text='Výřezy uložit do:').pack(side='left')
        ttk.Entry(radek, textvariable=self.cil_strihu).pack(side='left', fill='x', expand=True, padx=8)
        ttk.Button(radek, text='Vybrat…', command=lambda: self.vyber_slozku(self.cil_strihu)).pack(side='left')
        ttk.Button(radek, text='Uložit všechny výřezy', command=self.uloz_vse).pack(side='right', padx=(8, 0))
        self.vyrezy.pack(fill='both', expand=True)

    def otevri_zvuk(self):
        if self.bezi:
            messagebox.showinfo('Probíhá operace', 'Nejprve dokonči nebo zastav aktuální operaci.')
            return
        cesta = filedialog.askopenfilename(initialdir=self.posledni_slozka or self.cil.get(), filetypes=[('Zvuk a video', '*.mp3 *.wav *.flac *.m4a *.ogg *.opus *.mp4 *.webm'), ('Všechny soubory', '*.*')])
        if cesta:
            self.nacti_zvuk(Path(cesta))

    def nacti_zvuk(self, cesta, obnoveni=False):
        if self.bezi:
            return False
        if not obnoveni and (self.ma_upravy() or self.obnovovana_pamet) and not messagebox.askyesno('Nahradit rozpracovanou nahrávku?',
                f'Otevřít {Path(cesta).name}?\nRozepsané výřezy a označené vynechání se tím zahodí. Původní soubory se nezmění.'):
            return False
        if not obnoveni:
            self.obnovovana_pamet = None
        self.zastav_poslech()
        self.automaticky_reseny = self.posledni_stazeny
        wav = Path(self.docasne.name) / (uuid.uuid4().hex + '.wav')
        def prace():
            try:
                uloha = self.nova_uloha()
                delka, vrcholy = nacti_prubeh(cesta, uloha, wav)
                uloha.over()
            except Exception:
                wav.unlink(missing_ok=True)
                raise
            self.oznam('prubeh', (Path(cesta), delka, vrcholy, wav))
            return 'Nahrávka načtená. Délka: ' + zapis_cas(delka) + '. Kliknutí posune poslech; tlačítka Začátek a Konec uloží značky.'
        return self.spust_praci('prubeh', prace)

    def prijmi_prubeh(self, hodnota):
        zdroj, delka, vrcholy, wav = hodnota
        if self.zastaveno.is_set() or self.zavirani:
            wav.unlink(missing_ok=True)
            return
        try:
            self.prehravac.otevri(wav)
        except Exception:
            wav.unlink(missing_ok=True)
            raise
        if self.wav_poslech:
            self.wav_poslech.unlink(missing_ok=True)
        self.wav_poslech = wav
        self.chyba_poslechu = False
        self.zdroj, self.delka, self.vrcholy = zdroj, delka, vrcholy
        self.zdroj_text.set(str(zdroj))
        self.od.set('00:00:000')
        self.do.set(zapis_cas(delka))
        self.jmeno.set('Skladba 01')
        self.vyrezy.delete('1.0', 'end')
        self.radek_vyrezu = None
        self.vyloucene = []
        self.prechody = []
        self.obnov_seznam_vylouceni()
        self.posledni_slozka = str(zdroj.parent)
        if not self.cil_strihu.get():
            self.cil_strihu.set(str(zdroj.parent))
        self.zacatek, self.rozsah, self.kurzor = 0, delka, 0
        self.vyber_od = self.vyber_do = None
        if self.obnovovana_pamet is not None:
            pamet, self.obnovovana_pamet = self.obnovovana_pamet, None
            self.obnov_editor(pamet)
        self.kresli()

    def ma_upravy(self):
        return bool(self.zdroj and (self.vyrezy.get('1.0', 'end').strip() or self.vyloucene or self.prechody
            or self.od.get() != '00:00:000' or self.do.get() != zapis_cas(self.delka)
            or self.jmeno.get() != 'Skladba 01'))

    def zkus_automaticky_nacist(self, pri_prepnuti=False):
        # Během dávky počkáme; po dokončení otevřeme poslední hotovou skladbu.
        if (self.zavirani or self.bezi or (self.zastaveno.is_set() and not pri_prepnuti) or not self.posledni_stazeny
                or self.posledni_stazeny == self.automaticky_reseny
                or self.zalozky.index(self.zalozky.select()) != 1):
            return
        self.automaticky_reseny = self.posledni_stazeny
        if self.zdroj != self.posledni_stazeny:
            self.nacti_zvuk(self.posledni_stazeny)

    def otevri_posledni(self):
        if self.posledni_stazeny:
            self.nacti_zvuk(self.posledni_stazeny)
        else:
            messagebox.showinfo('Poslední stažené MP3', 'V tomto spuštění programu zatím nebyla dokončena žádná skladba.')

    def hodnoty_useku(self):
        if self.zdroj is None:
            raise ValueError('Nejprve otevři nahrávku.')
        od, do = nacti_cas(self.od.get()), nacti_cas(self.do.get())
        over_usek(od, do, self.delka)
        return od, do

    def hodnoty_vyberu(self):
        if self.vyber_od is None or self.vyber_do is None:
            return self.hodnoty_useku()
        od, do = sorted((self.vyber_od, self.vyber_do))
        over_usek(od, do, self.delka)
        return od, do

    def cas_na_x(self, x):
        return min(self.delka, max(0, self.zacatek + x / max(1, self.platno.winfo_width()) * self.rozsah))

    def zacni_vyber(self, udalost):
        if self.zdroj:
            self.kotva = self.cas_na_x(udalost.x)
            self.kotva_x = udalost.x
            self.nastav_kurzor(self.kotva)
            self.vyber_od = self.kotva
            self.kresli()

    def tahni_vyber(self, udalost):
        if self.zdroj and abs(udalost.x - self.kotva_x) >= 5:
            konec = self.cas_na_x(udalost.x)
            self.vyber_od, self.vyber_do = self.kotva, konec
            self.kresli()

    def nastav_konec(self, udalost):
        if self.zdroj:
            self.vyber_do = self.cas_na_x(udalost.x)
            self.kresli()

    def zacni_posun(self, udalost):
        self.pravy_x = udalost.x
        self.pravy_zacatek = self.zacatek
        self.pravy_tah = False

    def tahni_posun(self, udalost):
        if self.zdroj and (self.pravy_tah or abs(udalost.x - self.pravy_x) >= 5):
            self.pravy_tah = True
            posun = (self.pravy_x - udalost.x) * self.rozsah / max(1, self.platno.winfo_width())
            self.zacatek = max(0, min(self.delka - self.rozsah, self.pravy_zacatek + posun))
            self.kresli()

    def dokonci_posun(self, udalost):
        if not self.pravy_tah:
            self.nastav_konec(udalost)

    def uloz_znacku(self, zacatek):
        # Časy výřezu mění pouze tato tlačítka nebo výslovná editace polí.
        if self.zdroj:
            (self.od if zacatek else self.do).set(zapis_cas(self.kurzor))
            self.kresli()

    def smaz_znacky(self):
        if self.vyber_od is None or self.vyber_do is None:
            messagebox.showinfo('Vymazání značek', 'Levým a pravým tlačítkem označ rozsah pro odstranění značek.')
            return
        vlevo, vpravo = sorted((self.vyber_od, self.vyber_do))
        radky = self.vyrezy.get('1.0', 'end-1c').splitlines()
        # Nejprve připravíme celý výsledek, aby chyba neprovedla jen část změn.
        try:
            for i, radek in enumerate(radky):
                if not radek.strip():
                    continue
                od, do, jmeno = rozpracovany_radek(radek)
                nove_od = None if od is not None and vlevo <= od <= vpravo else od
                nove_do = None if do is not None and vlevo <= do <= vpravo else do
                if (nove_od, nove_do) != (od, do):
                    radky[i] = zapis_rozpracovany(nove_od, nove_do, jmeno)
            for promenna in (self.od, self.do):
                if promenna.get().strip() and vlevo <= nacti_cas(promenna.get()) <= vpravo:
                    promenna.set('')
            self.vyrezy.edit_separator()
            self.vyrezy.delete('1.0', 'end')
            self.vyrezy.insert('1.0', '\n'.join(radky))
            self.vyrezy.edit_separator()
            self.kresli()
        except ValueError as chyba:
            messagebox.showinfo('Vymazání značek', str(chyba))

    def kresli(self):
        self.platno.delete('all')
        sirka, vyska = max(1, self.platno.winfo_width()), max(1, self.platno.winfo_height())
        if not self.vrcholy:
            self.platno.create_text(sirka / 2, vyska / 2, text='Otevři nahrávku – zde se zobrazí průběh zvuku.', fill='#d5e6f5')
            return
        if self.vyber_od is not None and self.vyber_do is not None:
            vlevo, vpravo = sorted((self.vyber_od, self.vyber_do))
            self.platno.create_rectangle((vlevo-self.zacatek)/self.rozsah*sirka, 0,
                (vpravo-self.zacatek)/self.rozsah*sirka, vyska-24, fill='#234b68', outline='')
        for od, do in self.vyloucene:
            x_od = max(0, (od - self.zacatek) / self.rozsah * sirka)
            x_do = min(sirka, (do - self.zacatek) / self.rozsah * sirka)
            if x_do > x_od:
                self.platno.create_rectangle(x_od, 0, x_do, vyska - 24, fill='#71383e', outline='#ed8790')
        stred, meritko = (vyska - 24) / 2, (vyska - 30) / 2 / 32768
        for x in range(0, sirka, 2):
            prvni = int((self.zacatek + x / sirka * self.rozsah) / 0.02)
            posledni = max(prvni + 1, int((self.zacatek + (x + 2) / sirka * self.rozsah) / 0.02))
            usek = self.vrcholy[prvni * 2:min(len(self.vrcholy), posledni * 2)]
            if usek:
                self.platno.create_line(x, stred - max(usek) * meritko, x, stred - min(usek) * meritko, fill='#6ed4d0')
        for i in range(8):
            x = i * sirka / 8
            self.platno.create_text(x + 3, vyska - 12, anchor='w', text=zapis_cas(self.zacatek + i / 8 * self.rozsah), fill='#e1eaf0')
        for plna, nula in self.prechody:
            x_plna = (plna-self.zacatek)/self.rozsah*sirka
            x_nula = (nula-self.zacatek)/self.rozsah*sirka
            self.platno.create_line(x_plna, 24, x_nula, vyska-25, fill='#ffdc70', width=3)
        self.posuvnik.set(self.zacatek / self.delka, min(1, (self.zacatek + self.rozsah) / self.delka))
        for poradi, radek in enumerate(self.vyrezy.get('1.0', 'end').splitlines(), 1):
            try:
                od, do, _ = rozpracovany_radek(radek)
                for cas, popis, barva in ((od, f'{poradi} ⊢', '#7ddca7'), (do, f'{poradi} ⊣', '#edab80')):
                    if cas is not None:
                        self.nakresli_znacku(cas, popis, barva)
            except ValueError:
                pass  # Jeden rozpracovaný řádek neschová značky ostatních skladeb.
        for promenna, popis, barva in ((self.od, 'ZAČÁTEK', '#6aff9c'), (self.do, 'KONEC', '#ffbd70')):
            try:
                self.nakresli_znacku(nacti_cas(promenna.get()), popis, barva)
            except ValueError:
                pass
        self.prekresli_kurzor()

    def nakresli_znacku(self, cas, popis, barva):
        sirka, vyska = self.platno.winfo_width(), self.platno.winfo_height()
        x = (cas - self.zacatek) / self.rozsah * sirka
        if 0 <= x <= sirka:
            x = min(sirka-1, x)
            self.platno.create_line(x, 18, x, vyska-24, fill=barva, width=2)
            self.platno.create_text(x-3 if x > sirka-85 else x+3, 8,
                text=popis, anchor='e' if x > sirka-85 else 'w', fill=barva)

    def kolecko(self, udalost):
        if self.zdroj and udalost.delta:
            podil = max(0, min(1, udalost.x / max(1, self.platno.winfo_width())))
            kotva = self.zacatek + podil * self.rozsah
            kroky = max(-4, min(4, udalost.delta / 120))
            self.rozsah = min(self.delka, max(0.2, self.rozsah * 1.4 ** -kroky))
            self.zacatek = max(0, min(self.delka - self.rozsah, kotva - podil * self.rozsah))
            self.kresli()
        return 'break'

    def pribliz(self, nasobek):
        if self.zdroj:
            try:
                stred = nacti_cas(self.od.get())
            except ValueError:
                stred = self.zacatek + self.rozsah / 2
            self.rozsah = min(self.delka, max(0.2, self.rozsah * nasobek))
            self.zacatek = max(0, min(self.delka - self.rozsah, stred - self.rozsah / 2))
            self.kresli()

    def pribliz_vyber(self):
        try:
            od, do = self.hodnoty_vyberu()
            self.rozsah = min(self.delka, max(0.2, (do - od) * 1.2))
            self.zacatek = max(0, min(self.delka - self.rozsah, od - (self.rozsah - (do - od)) / 2))
            self.kresli()
        except ValueError as chyba:
            messagebox.showinfo('Výběr', str(chyba))

    def cely_prubeh(self):
        if self.zdroj:
            self.zacatek, self.rozsah = 0, self.delka
            self.kresli()

    def posun(self, prikaz, hodnota, jednotka=None):
        if self.zdroj:
            if prikaz == 'moveto':
                self.zacatek = float(hodnota) * self.delka
            else:
                self.zacatek += int(hodnota) * self.rozsah * (0.9 if jednotka == 'pages' else 0.1)
            self.zacatek = max(0, min(self.delka - self.rozsah, self.zacatek))
            self.kresli()

    def zastav_poslech(self):
        try:
            self.kurzor = self.prehravac.zastav()
            self.obnov_poslech()
        except RuntimeError as chyba:
            self.chyba_poslechu = True
            self.stav.set(str(chyba))

    def prehraj_pauza(self):
        try:
            if self.prehravac.stav == 'hraje':
                self.prehravac.pauza()
            else:
                self.prehravac.prehraj()
            self.obnov_poslech()
        except (ValueError, RuntimeError) as chyba:
            messagebox.showinfo('Poslech', str(chyba))

    def nastav_kurzor(self, sekundy):
        try:
            self.kurzor = self.prehravac.presun(sekundy)
            if not self.zacatek <= self.kurzor <= self.zacatek + self.rozsah:
                self.zacatek = max(0, min(self.delka - self.rozsah, self.kurzor - self.rozsah / 2))
                self.kresli()
            self.obnov_poslech()
        except RuntimeError as chyba:
            messagebox.showerror('Poslech', str(chyba))

    def skok(self, sekundy):
        if self.prehravac.alias:
            self.nastav_kurzor(self.prehravac.pozice() + sekundy)

    def kurzor_na_od(self):
        try:
            self.nastav_kurzor(nacti_cas(self.od.get()))
        except ValueError as chyba:
            messagebox.showinfo('Čas OD', str(chyba))

    def obnov_poslech(self):
        if self.chyba_poslechu:
            return
        try:
            if self.prehravac.alias:
                self.kurzor = self.prehravac.pozice()
            self.pozice_text.set(f'{zapis_cas(self.kurzor)} / {zapis_cas(self.delka)}')
            text = {'hraje': 'Ⅱ Pozastavit', 'pauza': '▶ Pokračovat', 'zastaveno': '▶ Přehrát'}[self.prehravac.stav]
            self.tlacitko_prehrat.config(text=text)
            if self.prehravac.stav == 'hraje' and not self.zacatek <= self.kurzor < self.zacatek + self.rozsah:
                self.zacatek = max(0, min(self.delka - self.rozsah, self.kurzor))
                self.kresli()
            else:
                self.prekresli_kurzor()
        except RuntimeError as chyba:
            self.chyba_poslechu = True
            self.stav.set(str(chyba))

    def prekresli_kurzor(self):
        # Při přehrávání překreslujeme jen kurzor, nikoli celé dlouhé album.
        self.platno.delete('kurzor')
        if self.zdroj and self.zacatek <= self.kurzor <= self.zacatek + self.rozsah:
            sirka = self.platno.winfo_width()
            x = min(sirka - 1, (self.kurzor - self.zacatek) / self.rozsah * sirka)
            self.platno.create_line(x, 0, x, self.platno.winfo_height() - 24, fill='#ffffff', width=2, tags='kurzor')
            self.platno.create_polygon(x - 5, 0, x + 5, 0, x, 8, fill='#ffffff', tags='kurzor')

    def vylouc_vyber(self):
        try:
            od, do = self.hodnoty_vyberu()
            self.vyloucene = sluc_vylouceni(self.vyloucene + [(od, do)])
            self.obnov_seznam_vylouceni()
            self.kresli()
        except ValueError as chyba:
            messagebox.showinfo('Vynechat úsek', str(chyba))

    def obnov_seznam_vylouceni(self):
        self.seznam_vylouceni.delete(0, 'end')
        for od, do in self.vyloucene:
            self.seznam_vylouceni.insert('end', f'Vynechat: {zapis_cas(od)} – {zapis_cas(do)}')
        for plna, nula in self.prechody:
            self.seznam_vylouceni.insert('end', f'Hlasitost 100 → 0 %: {zapis_cas(plna)} → {zapis_cas(nula)}')
        if self.seznam_vylouceni.size():
            self.seznam_vylouceni.selection_set('end')
            self.seznam_vylouceni.see('end')

    def pridej_prechod(self):
        try:
            if self.vyber_od is None or self.vyber_do is None:
                raise ValueError('Levým klikem označ plnou hlasitost, pravým nulovou. Značky OD/DO se nepoužijí.')
            od, do = sorted((self.vyber_od, self.vyber_do))
            over_usek(od, do, self.delka)
            # Nové označení nahradí překrývající se přechod, nesčítá útlumy.
            self.prechody = [(a, b) for a, b in self.prechody if max(a, b) <= od or min(a, b) >= do]
            self.prechody.append((self.vyber_od, self.vyber_do))
            self.obnov_seznam_vylouceni()
            self.kresli()
            self.stav.set('Přechod hlasitosti označen žlutě; použije se při exportu. Originál se nemění.')
        except ValueError as chyba:
            messagebox.showinfo('Hlasitost úseku', str(chyba))

    def obnov_vylouceni(self):
        vybrane = self.seznam_vylouceni.curselection()
        if vybrane:
            poradi = vybrane[0]
            if poradi < len(self.vyloucene):
                del self.vyloucene[poradi]
            else:
                del self.prechody[poradi-len(self.vyloucene)]
            self.obnov_seznam_vylouceni()
            self.kresli()

    def obnov_vsechna_vylouceni(self):
        self.vyloucene = []
        self.prechody = []
        self.obnov_seznam_vylouceni()
        self.kresli()

    def pouzij_import(self, text, pouze_nazvy=False):
        if not self.zdroj:
            raise ValueError('Nejprve otevři nahrávku, aby bylo možné určit konec poslední skladby.')
        if pouze_nazvy:
            nazvy = [nazev_souboru(ocisti_nazev(r))[:-4] for r in text.splitlines() if r.strip()]
            if not nazvy:
                raise ValueError('Vlož alespoň jeden název.')
            if len({n.casefold() for n in nazvy}) != len(nazvy):
                raise ValueError('Seznam obsahuje stejné názvy. Rozliš je například číslem.')
            vystup = '\n'.join(nazvy) + '\n'
        else:
            vystup = importuj_zacatky(text, self.delka)
        if self.vyrezy.get('1.0', 'end').strip() and not messagebox.askyesno('Nahradit seznam výřezů?',
                'Nahradit rozepsaný seznam novými časy z popisu videa? Označené vynechané úseky zůstanou zachované.'):
            return False
        self.vyrezy.delete('1.0', 'end')
        self.vyrezy.insert('1.0', vystup)
        self.radek_vyrezu = None
        self.kresli()
        return True

    def import_z_popisu(self):
        if not self.zdroj:
            messagebox.showinfo('Import časů', 'Nejprve otevři nahrávku.')
            return
        dialog = tk.Toplevel(self.hlavni)
        dialog.title('Vložit začátky skladeb z popisu videa')
        dialog.geometry('850x490')
        dialog.transient(self.hlavni)
        ttk.Label(dialog, text='Vlož zkopírovaný seznam. Přijímám 1:25-Název, [00:02:03] - Název i časové odkazy.', wraplength=810).pack(anchor='w', padx=12, pady=(12, 4))
        ttk.Label(dialog, text='Zde jsou časy min:sek nebo hod:min:sek. Konec = další začátek; poslední konec = délka nahrávky.').pack(anchor='w', padx=12)
        text = CislovanyText(dialog, height=12, wrap='none', undo=True)
        self.pridej_textova_menu(text)
        def pouzij(pouze_nazvy=False):
            try:
                if self.pouzij_import(text.get('1.0', 'end'), pouze_nazvy):
                    dialog.destroy()
            except ValueError as chyba:
                messagebox.showerror('Seznam nelze převést', str(chyba), parent=dialog)
        # Spodní tlačítko dostane prostor dříve než rozpínavé textové pole.
        tlacitka = ttk.Frame(dialog)
        tlacitka.pack(side='bottom', pady=(0, 12))
        ttk.Button(tlacitka, text='Převést seznam s časy', command=pouzij).pack(side='left', padx=6)
        ttk.Button(tlacitka, text='Vložit názvy bez časů', command=lambda: pouzij(True)).pack(side='left', padx=6)
        text.pack(fill='both', expand=True, padx=12, pady=12)
        text.focus_set()
        dialog.grab_set()

    def vyber_radek(self, udalost):
        cislo = int(self.vyrezy.index(f'@{udalost.x},{udalost.y}').split('.')[0])
        try:
            od, do, jmeno = rozpracovany_radek(self.vyrezy.get(f'{cislo}.0', f'{cislo}.end'))
            self.radek_vyrezu = cislo
            # Samotný název převezme již nalezené hranice, neposouvá poslech.
            if od is not None or do is not None:
                self.od.set(zapis_cas(od) if od is not None else '')
                self.do.set(zapis_cas(do) if do is not None else '')
            self.jmeno.set(jmeno[:-4])
            self.vyrezy.tag_remove('sel', '1.0', 'end')
            self.vyrezy.tag_add('sel', f'{cislo}.0', f'{cislo}.end')
            if od is not None:
                self.nastav_kurzor(od)
            self.kresli()
        except ValueError as chyba:
            messagebox.showinfo('Řádek výřezu', str(chyba))
        return 'break'

    def uprav_radek(self):
        try:
            if self.radek_vyrezu is None:
                raise ValueError('Nejprve dvojklikem vyber řádek v seznamu výřezů.')
            od, do = self.hodnoty_useku()
            nazev_souboru(self.jmeno.get())
            cislo = self.radek_vyrezu
            self.vyrezy.delete(f'{cislo}.0', f'{cislo}.end')
            self.vyrezy.insert(f'{cislo}.0', f'{zapis_cas(od)} ; {zapis_cas(do)} ; {self.jmeno.get().strip()}')
            self.kresli()
        except ValueError as chyba:
            messagebox.showinfo('Úprava výřezu', str(chyba))

    def pridej_vyrez(self):
        try:
            self.zapis_vyrez_do_seznamu()
        except ValueError as chyba:
            messagebox.showinfo('Výřez', str(chyba))

    def zapis_vyrez_do_seznamu(self):
        od, do = self.hodnoty_useku()
        jmeno = nazev_souboru(ocisti_nazev(self.jmeno.get()))
        radky = self.vyrezy.get('1.0', 'end-1c').splitlines()
        shody = []
        misto = len(radky)
        for i, radek in enumerate(radky):
            if not radek.strip():
                continue
            puvodni_od, _, puvodni_jmeno = rozpracovany_radek(radek)
            if puvodni_jmeno.casefold() == jmeno.casefold():
                shody.append(i)
            if puvodni_od is not None and puvodni_od > od and misto == len(radky):
                misto = i
        if len(shody) > 1:
            raise ValueError('Název je v seznamu vícekrát. Nejprve názvy rozliš, aby bylo jasné, který řádek upravit.')
        novy = zapis_rozpracovany(od, do, jmeno)
        if shody:
            misto = shody[0]
            radky[misto] = novy
        else:
            radky.insert(misto, novy)
        # Měníme pouze příslušný řádek; zbytek textu i pohled zůstane na místě.
        pohled = self.vyrezy.yview()[0]
        self.vyrezy.edit_separator()
        if shody:
            self.vyrezy.delete(f'{misto+1}.0', f'{misto+1}.end')
            self.vyrezy.insert(f'{misto+1}.0', novy)
        elif misto < len(radky):
            self.vyrezy.insert(f'{misto+1}.0', novy + '\n')
        else:
            self.vyrezy.insert('end-1c', ('\n' if self.vyrezy.get('1.0', 'end-1c') else '') + novy)
        self.vyrezy.edit_separator()
        self.radek_vyrezu = misto + 1
        self.vyrezy.yview_moveto(pohled)
        self.jmeno.set(jmeno[:-4])
        self.kresli()
        return od, do, jmeno

    def uloz_jeden(self):
        try:
            self.exportuj([self.zapis_vyrez_do_seznamu()])
        except ValueError as chyba:
            messagebox.showinfo('Výřez', str(chyba))

    def uloz_vse(self):
        try:
            if not self.zdroj:
                raise ValueError('Nejprve otevři nahrávku.')
            self.exportuj(nacti_vyrezy(self.vyrezy.get('1.0', 'end'), self.delka))
        except ValueError as chyba:
            messagebox.showinfo('Seznam výřezů', str(chyba))

    def exportuj(self, vyrezy):
        if not self.cil_strihu.get().strip():
            raise ValueError('Vyber cílovou složku pro výřezy.')
        cil, zdroj = Path(self.cil_strihu.get()).resolve(), self.zdroj
        vyloucene = list(self.vyloucene)
        prechody = list(self.prechody)
        for od, do, jmeno in vyrezy:
            if (cil / jmeno).exists() or (cil / jmeno).resolve() == zdroj.resolve():
                raise ValueError('Soubor už existuje, zvol jiný název: ' + jmeno)
            if not zachovane_useky(od, do, vyloucene):
                raise ValueError('Celá skladba je označená k vynechání. Odstraň ji ze seznamu nebo obnov úsek: ' + jmeno)
        self.zastav_poslech()
        def prace():
            for poradi, (od, do, jmeno) in enumerate(vyrezy, 1):
                self.oznam('stav', f'Ukládám výřez {poradi}/{len(vyrezy)}: {jmeno}')
                uloz_vyrez(zdroj, od, do, cil / jmeno, self.nova_uloha(), vyloucene, prechody)
            return f'Uloženo {len(vyrezy)} výřezů do {cil}. Původní nahrávka zůstala zachovaná.'
        self.spust_praci('strih', prace)

def okno():
    hlavni = tk.Tk()
    HudbaDoAuta(hlavni)
    hlavni.mainloop()
