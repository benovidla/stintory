# Stintory 1.1.0 — načítanie render queue

Pred aktualizáciou ukonči Resolve aj Stintory vrátane tray, zálohuj `%APPDATA%\ResolveEditTracker` a nainštaluj Windows Linked 1.1.0 do samostatného trvalého priečinka cez INSTALL.bat.

## Ako vyskúšať

1. Otvor projekt v DaVinci Resolve Studio. Nechaj v Stintory zapnuté sledovanie a projekt nesmie byť ignorovaný.
2. V Deliver nastav výstup a pridaj novú úlohu do Render Queue. Nechaj ju aspoň pár sekúnd viditeľnú, potom spusti render. Môžeš skryť Stintory do tray a prepnúť do inej aplikácie.
3. Po dokončení nechaj úlohu v queue. V Stintory rozbaľ projekt: riadok **Čas renderovania (API)** a jednotlivé exporty majú ukázať čas, ktorý vrátil Resolve. Pri viacerých úlohách môže načítanie chvíľu trvať (rotuje sa cez frontu).
4. Ak chceš načítať staršie hotové úlohy, ktoré ostali v queue (aj z verzie 1.0.3), otvor tento projekt v Resolve, vyber ho v Stintory a stlač **Importovať dokončené rendery / Import completed renders**. Potvrď import. Počas ďalších najviac 60 sekúnd sa načítavajú dostupné výsledky, bez duplikácie existujúcich záznamov. Toto je informatívny import, nie spätná fakturácia.
5. Porovnaj údaj s trvaním z Deliver. Pri nezhode alebo ak sa zobrazuje pomlčka, ponechaj dokončenú úlohu v Resolve, ukonči Stintory (aby diagnostika nesúťažila s trackermi), spusti **CHECK-RENDER-API.bat** a pošli výstup. Skript nečíta mená projektov/videí ani cesty výstupov, iba názvy polí a vybrané stavové hodnoty. Je čisto čítací, s časovým limitom.

Čas renderovania (Stintory) zobrazuje čas zachytený počas práce. Čas renderovania (API) zobrazuje údaje z dokončených úloh Deliver. Tieto dve hodnoty sa môžu prekrývať a nesčítavajú sa.

## Pravidlá

- Zdroj je `GetRenderJobList()` a `GetRenderJobStatus(jobId)`, konkrétne pole `TimeTakenToRenderInMs` (milisekundy). Kód nevytvára odhad z dĺžky videa ani z ETA. Niektoré zostavy Resolve toto pole nemusia vrátiť. Rozpoznávanie dokončenia využíva aj numerické percento a neprítomnosť chyby, preto nevyžaduje anglický názov stavu. Ide o čas hlásený Resolve, nie nezávislý dôkaz, že súbor výstupu je bezchybný.
- Čas je informatívny a uložený v samostatnom `render_jobs.json`. Staré projekty, sessions, faktúry a ich súčty sa nemenia. Nová suma z render queue sa nikdy nepripočíta druhýkrát do faktúry. Pôvodná politika merania sessions vrátane voľby Keep tracking while Resolve is rendering je zachovaná; historické renderSeconds sa nemiešajú s novým údajom (v CSV sú označené osobitne).
- Explicitná pauza a ignorovanie projektu majú prednosť aj pri renderoch. Úlohy pozorované počas pauzy alebo ignorovania sa z bezpečnostných dôvodov neimportujú ani spätne, vrátane už rozbehnutých úloh. Na nový pokus po obnovení sledovania pridaj novú úlohu s novým ID.
- Nové úlohy sa rozlišujú podľa projektu a ID úlohy. V rámci projektu sa každé ID zapíše najviac raz. Pri opätovnom renderovaní toho istého ID sa čas druhýkrát nezapočíta. Pri nových joboch rovnakého súboru sa do súčtu pridá ich čas.
- Ak je fronta veľká, hotový job je vymazaný skôr, než ho Stintory prečíta, alebo sa render uskutoční bez dostupných údajov API, výsledok môže chýbať. Quick Export, proxy, cache a remote render nie sú garantované. Pri ručnom importe starých výsledkov sa neodhaduje dátum ich dokončenia, eviduje sa čas načítania.
- Tichý režim, tray, ignorované projekty a zálohovanie dát z predchádzajúcich lokálnych verzií ostávajú zachované. Natívny test Windows + Resolve Studio je stále potrebný.
