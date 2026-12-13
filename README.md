# Cum se formează prețul pe o piață futures abia lansată?

**BET26DEC, primele 10 ședințe la Bursa de Valori București** · 26 noiembrie – 11 decembrie 2026

[Raportul PDF](paper/raport.pdf) · [Sursa LaTeX](paper/raport.tex) · [Date și proveniență](data/README.md) · [Cum continui studiul](METODA.md)

În ziua lansării, **10 din 11 contracte s-au tranzacționat sub minimul zilnic al BET**. Ultimul s-a vândut peste maxim. Comparând doar această tranzacție cu închiderea indicelui, am fi măsurat o primă de 1,32%.

![Prețurile celor 11 contracte în raport cu minimul și maximul BET](outputs/launch.png)

## Cum reconstituim ziua fără istoricul fiecărui ordin

La [10:22](https://www.businessmagazin.ro/actualitate/breaking-news-ziua-bursa-romaneasca-primit-instrument-dupa-ani-amanari-piata-derivate-repornit-astazi-investitorii-pot-castiga-acum-scaderea-pietei-primele-contracte-futures-bet-au-trecut-estinvest-23290036) se încheiaseră 4 tranzacții cu 6 contracte, între 33.000 și 33.060 de puncte, în valoare de 19.806 lei. La [închidere](https://financialintelligence.ro/prima-zi-de-tranzactionare-a-contractelor-futures-pe-indicele-bet-la-bvb-11-contracte-in-9-tranzactii/) erau 9 tranzacții, 11 contracte și 36.387 lei. Fiecare dintre ultimele cinci tranzacții a avut deci câte un contract.

Un punct valorează 0,10 lei. Scădem primele șase contracte și pe ultimul, vândut la 33.800. Suma celor patru prețuri necunoscute este de 132.010 puncte. Minimul futures a fost 32.950. Prin urmare, cel mai mare dintre cele patru prețuri nu putea depăși

$$132\,010-3\cdot32\,950=33\,160 < 33\,349{,}27=\min(\mathrm{BET}).$$

Codul verifică toate cele 884 de secvențe de prețuri compatibile pentru aceste patru tranzacții. În fiecare dintre ele, ultima tranzacție ridică prețul cu minimum 640 de puncte. Indicele a variat în acea zi într-un interval de doar 288,24 puncte. [Calculele complete](outputs/summary.json)

## Cum s-a schimbat prețul după lansare

În 5 din 10 ședințe a existat cel puțin o tranzacție. Pentru fiecare ultim preț tranzacționat, graficul arată toate diferențele relative posibile față de indice, în puncte de bază, folosind extrema inferioară și cea superioară a BET. Punctul compară tranzacția cu închiderea indicelui.

![Limitele diferenței futures față de BET pentru cele cinci ședințe cu tranzacții](outputs/basis.png)

Pe 11 decembrie, BVB a afișat **−2,16%**, deși atât tranzacția din acea zi, cât și precedenta, din 3 decembrie, s-au făcut la 34.000. Variația a fost calculată față de referința de 34.750. Decontarea zilnică poate evolua și în zilele în care nu se tranzacționează niciun contract. [Regulile CCP.RO](https://www.ccpro.ro/wp-content/uploads/CCP.RO_Metodologie-calcul-preturi-de-decontare_RO_ext.pdf) · [Ședințele](outputs/daily.csv) · [Cotațiile](outputs/quotes.csv)

## Cât din diferență se putea tranzacționa?

La închiderea din 11 decembrie, registrul futures arăta 34.000 pentru un contract la cumpărare și 35.500 pentru 70 la vânzare. Am recalculat BET din cele 20 de acțiuni, folosind factorii valabili în acea zi. Coșul reproduce indicele publicat la două zecimale.

![Intervalul bid–ask BET26DEC și limitele de replicare în puncte, 11 decembrie](outputs/BET26DEC.png)

| Operațiune | Preț futures | Coș în puncte, fără costuri | Diferență pe contract | Cantitatea care limitează coșul |
|---|---:|---:|---:|---|
| Vind futures, cumpăr coșul | 34.000 bid | 34.298,95 ask | −29,89 lei | TRP oferă 11 acțiuni din 35,60 necesare |
| Cumpăr futures, vând coșul | 35.500 ask | 34.138,52 bid | −136,15 lei | La M se cere o acțiune din 8,83 necesare |

Cele două diferențe sunt negative chiar dacă ignorăm finanțarea, împrumutul și comisioanele. Nici cantitățile afișate la primul nivel nu acoperă un contract. Prețurile de după închidere nu permit estimarea frecvenței arbitrajului intraday. Nu avem orele fiecărui ordin, disponibilitatea împrumutului sau confirmarea execuției simultane.

[Costuri și sensibilitate](outputs/replication.csv) · [Volum pe fiecare componentă](outputs/components.csv) · [Efectul rotunjirii pentru 1 până la 100 de contracte](outputs/tracking.csv) · [Filtre](outputs/filters.csv)

## Reproducere

Din rădăcina proiectului, cu Python 3.11 sau mai recent, calculele și testele rulează offline cu biblioteca standard.

```sh
python study.py
python -m unittest discover -s tests -v
```

Pentru a regenera și graficele, instalează Matplotlib. Raportul include rezultatele ediției din 11 decembrie. Extinderea setului de date cere și revizuirea textului.

```sh
python -m pip install -r requirements.txt
python study.py --figures
python scripts/build_pdf.py --engine xelatex
```

Pentru XeLaTeX este necesar fontul TeX Gyre Termes. PDF-ul inclus a fost compilat din sursa LaTeX cu Pandoc 3.8, MathML și Qt WebEngine, prin `python scripts/build_pdf.py --engine pandoc --qt-single-process`. Această variantă necesită Pandoc în PATH și pachetul PyQt6-WebEngine.

## Extinderea la 100 de ședințe

[Calendarul BVB](https://www.bvb.ro/TradingAndStatistics/TradingSessionSchedule) plasează a 100-a ședință pe **26 aprilie 2027**, dacă programul rămâne neschimbat. Colectorul păstrează scadențele separat. Pentru cotații sincronizate, analiza intraday aplică limitele de replicare, verifică volumele, măsoară abaterile la o întârziere dată și testează în ambele direcții dacă o piață o anticipează pe cealaltă.

[Instrucțiuni, formatul datelor și limite statistice](METODA.md)
