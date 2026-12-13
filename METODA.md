# Cum continui studiul

Studiul are două seturi de date separate. Observațiile publice de închidere descriu activitatea și prețurile afișate. Testul intraday are nevoie de orele ordinelor de pe ambele piețe. O observație de închidere nu poate fi introdusă în acest test.

## Ședințele 11 până la 100

Comanda de mai jos ilustrează colectarea după ora 18:00 din București, când BVB afișează încă datele pentru ziua cerută. Data este o verificare a paginii curente. Schimbarea ei nu descarcă un istoric. Actualizează simbolul la fiecare scadență conform anunțurilor bursei.

```sh
python -m betf.capture BET26DEC --date 2026-12-14 --out captures
python -m betf.history --captures captures --calendar data/next_sessions.csv --out replay/history.csv
```

Prima comandă citește fișa seriei și sumarul REGF și salvează un JSON pentru ziua respectivă, cu URL-uri, ore UTC de colectare și amprente SHA-256. Orele panourilor sunt locale. Formatul a fost testat pe exemple HTML construite după paginile BVB. Descărcarea HTTP nu a putut fi verificată direct în mediul de analiză. Dacă BVB livrează doar un tabel gol sau modifică rubricile, verifică manual pagina. Comanda respinge câmpuri obligatorii lipsă sau contradictorii.

A doua comandă combină capturile cu ediția fixă. Directorul de capturi trebuie să existe. Calendarul inclus conține toate cele 90 de date planificate. O zi fără captură, inclusiv una viitoare, are status `missing`. Pentru o situație până la o anumită dată folosește un calendar oprit la acea dată. Lipsa unui simbol din sumar nu dovedește volum zero. Câmpurile `last_price` și `last_at` păstrează ce afișa panoul, pe când `last` se completează numai pentru o tranzacție a zilei. Observațiile contradictorii pentru aceeași serie și dată opresc importul. Pentru fiecare scadență se calculează separat termenul rămas, vechimea ultimei tranzacții, spreadul relativ la mijlocul cotațiilor și diferențele față de BET pentru ultimul preț și pentru decontare. Pentru a compara lichiditatea în timp, păstrează împreună doar ședințe cu timp similar până la scadență.

Numărul ședinței este comun tuturor scadențelor active. Prima apariție în date are `first_seen=1`. O serie nouă se vede de la prima captură sau de la data oficială de lansare dacă îi adaugi specificațiile în [series.csv](data/series.csv). Marchează o dată de lansare numai pe baza unui anunț BVB. Verifică dacă programul de la bursă s-a modificat față de [calendarul inclus](data/next_sessions.csv).

## Testul intraday

[Exemplul JSONL](examples/synthetic.jsonl) conține patru observații fictive pentru două acțiuni. El verifică apariția și dispariția unei abateri și cazul în care următoarea observație lipsește. Nu intră în rezultatele BET.

```sh
python -m betf.replay examples/synthetic.jsonl --step 1 --delay 1 --out replay/demo
python -m betf.replay quotes.jsonl --step 60 --delay 1 --tolerance 0 --age 5 --skew 2 --figures --out replay/real
```

Fiecare linie descrie un singur contract la un moment comun. Datele reale trebuie pregătite dintr-un flux cu ore de piață și componența indicelui valabilă la acel moment. Sunt eligibile doar momentele din tranzacționarea continuă comună, excluzând suspendările și licitațiile. Codul verifică etichetele de fază și de timp, weekendul și fereastra obișnuită a acțiunilor, 10:00 până înainte de 17:45. Furnizorul datelor trebuie să identifice excepțiile din calendar, suspendările și fazele fiecărei piețe.

| Câmp | Convenție |
|---|---|
| `symbol`, `ts`, `expiry` | Simbol unic pentru scadență, ora observației și momentul decontării. ISO 8601 cu decalajul UTC al Bucureștiului din ziua respectivă. |
| `phase`, `clock` | `continuous` și `exchange`. Timpul descărcării unei pagini nu este timpul ordinului. |
| `multiplier`, `universe` | Lei pe punct și lista oficială de simboluri. Sunt necesare cele 20 de componente pentru BET. |
| `future`, `stocks[]` | Fiecare are propriul `ts`, `bid`, `ask`, `bid_size`, `ask_size`. Prețuri futures în puncte, acțiuni în lei. Volume în contracte sau în acțiuni. |
| `last`, `last_at` | Opționale. Ultima tranzacție futures se reține separat de prețurile de execuție. |
| `stocks[].symbol`, `shares`, `lot` | Simbolul acțiunii, cantitatea pentru un contract ca fracție exactă ori șir zecimal și mărimea lotului, implicit 1. Folosește factorii și divizorul, fără rotunjirea ponderilor la sutimi. |
| `borrow_rate`, `borrow_qty` | Cost anual în fracție și disponibil pentru vânzare în lipsă, în acțiuni, pe fiecare componentă. Lipsa ratei face limita inferioară necunoscută. Lipsa cantității blochează operațiunea inversă. |
| `dividends[]` | Pe fiecare acțiune, lista fluxurilor cu `known`, `ex`, `pay` și `amount` în lei/acțiune. Lista absentă înseamnă ipoteza zero. Introdu numai informația disponibilă la data respectivă. |
| `funding_rate`, `reinvestment_rate` | Rate continue anuale, ACT/365, de exemplu 0,06 pentru 6%. |
| `stock_fee_bps`, `future_fee` | Cost total dus-întors în pb din valoarea inițială a coșului și lei pe contract, exprimat la scadență. |

### Prețuri și cantități

Pentru o acțiune cu preț de cumpărare afișat $b_i$ și de vânzare $a_i$, coșul costă $A=\sum_i q_i a_i$ la cumpărare și aduce $B=\sum_i q_i b_i$ la vânzare. Se folosește ipoteza unui coș fix până la decontare. Elimină sau modelează separat ajustările de indice și evenimentele corporative care schimbă acest coș. Dividendele anunțate până la observație, cu data ex ulterioară și cel târziu la scadență, sunt capitalizate până la scadență ori actualizate dacă plata are loc după ea.

Limitele sunt cele din [raport](paper/raport.pdf). Împrumutul se taxează liniar pe valoarea inițială la bid. Finanțarea marjelor și impactul ordinelor la ieșire nu sunt modelate separat. La scadență, decontarea în numerar nu garantează lichidarea fiecărei acțiuni la valoarea folosită de indice.

La vânzarea futures, capacitatea fără rotunjiri este minimul dintre volumul bid futures și cantitățile ask ale acțiunilor împărțite la $q_i$. În sens invers se folosesc ask futures, bid-urile acțiunilor și stocul disponibil pentru împrumut. Pentru replicarea exactă numărul de contracte trebuie să fie multiplu al celui mai mic multiplu comun al numitorilor fracțiilor $q_i/lot_i$. Această condiție strictă poate exclude aproape orice operațiune.

Alternativa aproximativă din [tracking.csv](outputs/tracking.csv) minimizează suma valorilor absolute ale abaterilor pe acțiuni, pentru un număr fix de contracte și numerar liber. Pentru fiecare simbol rotunjim la cel mai apropiat întreg și, când limităm volumul, plafonăm la cantitatea afișată. Folosim prețurile de închidere pentru a evalua ambele sensuri. Calculul pe 1 până la 100 de contracte este un exercițiu de sensibilitate și ignoră limita de volum futures. Expunerea reziduală nu măsoară o pierdere realizată.

### Interpretarea ieșirilor

- `books.csv` păstrează diferențele în puncte și lei pe contract, vechimea cotației futures și vechimea maximă și medie a cotațiilor acțiunilor, cantitățile și rezultatul după întârziere. Prețurile calculate pe date vechi rămân pentru diagnostic. Folosește la analiză numai rândurile cu `fresh=True`.
- `filters.csv` separă fiecare scadență și sens. Pragurile implicite sunt 5 secunde vechime maximă și 2 secunde între cea mai recentă și cea mai veche cotație. Frecvența brută împarte abaterile la observațiile sincronizate cu limita calculabilă. Frecvența după filtre numără observațiile care satisfac toate condițiile cunoscute de volum și loturi. Un numitor nul lasă câmpul gol.
- Pentru întârziere, folosim prima observație a aceleiași ședințe la sau după intervalul cerut, în toleranța indicată. Cantitatea nu poate depăși cea inițială. Un eșantion la un minut nu poate verifica execuția după o secundă. Dacă momentul lipsește, rezultatul rămâne gol. Capetele intervalului nu confirmă execuția între ele.
- `episodes.json` grupează numai observații eligibile consecutive, distanțate exact cu `--step` secunde. Durata observată este timpul dintre primul și ultimul eșantion, zero pentru un punct izolat. Pentru o serie la secundă folosește `--step 1`. Pentru prognoze la minut rulează separat cu `--step 60`. Graficele opționale se generează câte unul pe simbol.
- `leadlag.json` compară ambele direcții pe grila aleasă, cu mijloacele bid-ask și randamente logaritmice în pb. Modelul de bază explică următorul randament propriu printr-o constantă, randamentul propriu curent și vechimea maximă a componentelor. Modelul extins adaugă randamentul curent al celeilalte piețe. Sunt necesare trei observații succesive din aceeași ședință. Nu se completează goluri sau nopți.

Estimarea se reface înainte de fiecare ședință pe întregul trecut disponibil. Primul antrenament cere minimum 10 ședințe, 200 de perechi de predicție și 20 de schimbări nenule în fiecare serie. Evaluarea cere minimum 5 ședințe, 100 de perechi și câte 20 de schimbări. Un scor $1-\mathrm{SSE}_{extins}/\mathrm{SSE}_{bază}$ pozitiv indică reducerea erorii în afara eșantionului. De la 20 de ședințe de evaluare, un bootstrap circular cu 2.000 de replici și blocuri de cinci ședințe dă un interval descriptiv de 95% pe pierderile prognozelor deja calculate. Acesta nu include incertitudinea reestimării și nu testează cauzalitatea.

Un fișier gol de prognoze înseamnă că nu există observații eligibile pe grilă. `insufficient_data` indică un prag de eșantion neatins. Niciunul dintre aceste rezultate nu arată că legătura dintre piețe este zero.
