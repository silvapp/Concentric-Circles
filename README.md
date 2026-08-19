# Koła koncentryczne — SVG

Program do tworzenia wzorów z kół koncentrycznych i pionowych linii. Gotowy wzór można zapisać jako plik SVG.

## Uruchamianie ze źródeł

```powershell
python -m pip install -r requirements.txt
python -m ConcentricCircles
```

## Obsługa

1. Ustaw rozmiar obszaru, liczbę obiektów, odstępy i promienie.
2. Kliknij **Generuj losowy układ**.
3. Przeciągaj środki obiektów, aby zmieniać ich położenie.
4. Kliknij dwukrotnie, aby dodać obiekt, albo użyj prawego przycisku myszy lub klawisza `Delete`, aby go usunąć.
5. Użyj `Ctrl + rolka`, aby zmienić promień wybranego obiektu.
6. Kliknij **Zapisz SVG**, aby wyeksportować wzór.

Widok można przesuwać środkowym przyciskiem myszy i skalować rolką. Klawisz `F` dopasowuje cały obszar roboczy.

## Linie podziału materiału

W sekcji **Linie podziału materiału** można dodawać, zmieniać i usuwać:

- linie pionowe określane pozycją `X` w milimetrach,
- linie poziome określane pozycją `Y` w milimetrach.

Linie podziałowe są pomocniczą warstwą podglądu. Nie są dodawane do eksportowanego pliku SVG ani do presetów wzoru. Ich pozycje są zapisywane w bieżącym stanie programu w `settings.ini`.

## Presety i ustawienia

- Wybranie presetu z listy natychmiast go stosuje.
- **Dodaj** zapisuje aktualny wzór. Istniejącą nazwę można nadpisać po potwierdzeniu.
- Presety można usuwać oraz importować i eksportować jako JSON.
- Presety nie zmieniają kolorów, motywu interfejsu ani linii podziałowych.
- Ustawienia i presety są zapisywane w `settings.ini` obok EXE lub w głównym katalogu projektu.

## Budowanie EXE

```powershell
python -m pip install -r requirements-build.txt
.\build_exe.ps1
```

Wynik zostanie zapisany lokalnie jako `dist\ConcentricCircles.exe`. Katalog `dist` jest ignorowany przez Git i nie stanowi części repozytorium.
