# Stintory 1.1.0 — diagnostika


## Kontrola počas výpadku

Ak počas výpadku ostáva Resolve v popredí, Stintory priebežne ukladá náhradný čas do priečinka `foreground-review`. Číta iba názov aktívneho okna na porovnanie s projektom. Titulok okna sa neukladá. Znak ≈ na stopkách zobrazuje živý náhradný úsek. Celkový čas na kontrolu nájdeš pod názvom projektu. Po návrate spojenia sa bežné stopky vrátia k času potvrdenému cez API.

Ak pred výpadkom aj po ňom súhlasí projekt, proces, relácia a názov okna a počas zaznamenaného úseku sa zhoduje aj titulok, vznikne samostatný záznam Windows · auto-matched. Má pôvodnú sadzbu a je už zahrnutý v súčte projektu. Nepridávaj ho druhýkrát. Poznámka untracked v hlavnej relácii označuje celý výpadok API, aj keď sa čas uložil osobitne. Windows neoverí obsah práce, timeline ani render. Pozor na projekty s rovnakým názvom.

Pred fakturáciou pozastav meranie, otvor **Na kontrolu** (Review time), označ ukončené úseky a skontroluj časy. Vyber projekt, klikni na **Pridať k projektu** a over sadzbu. Už zapísané alebo súkromné úseky vyraď cez **Vyradiť**. Skontroluj históriu a až potom otvor faktúru. Súbory review-*.csv zo staršej verzie sa kvôli riziku duplicít automaticky neprenášajú do zoznamu.

Náhradný záznam vyžaduje dve kontroly s odstupom pod 3 sekundy v rovnakom procese Resolve v popredí a nečinnosť pod 30 sekúnd. Pri prehrávaní bez vstupu, prepnutí okna alebo na hraniciach výpadku môžu chýbať sekundy. Pri ručnej pauze alebo ak je čo i len jeden projekt ignorovaný, náhradné meranie je úplne vypnuté. Dôvodom je súkromie pri nedostupnom API.

Prvý úsek sa uloží ihneď, ďalšie zmeny približne po troch sekundách a pri uzavretí úseku. Pri páde môže chýbať čas od posledného zápisu. Pri chybe review CSV skontroluj miesto a prístup na disk, ponechaj aplikáciu otvorenú a meraj aj osobitne. Pri poškodenom súbore si zálohuj celý dátový priečinok. Priečinok foreground-review neupravuj počas behu.

## Výpadky spojenia

Strih a fronta Deliver používajú jedno pripojenie. Prednosť má strih. Pri rýchlej chybe sa načítanie skúsi ešte raz po 150 ms. Pri pomalej odpovedi sa čítanie fronty odloží. Ak čítanie fronty zablokuje proces až do reštartu, ďalší pokus o frontu sa odloží o 120 sekúnd. Hotové exporty nechaj vo fronte, kým sa nenačítajú. Ak niektorý chýba, použi ručný import. Neoverené výpadky sa spätne nedopĺňajú.

## Inštalácia vo Windows

1. Ukonči Resolve a cez ikonu pri hodinách úplne ukonči Stintory. Skopíruj priečinok `%APPDATA%\ResolveEditTracker` na bezpečné miesto.
2. ZIP rozbaľ do nového trvalého priečinka. Spusti `INSTALL.bat`. Inštalátor pred zmenami vytvorí a skontroluje vlastnú zálohu. Pôvodný dátový priečinok nechaj na mieste.
3. Ak si predtým použil `TRACKING-ONLY.bat`, spusti `ENABLE-RENDER-TRACKING.bat` pred spustením Stintory. Prepnutie platí od nasledujúceho štartu.
4. Spusť Resolve cez prepojenú skratku. Skontroluj verziu 1.1.0 a doterajšie časy v histórii. Ručná pauza aj ignorovanie projektu zostávajú v platnosti.

## Čo overiť na krátkom skúšobnom projekte

- Po otvorení timeline počkaj na začiatok merania. Nechaj v popredí Resolve, strihaj dve minúty so stopkami a počas toho minimalizuj Stintory tlačidlom mínus. Pri dostupnej ikone sa okno má pri najbližšej kontrole skryť do oblasti pri hodinách. Ak ikona chýba, okno ostane na paneli úloh.
- Zapni ručnú pauzu na 30 sekúnd. Po obnovení počkaj na potvrdenie projektu. Pauza sa do času nezapočíta. Pri vypnutí merania pre konkrétny projekt sa nevymaže jeho história.
- Otestuj prepnutie A → B → A. Pri prvom otvorení sa čaká aspoň 4 sekundy na stabilný názov a pri priamom prepnutí aspoň 6 sekúnd. Toto čakanie sa spätne nepridáva. Stav sa zisťuje približne každé 2 sekundy, takže krátke prechody môžu mať odchýlku. Projekty s rovnakým názvom sa v prehľade práce stále zoskupujú.
- V Deliver pridaj novú úlohu, spusti render a nechaj ju po dokončení vo fronte. Rozbaľ projekt v Stintory. **Čas renderovania (API)** je súčet dostupných trvaní dokončených úloh z Resolve. Porovnaj údaj jednotlivého súboru s Deliver. Pomlčka označuje chýbajúci údaj. **Čas renderovania (Stintory)** je zaznamenaná časť práce, počas ktorej Resolve hlásil renderovanie. Zahŕňa aj zachytené časti nedokončených renderov. Tieto dve hodnoty sa nesčítavajú. Ak nechceš započítavať renderovanie v pozadí, vypni výnimku pre renderovanie a ponechaj meranie len pri aktívnom okne Resolve.
- Po ukončení spusti `CHECK-TRACKING.bat`. Kontroluje uložené súčty a označené výpadky. Vynechanú prácu bez záznamu nedokáže spätne rekonštruovať.

## Čo sa opravilo

Pri návrate po nečinnosti sa kontroluje nastavený limit aj po krátkom výpadku API. Pri návrate k rovnakému projektu po Project Manageri v pozadí sa zachová informácia, že už zaznelo upozornenie. Po prerušení údajov sa nový projekt musí opäť potvrdiť. Prebudenie počítača sa kontroluje aj pri príchode údajov pred časovačom.

Pomalé načítanie zoznamu úloh už samo nevyčerpá celý čas na čítanie stavov. Stav Rendering pri 100 % sa ešte nepovažuje za konečný. Nové záznamy sa párujú podľa projektu a úlohy. Pri ručnom importe sa overí zvolený projekt aj po potvrdení dialógu, otvorená timeline pri tom nie je potrebná, ak je projekt rozpoznaný.

Ak zápis histórie zlyhá, uzavretá relácia sa zmrazí a zápis sa zopakuje. Pri varovaní o neuložení histórie alebo nastavení aplikáciu zatiaľ nevypínaj. Skontroluj voľné miesto a prístup k dátovému priečinku. Počkaj, kým varovanie zmizne a skontroluj históriu.

## Ak problém pretrváva

- Automatická diagnostika zapisuje `%APPDATA%\ResolveEditTracker\tracking-diagnostic.jsonl` (a prípadne `tracking-diagnostic.jsonl.previous`). Obsahuje čas, stavy, dôvody a počet započítaných sekúnd, latenciu API, stav okna a výsledky render queue. Názvy projektov, timelines a ID úloh sú pseudonymizované náhodným kľúčom pre každý štart; neukladá cesty, názvy exportov, obsah vstupu ani surové chybové správy. Ide o lokálny záznam bez odosielania. Dva súbory sa priebežne rotujú približne po 2 MB; pred zdieľaním si ich môžeš prezrieť. Diagnostické súbory sa môžu vymazať po ukončení Stintory, nikdy však nemaž sessions.json, current.json, render_jobs.json alebo settings.json.

## Krátky porovnávací test

Použi skúšobný projekt, nie fakturovanú prácu. Over, že nie je ignorovaný a tracking nie je manuálne pozastavený. Ponechaj rovnaké nastavenia v oboch pokusoch.

1. Spusť ENABLE-RENDER-TRACKING.bat, ukonči Stintory vrátane tray, spusti Resolve cez Linked skratku. Over verziu 1.1.0. Po začiatku merania strihaj približne 5 minút v popredí, potom skry Stintory do tray a strihaj ďalších 5 minút. Ak sa dá, spusti jeden render cez Deliver. Zapíš si čas konkrétnej chyby, očakávané a zobrazené hodnoty. Neodstraňuj render job z queue.
2. Ukonči Resolve a Stintory. Spusť TRACKING-ONLY.bat a znova spusti Resolve cez Linked skratku. Opakuj rovnaký krátky test strihu. Tento režim zámerne vynecháva čítanie render queue; staré render údaje zostanú, nové výsledky z queue sa neimportujú. Bežný tracking a jeho existujúca politika počas renderovania zostávajú.
3. Po ukončení Stintory pošli tracking-diagnostic.jsonl a ak existuje aj .previous. Uveď čas chyby a či šlo o strih, render, alebo nesprávny projekt. Pri probléme s renderom možno navyše spustiť CHECK-RENDER-API.bat s otvoreným projektom a ukončeným Stintory. Je to čítacia diagnostika, nie meranie času. Kým nie je tracking prakticky overený, nepoužívaj jeho výsledky bez kontroly na fakturáciu.
4. Keď skončíš s porovnaním, spusti ENABLE-RENDER-TRACKING.bat a reštartuj Stintory, aby sa obnovilo získavanie údajov z render queue.

