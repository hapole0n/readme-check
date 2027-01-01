[English](README.md) | **Polski**

# readme-check

<img src="docs/assets/banner.webp" width="838" alt="Pulpit z 1995 roku. W oknie przeglądarki przewija się README. Lupa zatrzymuje się na błędnej liczbie, na dwóch martwych linkach, na obrazku, którego nie ma, i na obrazku bez opisu. Żółta karteczka mówi za każdym razem, co jest nie tak, a lista po lewej rośnie. Na końcu widać poprawioną stronę i nic już nie jest znalezione">

[![CI](https://github.com/hapole0n/readme-check/actions/workflows/ci.yml/badge.svg)](https://github.com/hapole0n/readme-check/actions/workflows/ci.yml)
[![Licencja: MIT](https://img.shields.io/badge/licencja-MIT-000080)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-008080)](pyproject.toml)

readme-check pokazuje README tak, jak pokazuje je GitHub, i wypisuje, co jest w nim zepsute: numer linii, powód i często także
to, co autor miał na myśli. W 49 znanych repozytoriach program zgłosił **330** rzeczy. Każda z nich została sprawdzona, a **3**
to fałszywe alarmy.

## Własne README w minutę

Potrzebny jest Python 3.11 lub nowszy i git. Przeglądarka nie jest potrzebna.

```bash
pip install git+https://github.com/hapole0n/readme-check
cd your-repository
readme-check
```

Strona z filmu to [`examples/broken`](examples/broken/README.md). Ma 25 linii, a odpowiedź wygląda tak:

```text
README.md
    3  error    claim                87 is written here, results.json says 84 (found)
    3  warning  languages-numbers    87 is not in the same section of README.pl.md
    4  error    dead-anchor          no heading #result, did you mean #results?
    4  error    dead-link            docs/setpu.md does not exist, did you mean docs/setup.md?
    6  error    missing-picture      docs/Beans.jpg differs from docs/beans.jpg in upper and lower case, GitHub makes a difference
    8  warning  heading-skip         "How it works" has level 3 after level 1
   11  warning  markdown-in-html     Markdown is not read inside HTML: put an empty line after the tag, and take <div>, a <p> ends there
   14  warning  no-alt               docs/found.jpg has no alt text
   16  warning  empty-start          docs/counting.webp begins with an empty frame
   20  hint     wide-table           the table needs about 475 px, a phone has 358
   25  hint     small-letters        text in docs/chart.png is about 2.7 px high on a phone, the limit is 6

README.pl.md
    1  warning  languages-structure  chart.png is shown in README.md, line 25, and not here
    8  warning  languages-structure  "Jak to działa" has level 2, "How it works" in README.md has level 3

4 errors, 7 warnings, 2 hints
```

![Pierwsza część strony przed poprawką i po niej. Po lewej ramki wokół błędnej liczby, dwóch martwych linków, brakującego obrazka, nagłówka, dwóch gwiazdek, obrazka bez opisu i pustej animacji, po prawej ta sama strona bez błędów](docs/assets/before-after.png)

Kod wyjścia wynosi 1, gdy są błędy, a z opcją `--strict` także przy ostrzeżeniach. Kod 2 oznacza, że sam program nie mógł
działać. `readme-check --html report.html` zapisuje to samo jako stronę. Kliknięcie w usterkę prowadzi do jej miejsca:

![Raport: po lewej usterki w trzech kolorach, po prawej strona z ramkami wokół martwego linku, brakującego obrazka i nagłówka](docs/assets/report.png)

## Co widzą czytelnicy

```bash
pip install "readme-check[pictures] @ git+https://github.com/hapole0n/readme-check"
playwright install chromium
readme-check --pictures out
```

<!-- readme-check: ignore small-letters -->
![To samo README na komputerze, jasne, i na telefonie, ciemne. Oba przewijają się od pierwszej do ostatniej linii](docs/assets/phones.webp)

To polecenie fotografuje każde README jako stronę repozytorium, jako stronę pojedynczego pliku i na telefonie, w jasnych i
ciemnych kolorach. Widać też ramki z uwagami, listy zadań, tabele, przypisy i `<picture>` z ciemną wersją, podobnie jak na
GitHubie, ale nie identycznie: ramki nie mają na przykład ikon. HTML, który usuwa GitHub, znika także tutaj, więc żaden skrypt z
README się nie uruchomi. Obrazka, którego nie ma w gicie, nie widać także tutaj, choć leży na dysku.

Obrazki z innych serwerów pobiera przeglądarka, przy robieniu zdjęć i po otwarciu raportu. Poza tym program korzysta z sieci
tylko wtedy, gdy podasz `--online`.

## Co sprawdza

- **Linki**: pliki, których nie ma w gicie, nazwy, które różnią się wielkością liter (na Macu działają, na GitHubie nie), nagłówki, które nie
  istnieją, w tym samym pliku i w innych. Z opcją `--online` także adresy na innych serwerach.
- **Obrazki**: brakujące albo uszkodzone, bez opisu, za ciężkie, film wstawiony jak obrazek, litery za małe na telefon, animacje, które zaczynają się od
  pustej klatki, trwają krócej niż dwie sekundy albo odtwarzają się tylko raz.
- **Strona**: nagłówki, które pomijają poziom, tabele szersze niż telefon, tabele pokazane jako zwykły tekst, komórki, które GitHub pomija,
  HTML, który usuwa, Markdown wewnątrz HTML-a.
- **Języki**: `README.md` porównane z `README.pl.md`, `README-de.md` albo `README_zh-CN.md`: te same nagłówki, obrazki, tabele, bloki kodu i
  liczby. 24.5 i 24,5 to ta sama liczba.
- **Liczby**: zdania, które mają się zgadzać z `results.json`, i pogrubione liczby, których tam nie ma.
- **Rzeczy prywatne**: współrzędne, nazwiska i numery seryjne w zdjęciach i filmach, ścieżki katalogów domowych, słowa z własnej listy.

`readme-check --rules` wypisuje wszystkie 26 reguł z ich poziomem.

Ustawienia są w pliku `.readme-check.toml` albo w `pyproject.toml` pod `[tool.readme-check]`:

```toml
max-picture-mb = 10
smallest-letters = 6           # pixels on a phone
words = "~/private-words.txt"  # one per line. A message gives the number of the line, not the word
avoid = ["TODO"]
ignore = ["wide-table: README.pl.md"]

[[claims]]                     # this sentence and results.json have to agree
text = "it found **{}** beans"
value = "beans.found"
```

Pojedynczy wyjątek zapisuje się w linii nad usterką: `<!-- readme-check: ignore no-alt -->`.

## Przy każdym pushu

```yaml
- uses: actions/checkout@v7
- uses: hapole0n/readme-check@v0.1.0
  with:
    arguments: --strict
```

Usterki pojawiają się wtedy obok linii w pull requeście. GitHub pokazuje tam tylko część z nich, a wszystkie są w podsumowaniu
uruchomienia. Akcja potrzebuje maszyny z Linuksem albo macOS i Pythona 3.11 lub nowszego, `ubuntu-22.04` ma starszego. To
repozytorium [sprawdza w ten sposób samo siebie](.github/workflows/ci.yml), a główne liczby z tej strony są porównywane z plikiem
[`results.json`](results.json).

## Jak program znajduje za małe litery

Wykres, który łatwo przeczytać na monitorze, dostaje na telefonie 358 pikseli. Program ustala, jak wysokie są wtedy jego litery.
Samego tekstu nie czyta, więc nie potrzebuje ani modelu, ani dużej biblioteki.

![Wykres na telefonie, potem jego fragment powiększony cztery razy. Wokół liter pojawiają się niebieskie ramki, potem czerwona linia pod nimi i wielkość pisma: 2,5 piksela, granica to 6](docs/assets/letters.webp)

1. Kształt to spójne miejsce, które różni się jasnością od otoczenia o co najmniej 40 z 255 poziomów.
2. Wnętrze litery `o` też jest kształtem. Jeden lub dwa kształty w ramce tak wąskiej jak litera są pomijane.
3. Osiem lub więcej kształtów podobnej wysokości, które stoją na jednej linii z małymi odstępami, to tekst. Jeśli wszystkie mają tę samą
   szerokość, to jest to wzór. Liczby na osi stoją daleko od siebie, dlatego grupy cyfr o tej samej wysokości są łączone.
4. Małe litery mają około połowy wielkości pisma, cyfry są trochę wyższe. Z tego wynika wielkość pisma.

Na 56 rysunkach, z czterema krojami pisma w wielkościach od 10 do 44 pikseli, ciemnym na białym i białym na granatowym tle,
program znalazł tekst 54 razy. Wielkość różniła się od prawdziwej o 2,7 % (mediana), a w najgorszym przypadku o 13 %. Pogrubione
litery wielkości 10 pikseli nie zostały znalezione, bo się stykają.

## Wyniki

**Cudze repozytoria.** Ze 146 repozytoriów, z których pochodzi 147 popularnych pakietów npm, powstały dwie listy. Na pierwszej
poprawiane były reguły. Druga, licząca 49 repozytoriów, została przeczytana raz, gdy reguły były gotowe. Tylko szerokość tabel
była wcześniej dopasowywana także na części tych samych stron. Z 330 wyników 199 to obrazki bez opisu, w tym 117 obrazków
sponsorów, a 77 to linki, które bot wpisuje do list współtwórców i które prowadzą donikąd, wszystkie w dwóch repozytoriach.
Wśród pozostałych 54 są: kodeks postępowania, którego nie ma, film zaczynający się od pustej klatki i 4 zdjęcia ze
współrzędnymi.

Wszystkie wyniki są w pliku [`tools/public_findings.csv`](tools/public_findings.csv), a te z pierwszej listy w
[`tools/public_findings_first.csv`](tools/public_findings_first.csv), razem z wersją repozytorium i oceną, żeby można było
sprawdzić to zliczenie. Nie oceniają tych projektów, bo to w większości drobiazgi. Tam, gdzie chodzi o dane prywatne, miejsce nie
jest podane.

![Wykres słupkowy: wyniki w 49 publicznych repozytoriach według reguł, fałszywe alarmy na czerwono](docs/assets/findings.png)

Fałszywe alarmy: wszystkie trzy były wśród 5 zgłoszeń o brakujących plikach. Jedno README było dowiązaniem symbolicznym, a jego
obrazek leżał obok dowiązania. Dwa adresy zaczynają się od `/OWNER/NAME/blob/`. Być może GitHub je przyjmuje. Tego nie
sprawdziłem, dlatego są policzone jako fałszywe. Oba przypadki zostały poprawione po zliczeniu.

**Moje własne repozytoria.** 25 z nich było sprawdzonych, zanim obejrzał je ten program. Nie było tam już martwych linków ani
brakujących obrazków, ale 154 obrazki mają na telefonie litery mniejsze niż 6 pikseli, a 66 tabel jest szerszych niż jego ekran.

| Pytanie | Odpowiedź |
|---|---|
| Czy to jest strona, którą pokazuje GitHub? | GitHub publikuje swój parser, cmark-gfm. Dla 108 z 113 plików README z pakietów npm oba dają tę samą stronę, porównano 94 690 znaczników i słów. W pozostałych 5 adres stoi zaraz po cudzysłowie albo po `<`, wtedy GitHub robi z niego link, a ten program nie |
| Czy zgadzają się nazwy nagłówków? | 2 256 z 2 256 są takie same jak w github-slugger |
| Czy tabela jest za szeroka na telefon? | Bez przeglądarki szerokość jest szacowana. W publicznych repozytoriach Chromium narysował 71 tabel, a 30 z nich było za szerokich. Szacunek znalazł 29 i nie dał fałszywego alarmu. Z opcją `--pictures` mierzy przeglądarka |
| Ile to trwa? | 0,02 sekundy czasu procesora dla publicznego repozytorium (mediana), od jednej do trzech sekund, gdy filmów jest dużo |

Liczby pochodzą z programów w `tools/` i są zapisane w [`results.json`](results.json). Szacunek szerokości tabel był dopasowany
na 291 tabelach, a niektóre z nich są też w tych repozytoriach.

## Co poszło nie tak i co zmieniłem

| Co poszło nie tak | Teraz |
|---|---|
| Program szukał tylko pliku `README.md`. Pierwsze repozytorium z listy, Express, ma `Readme.md` | Wielkość liter nie ma znaczenia, tak jak na GitHubie |
| Nagłówek z `m²` dostawał złą nazwę: `\w` w Pythonie zostawia małą dwójkę, a GitHub ją usuwa. Z niewidocznym znakiem po emoji jest odwrotnie | Reguła opiera się na kategoriach Unicode. Została porównana z github-slugger dla każdego znaku do U+1FFFF, różnią się tylko znaki nowsze niż ta biblioteka i litery w kółkach |
| Wnętrze liter `o` i `e` było liczone jako litera, z pisma o wielkości 44 pikseli wychodziły 23 | Kształty wewnątrz liter są pomijane |
| Krótkie słowa pisane czcionką maszynową były brane za cyfry, wielkość wychodziła nawet o 29 % za mała | Wśród cyfr nie ma wysokich liter |
| Szerokość obrazków była doliczana do tabeli, choć przeglądarka je zmniejsza. Kod był mierzony jak zwykły tekst | Znajdowanych jest 108 zamiast 75 ze 111 za szerokich tabel |
| `alt=""` był zgłaszany, choć mówi, że obrazek jest tylko ozdobą | Zgłaszany jest tylko wtedy, gdy obrazek to jedyna treść linku |
| Brakuje `filter.webp`, może chodziło o `banner.webp`: ścieżka przed nazwą była taka sama | Porównywane są tylko nazwy, w tym samym katalogu |
| Obrazek o wadze 7 kB był za duży, bo ma 1080 pikseli | Zgłaszane są tylko pliki powyżej 100 kB |
| Surowy HTML był czyszczony przez wyszukiwanie i zamianę, więc cudze README mogło uruchomić skrypt w raporcie | HTML jest odczytywany i zapisywany od nowa, a sama strona zabrania skryptów |

## Ograniczenia

- Podgląd nie został porównany ze zdjęciem strony github.com. Styl pochodzi z
  [github-markdown-css](https://github.com/sindresorhus/github-markdown-css), a szerokości 838, 948 i 358 pikseli są założone.
- Diagramy, mapy i wzory są pokazane jako ramka albo jako tekst, kod nie ma kolorów, a `:rocket:` zostaje słowem. Link do pliku
  HTML albo SVG w raporcie nic nie otwiera, bo przeglądarka uruchomiłaby skrypty z tego pliku.
- Link do nagłówka napisany wielkimi literami daje tylko wskazówkę. Nie sprawdziłem, czy GitHub takie linki wybacza.
- Litery, które się stykają, pismo odręczne i tekst biegnący pionowo nie są znajdowane na obrazkach. Powyżej 40 milionów pikseli
  program nie szuka liter.
- Metadane to tutaj EXIF, XMP i teksty w obrazkach oraz nagłówek filmu. Zdjęcia, które na pewno niczego nie mogą zdradzić, lepiej
  sprawdzić programem exiftool.
- Prywatne słowa są szukane w obecnych plikach tekstowych, a nie w historii gita, w PDF ani w plikach Office.
- Program zgłasza obrazek, którego nie da się otworzyć, ale nie zauważa takiego, który jest ucięty w połowie.
- Testy przeszły na Linuksie, z Pythonem 3.11 i 3.13 oraz z Chromium. Windows i macOS nie były sprawdzane.

Pomysły na później: hook dla pre-commit, kontrast tekstu na obrazkach, kolory w kodzie, porównanie z poprzednim wydaniem.

## Struktura

```text
src/readme_check/   document (reads a README), github (parser, anchors), rules/, media/ (pictures, films, letters),
                    page (preview), report, browser, online, cli
examples/           one README with ten mistakes, and the same one repaired
tests/              184 tests: a small repository for every mistake, and the same one without it
tools/              the measurements and the films of this page
```

```bash
git clone https://github.com/hapole0n/readme-check && cd readme-check
pip install -e ".[dev]"
pytest && ruff check .
```

## O projekcie

Program wziął się z pracy nad moimi innymi repozytoriami w grudniu 2026: każde z nich ma README w dwóch językach, z filmami i
zdjęciami, i wszędzie wracały te same błędy. Licznik ziaren z przykładów jest zmyślony, a jego zdjęcie obliczone.

Filmy z tej strony są w [wydaniu](https://github.com/hapole0n/readme-check/releases/latest) jako MP4.

Licencja: [MIT](LICENSE). Arkusz stylów podglądu napisał Sindre Sorhus, [MIT](src/readme_check/css/LICENSE). Czcionki w
`tools/style/fonts` są na licencji SIL Open Font License. Projekt nie jest związany z firmą GitHub.

Oleh Kropyva, Lublin, mail@kropyva.com