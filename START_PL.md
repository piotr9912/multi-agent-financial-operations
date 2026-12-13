# Meridian — pierwsza analiza

1. Rozpakuj ZIP do nowego folderu. Uruchom start_windows.bat dwuklikiem. Potrzebujesz Pythona 3.11–3.14 i dostępu do internetu przy pierwszej instalacji.
2. Poczekaj na komunikat „Uvicorn running” i przejdź do http://127.0.0.1:8005. Zostaw terminal otwarty. Aby zatrzymać serwer, wciśnij Ctrl+C.
3. Na pierwszym ekranie zobaczysz raport sporządzony przez Annę Nowak. Aplikacja domyślnie przypisze Ci rolę Mai Chen, która sprawdza raport. Wybór użytkownika symuluje pracę zespołu.

## Ćwiczenie z przekazania raportu

- Kliknij TR-115. W banku są dwa wiersze po 500 EUR, w księdze jeden. Sprawdź propozycje dalszej analizy i zamknij podgląd.
- Wpisz „Please confirm whether TR-115 is a split settlement.” i kliknij Return.
- W Acting as wybierz Anna Nowak. Wpisz „Allocation schedule requested. Keep TR-115 open.” i kliknij Resubmit.
- Zmień użytkownika na Leon Park. Przeczytaj Decision history, wpisz „Report checked. Follow-up remains open.” i kliknij Approve report. Zatwierdzasz raport. Rozbieżności pozostają widoczne.
- Kliknij Export JSON. Plik zawiera wszystkie sprawy, uzasadnienia priorytetów, wiersze źródłowe, przebieg grafu i decyzje.
- Aby powtórzyć ćwiczenie, kliknij New analysis i Run analysis bez wybierania plików. Autorem zostaje aktualnie wybrany użytkownik. Zmień osobę, aby wystawić ocenę.

## Ćwiczenie w Pythonie

W VS Code otwórz ops/graph.py i odszukaj funkcję risk. Zmień demonstracyjny próg 2000 na 3000. Przed uruchomieniem przewidź, czy TR-116 pozostanie sprawą P1. Sprawdź, co wykryją testy.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

Przywróć poprzedni próg i ponownie uruchom testy. Jeden test integracji z Redisem jest pomijany w wersji lokalnej. Po zmianie kodu uruchom ponownie serwer i rozpocznij nową analizę. Raporty zapisane w ops.sqlite3 zachowują poprzednie wyniki.

## Dane i AI

Korzystaj wyłącznie z danych fikcyjnych. Domyślna wersja używa reguł, LangGraph i lokalnego serwera MCP. Nie wymaga konta OpenAI. PostgreSQL i Redis są dostępne w osobnym wariancie Docker Compose. Oba warianty mają osobne bazy.

Opcjonalne wsparcie modelu wymaga OPENAI_API_KEY i OPENAI_MODEL ustawionych w środowisku serwera. Po zaznaczeniu zgody aplikacja może wykonać do dwóch płatnych zapytań. Wysyła liczebności kategorii, liczebności priorytetów i standardowe instrukcje kontroli. Model nie otrzymuje wierszy CSV ani danych użytkowników. Zweryfikuj tekst przed zatwierdzeniem. Nie umieszczaj klucza w projekcie.
