# Stintory 1.1.0 — lokálne ovládanie merania

**Toto je súkromná testovacia verzia, nie aktualizácia na GitHube.**

## Ako nepočítať čas na osobnom projekte

1. Spusti Stintory a otvor osobný projekt v DaVinci Resolve Studio.
2. V hlavnom okne Stintory klikni **Ignore this project** (Ignorovať tento projekt). Potvrď voľbu.
3. Čas sa prestane automaticky pripisovať projektu. Doteraz nameraná história ostane uložená.
4. Ak chceš projekt znova merať, klikni **Track this project**.

Rovnaký prepínač je aj v **Mini timeri** a v **pravom kliknutí na ikonu Stintory v systémovej lište**. V Settings → Ignored projects môžeš projekty pridávať, odoberať a kontrolovať zoznam. Nastavenie pretrvá aj po reštarte aplikácie.

**Pozor:** Ignorovanie je podľa **názvu** projektu (bez rozlíšenia veľkých/malých písmen). Dva rôzne projekty s rovnakým názvom budú mať rovnaké pravidlo. Ak ich chceš odlíšiť, premenuj ich v Resolve.

## Manuálna pauza

Klikni **Pause tracking**. Stintory nebude automaticky počítať čas žiadnemu projektu, kým sám neklikneš **Resume tracking**. Pauza trvá aj po reštarte, prepnutí projektu, pohybe myši či obnovení API. Dá sa aktivovať aj bez otvoreného projektu. Ovládať ju môžeš aj zo systémovej lišty.

- **Pause tracking** — dočasne zastaví celé automatické meranie, kým ho sám neobnovíš.
- **Ignore this project** — trvale vyradí konkrétny projekt z automatického merania, ostatné projekty sa merajú ďalej.
- Manuálne doplnené časy a staré sessions sa nikdy nemažú len kvôli týmto nastaveniam.
- Keď je projekt ignorovaný, Stintory má uvádzať stav „Project excluded — no time recorded“ a ikona sa správa ako pozastavená.

## Bezpečné skúšanie

Pred inštaláciou ukonči Stintory aj Resolve; odlož si vlastnú kópiu `%APPDATA%\ResolveEditTracker`. Pri inštalácii 1.1.0 sa používa rovnaké dátové úložisko a bezpečnostné zálohovanie.

### Krátky kontrolný scenár (odporúčané)

1. Otvor testovací projekt, počkaj 20–30 sekúnd a over, že čas rastie.
2. Klikni **Pause tracking**, pracuj ďalšiu minútu, over, že čas nevzrastie. Minimalizuj do tray a skontroluj znovu.
3. Reštartuj Stintory. Musí zostať manuálne pozastavené.
4. Klikni **Resume tracking**. Po overení otvoreného projektu musí začať nový záznam.
5. Klikni **Ignore this project**, počkaj minútu a skontroluj, že čas nerastie.
6. Prejdi na iný, neignorovaný projekt. Musí sa merať len ten druhý.
7. Vráť sa do ignorovaného projektu. Nesmie sa spustiť meranie ani zvuk začiatku trackovania.
8. Klikni **Track this project**, over nový záznam po krátkom overení projektu.
9. Otvor History a skontroluj, že pôvodné sessions, časy a sadzby stále existujú.

**Známe hranice:** Scripting API Resolve poskytuje stav vzorkovaním, nie neprerušený prúd udalostí. Zmena projektu sa preto nemusí prejaviť na stotinu sekundy. Neotestované je natívne správanie na konkrétnych strojoch Windows/macOS; pred fakturovaním prvýkrát skontroluj namerané údaje. Ak počas práce stratí aplikácia spojenie s Resolve, nezapočítava neoverený úsek; môže sa líšiť od celkového skutočného času.

