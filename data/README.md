# Datele ediției din 11 decembrie 2026

Toate orele sunt locale, Europe/Bucharest. Numerele din CSV au punct zecimal. Celulele goale reprezintă informații indisponibile. Datele sunt extrase numerice din pagini publice și din nota proiectului. Paginile BVB cu cotații se schimbă în fiecare zi. O accesare ulterioară poate afișa alte valori.

## Seria și calendarul

- [Specificațiile de lansare](https://www.bvb.ro/infocont/infocont26/RO_Precizari_incepere_tranzactionare_BET26DEC_25112026.pdf) și [documentul BVB pentru poziția long](https://m.bvb.ro/juridic/files/futures/ro/KID_BET_Index_Futures_long_RO%2025112026.pdf) stabilesc data de lansare, scadența, decontarea în numerar și multiplicatorul de 0,10 lei pe punct. BET26DEC are ISIN RODE351KV8V9. La lansare era activă o singură serie. Grila de 10 puncte reprezintă 1 leu pe contract.
- [CCP.RO, metodologia prețurilor de decontare](https://www.ccpro.ro/wp-content/uploads/CCP.RO_Metodologie-calcul-preturi-de-decontare_RO_ext.pdf), secțiunea A.1, p. 3, descrie prioritatea licitației, a tranzacțiilor eligibile, a ordinelor și a prețului teoretic. Fereastra și regulile pot fi ajustate de contrapartea centrală.
- [Calendar și orar BVB](https://www.bvb.ro/TradingAndStatistics/TradingSessionSchedule). După 26 noiembrie, 30 noiembrie și 1 decembrie au fost libere. [Calendarul prospectiv](next_sessions.csv) conține cele 90 de ședințe rămase conform programului consultat la 13 decembrie. Sunt excluse weekendurile, 24, 25 și 31 decembrie 2026, 1, 6 și 7 ianuarie 2027. Verifică eventualele decizii BVB de modificare înainte de actualizare.

## Tranzacții și cotații

[Ședințele](sessions.csv) folosesc minimul, maximul și închiderea zilnică BET din [Investing.com](https://au.investing.com/indices/bet-historical-data) pentru 26 noiembrie până la 11 decembrie. Coloana last se completează numai dacă seria s-a tranzacționat în ziua respectivă. [Panourile](panels.csv) păstrează separat data ultimei tranzacții și ora afișării. [Agregatele](launch.json) permit verificarea rulajelor.

| Cod | Proveniență și interpretare |
|---|---|
| F1 | [Financial Intelligence](https://financialintelligence.ro/prima-zi-de-tranzactionare-a-contractelor-futures-pe-indicele-bet-la-bvb-11-contracte-in-9-tranzactii/), 26 noiembrie. 9 tranzacții, 11 contracte, 36.387 lei, minim 32.950, maxim și ultim preț 33.800. Referința de 33.710 este anunțată în fișa BVB. |
| BM | [Business Magazin](https://www.businessmagazin.ro/actualitate/breaking-news-ziua-bursa-romaneasca-primit-instrument-dupa-ani-amanari-piata-derivate-repornit-astazi-investitorii-pot-castiga-acum-scaderea-pietei-primele-contracte-futures-bet-au-trecut-estinvest-23290036), 26 noiembrie, situația de la 10:22. 6 contracte, 4 tranzacții, 19.806 lei. Ora rezumă articolul. Volumul ask nu apare. |
| N | [Raport BVB noiembrie](https://bvb.ro/info/Rapoarte/Lunare/NOIEMBRIE2026.pdf#page=34), p. 34. Totalul de 12 contracte, 10 tranzacții și 39.777 lei minus F1 lasă un contract, o tranzacție și 3.390 lei pentru 27 noiembrie. |
| PLAN | Nota locală inițială din 1 decembrie, fișa 02, transcrie [panoul BVB](https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=BET26DEC) din 27 noiembrie la 18:00. Ultima tranzacție la 16:30, bid 32.850 × 4 și ask 34.000 × 3. Prețul tranzacției se verifică prin N. Cotațiile și orele, la rezoluție de minut, nu au putut fi reconfirmate pe pagina dinamică. |
| F2 | [Financial Market](https://financialmarket.ro/piata-de-capital/market-news/rezumatul-saptamanii-30-noiembrie-4-decembrie-2026/), 2 decembrie. Două contracte, ultimul la 34.010. Numărul de tranzacții este unul sau două. |
| F3 | [Investițional](https://www.investitional.ro/component/content/article/inv-import-2374a8ee0e99882ee2f33c42af17b680?Itemid=101&catid=50), ediția din 4 decembrie despre joi, 3 decembrie. O tranzacție la 34.000, patru poziții deschise, bid 33.900 și ask 35.500. Numărul de contracte rămâne necunoscut. |
| AM | [Fișa BVB](https://bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=BET26DEC), 11 decembrie la 10:17:04. Ultimul preț era încă cel din 3 decembrie la 16:47:08. Deducem zero tranzacții pentru cele cinci ședințe intermediare. BET 34.243,67 este valoarea afișată în același panou. Cele 4 poziții deschise și decontarea de 34.750 sunt atribuite închiderii din 10 decembrie, conform actualizării la închidere și referinței din 11 decembrie. |
| PM | [Fișa BVB](https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=BET26DEC), 11 decembrie la 18:00:02. Bid 34.000 × 1 și ask 35.500 × 70. Ultima tranzacție la 16:50:15. |
| REGF | [BVB, ziua curentă, futures](https://bvb.ro/TradingAndStatistics/Trading/CurrentTradingDay?i=5&t=0), 11 decembrie. 2 contracte într-o tranzacție, 6.800 lei, 6 poziții deschise, decontare 34.000. |

## Cele 20 de acțiuni

[Componența curentă din 11 decembrie](https://m.bvb.ro/FinancialInstruments/Indices/IndicesProfiles?r=1) dă numărul de acțiuni folosit la calcul, FF, FR, FC, prețul, capitalizarea de 144.278.748.718,46 lei și divizorul 4.215.412,9995. Am exclus ponderile anunțate pentru ajustarea următoare. În particular, pentru ONE se folosesc cele 110.500.000 de acțiuni din calculul indicelui. Ponderile rotunjite sunt păstrate doar pentru verificări.

[Fișierul cu acțiuni](basket_20261211.csv) păstrează linkul individual BVB pe fiecare rând. Panoul fiecărei acțiuni afișa ora 18:00:00. Ora ultimei tranzacții este alta. Niciuna nu stabilește vechimea ordinului limită. Indicele era la 34.226,48, cu ultima actualizare la 17:50:16. Prețurile sunt în lei pe acțiune, iar cantitățile în acțiuni.

Ratele de dobândă și comisioanele din scenarii sunt ipoteze explicite. Nu am reconstruit un istoric al disponibilității împrumutului și al dividendelor cunoscute în fiecare minut.
