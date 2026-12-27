STINTORY 1.1.0   /   Windows

Pri novej inštalácii nastav pred začiatkom práce vlastnú sadzbu. Predvolená je nula.
1. Zavri Resolve aj Stintory vrátane ikony pri hodinách. Skopíruj celý priečinok
   %APPDATA%\ResolveEditTracker na bezpečné miesto. Pôvodný nechaj na mieste.
2. ZIP rozbaľ do nového trvalého priečinka. Spusti INSTALL.bat. Odporúčaný je
   Python 3.12 s Tk a pip. Na inštaláciu závislostí treba internet.
3. Otvor Resolve Studio upravenou skratkou na ploche. V Preferences → System
   → General má byť External scripting using nastavené na Local. Po zmene
   reštartuj Resolve. Skontroluj staré projekty, časy, sadzby a stav pauzy.
4. V Overview nájdeš výber režimu. Linked je predvolený. Oba prepínače sú
   pri prvom spustení zapnuté. Prepojená skratka na ploche spustí Stintory hneď.
   Pre pôvodnú ikonu na paneli úloh a ponuku Štart inštalátor obnoví krátku
   kontrolu v Plánovači úloh každú minútu. Keď Resolve nebeží, kontrola skončí.
   Po spustení cez panel môže chýbať prvá minúta práce. Pred strihom si over
   stav merania. Vypnutím Start with Resolve zablokuješ automatický štart.
   DISABLE-LINKED-CHECK.bat odstráni pravidelnú kontrolu. Obnovíš ju cez
   REPAIR-LINKED.bat po ukončení oboch aplikácií. Po inštalácii priečinok nepresúvaj.
5. Close with Resolve vypni, ak chceš po skončení strihu zostať v prehľade.
   Zatvorenie Resolve ukončí meranie projektu aj pri vypnutom prepínači.
   Pri zapnutom počká približne 9 sekúnd, na zatvorenie otvorených dialógov
   a pri aktívnom paneli aj na uplynutie 90 s od posledného vstupu.
   X na paneli spravidla skryje okno. Na úplné ukončenie použi Quit v tray.
   Pri Resident sa Stintory spustí s prihlásením Windows. Návrat na Linked
   tento štart vypne a pri zatvorenom Resolve ukončí aj aplikáciu.
6. V Projects vyber projekt a otvor Pricing (Cena a stav). Hodinová cena je
   predvolená. Fixná suma je voliteľná, platí na celý projekt, nie na každú
   reláciu. FIX vo filtrovanom období znamená, že suma nie je rozdelená
   medzi dni. Celú sumu uvidíš pri projekte alebo v Reports → All time.
   Faktúra s FIX vyžaduje celé obdobie bez ručnej zmeny sadzby. Aplikácia
   neeviduje úhrady. Pred opakovaným exportom over, čo si už fakturoval.
7. Hodinová sadzba a sadzba renderovania platia pre nové relácie. Pre zmenu
   uprostred práce meranie pozastav, ulož sadzbu a pokračuj. Pri zmene meny
   nastav aj vlastnú sadzbu renderu v novej mene, kým chýba, je nulová.
   Čas z fronty API je informatívny. Do odmeny vstúpi len render zachytený
   počas merania a nahrádza príslušnú časť práce. Windows bez potvrdenia
   nerozlíši render od strihu. Také úseky pri odlišnej sadzbe skontroluj
   ručne. Potvrdenie v Review time priradí súčasnú hodinovú sadzbu práce.
8. Rozpočet vyhodnocuje odpracované hodiny a hodnotu práce podľa sadzieb
   v mene rozpočtu. Nula limit vypne. Stav Completed alebo Archived slúži
   na filtrovanie. Súkromný projekt vylúč cez Ignore, prípadne použi Pause.
9. Pred fakturáciou pozastav meranie a prejdi Review time. Potvrď len prácu
   pre správny projekt. Skontroluj prípadné prekryvy s ručnými zápismi.
   Bez názvu projektu, pri nečinnosti počas výpadku od 30 s, prepnutí okna,
   dlhom zamrznutí alebo pri spánku môže čas chýbať. Ak je v zozname čo
   i len jeden ignorovaný projekt, záložné meranie sa vypína kvôli súkromiu.
   Percentá zdroja a časový denník nie sú zárukou úplnosti. Projekty sa
   naďalej zoskupujú podľa názvu. Pre rôznych klientov voľ odlišné názvy.
10. Backups zálohuje uložené relácie, nie celú inštaláciu. Uchováva sa
    14 denných súborov a manuálne kópie. Obnova vyžaduje pauzu a potvrdzuje
    nahradenie histórie. Plná záloha zahŕňa celý zatvorený dátový priečinok
    vrátane history.sqlite3, settings.json, current.json, render_jobs.json
    a foreground-review. Súbor sessions.json je kompatibilná kópia. Ak už
    existuje databáza, načítava sa ona. Starú verziu s novou nestriedaj.
11. Otestuj 20 minút so stopkami, prechod medzi dvoma projektmi, pauzu,
    render a ukončenie s oboma voľbami. Na porovnanie použi CHECK-TRACKING.bat
    až po uložení práce. Kým neoveríš výsledky, zapisuj čas aj samostatne.
