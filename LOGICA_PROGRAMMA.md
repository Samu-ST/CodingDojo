# Logica del programma

[`main.py`](main.py) avvia un gestionale da terminale per una biblioteca. Il programma mantiene in memoria il catalogo dei libri, gli utenti e i prestiti e li salva nel database SQLite `data/library.sqlite3`. Gli archivi di testo precedenti vengono importati una sola volta.

## Utilizzo

Usare Python 3.11 o successivo con il modulo standard `sqlite3`. La CLI non richiede dipendenze esterne. Dalla radice del repository:

```shell
python main.py
```

Il percorso `data` è relativo alla directory corrente: avviare il comando da un'altra cartella usa un altro database. Usare una sola istanza per cartella dati: i salvataggi sono transazionali, ma ogni istanza lavora su una copia in memoria e potrebbe sovrascrivere gli aggiornamenti di un'altra.

Digitare il numero della voce desiderata e premere Invio. I menu accettano anche gli estremi: `0` torna al menu precedente oppure esce dal menu principale. Scegliere `5` nel menu principale per salvare senza uscire.

### Interfaccia web

Installare Flask e avviare il server locale dalla radice:

```shell
python -m pip install -r requirements.txt
python web.py
```

Aprire `http://127.0.0.1:5000`. Il server ascolta solo sull'interfaccia locale, non offre autenticazione e non è destinato all'esposizione in rete. Il browser permette di cercare e ordinare libri, aggiungere, modificare e disattivare libri e utenti, consultare lo storico, registrare prestiti e rientri, filtrare gli scaduti e vedere le statistiche. Le modifiche web sono salvate immediatamente; un errore annulla l'intera operazione.

Le richieste web di modifica leggono e scrivono sotto lo stesso lock SQLite, evitando sovrascritture tra operazioni web concorrenti. **Non usare contemporaneamente CLI e web sullo stesso database:** la CLI mantiene una propria copia in memoria e un suo successivo salvataggio può sovrascrivere le modifiche web. Chiudere la CLI prima di usare il web e viceversa. Riavviare il web invalida i moduli aperti: ricaricare la pagina prima di inviarli.

### Catalogo di esempio e copertine

`catalog_books.json` raccoglie 30 edizioni italiane di opere note: titolo, autore, categoria redazionale, anno dell'edizione, ISBN, editore e collegamenti alle schede bibliografiche e alle immagini di Open Library. La data di verifica e le dimensioni delle immagini sono registrate nel manifest. L'anno si riferisce all'edizione selezionata, non alla prima pubblicazione dell'opera.

L'importazione è **esplicita**, mai eseguita all'avvio:

```shell
python catalog.py
python catalog.py --data-dir "percorso\cartella\data" --copies 3
```

Il primo comando usa `data` nella directory corrente. Ogni nuovo titolo riceve tre copie dimostrative disponibili, contatori storici a zero e un ID libero. Gli ISBN già presenti, anche scritti con spazi o trattini o nella forma ISBN-10 equivalente, vengono saltati senza sovrascrivere dati, riattivare libri o modificare utenti e prestiti. Ripetere il comando non duplica i libri; l'intera importazione avviene nella stessa transazione SQLite.

Il catalogo web mostra le copertine accanto al numero del libro. Sono immagini delle edizioni collegate dal manifest, non illustrazioni generate; i diritti restano ai rispettivi titolari. Il collegamento «Edizione e copertina: Open Library» permette di controllare la fonte. Nessuna immagine binaria è inclusa nel repository.

Il browser carica le immagini del provider autorizzato `covers.openlibrary.org` e dei suoi mirror ufficiali Internet Archive (`archive.org` e `*.archive.org`), senza referrer e con caricamento differito. Il collegamento diretto segue le [linee guida della Covers API](https://openlibrary.org/dev/docs/api/covers). Le richieste richiedono internet e rendono visibili al provider l'indirizzo IP e le normali informazioni di connessione del browser, non i dati degli utenti della biblioteca. Il server non esegue ricerche esterne né scarica URL inseriti nei form. Per ISBN non presenti nel manifest o immagini non raggiungibili compare «Copertina non disponibile». I libri aggiunti manualmente continuano a funzionare anche senza immagine; un ISBN riconosciuto riutilizza la copertina verificata.

## Avvio e menu

All'avvio il programma apre il database nella cartella `data` e carica le tre raccolte. Se il database non è ancora inizializzato, importa i tre archivi di testo in un'unica transazione; su una cartella nuova inizializza raccolte vuote. Poi entra nel menu principale e ripete la richiesta di scelta dopo ogni operazione.

| Voce del menu | Operazioni previste |
| --- | --- |
| `1` — Libri | Aggiungere, aggiornare o disattivare un libro, cercare per titolo, autore o categoria, elencare i libri attivi e ordinare per titolo, autore o anno. |
| `2` — Utenti | Aggiungere, aggiornare o disattivare un utente, cercare per nome, cognome o email, elencare gli utenti attivi e consultare lo storico dei prestiti per ID utente. |
| `3` — Prestiti | Registrare un prestito o una restituzione ed elencare i prestiti attivi o scaduti. |
| `4` — Statistiche | Riepilogare libri, utenti e prestiti attivi e prestiti scaduti; indicare il libro attivo più prestato e l'utente attivo con il maggior numero di prestiti registrati. |
| `5` — Salva | Scrivere su disco lo stato delle tre raccolte. |
| `0` — Esci | Terminare il menu principale; nei sottomenu `0` è la voce di ritorno prevista. La procedura di uscita tenta un ultimo salvataggio. |

## Modello e regole

- **Libro.** Ha un ID, titolo, autore, categoria, anno, ISBN, numero totale e disponibile di copie, contatore dei prestiti e stato attivo. All'inserimento le copie sono tutte disponibili.
- **Utente.** Ha un ID, nome, cognome, telefono, email, limite configurato di prestiti, contatore dei prestiti e stato attivo.
- **Prestito.** Collega un utente e un libro tramite i loro ID. Registra la data di prestito, la scadenza, l'eventuale data di restituzione e lo stato attivo.

Ogni nuovo record riceve, nella propria raccolta, l'ID successivo al massimo già presente, partendo da `1`. Disattivare un libro o un utente non elimina il record: i rispettivi elenchi e ricerche lo escludono, ma resta nel database. Durante una modifica, lasciare vuoto un campo mantiene il valore precedente.

Registrare un prestito imposta la scadenza a 14 giorni dalla data iniziale, riduce di uno le copie disponibili e incrementa i contatori storici del libro e dell'utente. Prima di procedere, il libro e l'utente devono esistere ed essere attivi, deve esserci almeno una copia disponibile e il numero di prestiti attivi dell'utente deve essere inferiore al suo limite.

La restituzione registra la data corrente, chiude il prestito e ripristina una copia disponibile. Un prestito già chiuso non può essere restituito una seconda volta; il libro deve esistere e il ripristino non può superare il totale delle copie. La restituzione rimane possibile dopo la disattivazione del libro o dell'utente e non decrementa i contatori storici. Un prestito è scaduto se è ancora attivo e la sua scadenza è anteriore a oggi: la scadenza odierna non è ancora scaduta.

Gli ID richiesti da tastiera devono essere interi positivi. Titolo, autore, nome e cognome sono obbligatori alla creazione; anno, copie e limite prestiti devono rientrare rispettivamente negli intervalli inclusivi `1–9999`, `1–1000000` e `1–20`. Gli altri campi testuali sono facoltativi. La CLI mantiene il divieto di `|` e interruzioni di riga nei campi inseriti; SQLite salva i valori tramite parametri SQL, senza concatenarli alle query. Una modifica raccoglie prima tutte le risposte: l'interruzione dell'input non applica modifiche parziali.

## Database, migrazione e salvataggio

La fonte persistente è `data/library.sqlite3`, con tabelle `books`, `users` e `loans`. Sono conservati tutti i campi delle dataclass, inclusi record inattivi e prestiti chiusi. Ogni tabella ha anche una colonna `position` per ripristinare l'ordine della raccolta, compresi gli ordinamenti del catalogo salvati dall'utente.

### Prima importazione

I file legacy sono testi UTF-8 senza intestazione, con un record per riga e campi separati da `|`. L'ordine dei campi da importare è:

```text
data/books.txt  id|titolo|autore|categoria|anno|ISBN|copie_totali|copie_disponibili|prestiti_totali|attivo
data/users.txt  id|nome|cognome|telefono|email|limite_prestiti|prestiti_totali|attivo
data/loans.txt  id|id_utente|id_libro|data_prestito|scadenza|data_restituzione|attivo
```

Le date sono nel formato `AAAA-MM-GG`; la data di restituzione rimane vuota finché il prestito è aperto. Lo stato usa `1` per attivo e `0` per inattivo. Date, testi vuoti, zeri iniziali di telefono e ISBN, contatori e ordine delle righe vengono mantenuti.

Creazione delle tabelle, importazione di tutte e tre le raccolte e indicatore di inizializzazione (`PRAGMA user_version = 1`) sono nella stessa transazione. Se manca un file legacy, la relativa raccolta parte vuota; le righe vuote vengono ignorate. Un errore di accesso, codifica, formato o scrittura annulla la transazione e interrompe l'avvio con codice `1`. Correggere il file e riprovare: un eventuale database rimasto non inizializzato non impedisce un nuovo tentativo.

I `.txt` non vengono modificati, eliminati o aggiornati dai salvataggi. Dopo la prima inizializzazione, il programma non li rilegge, nemmeno se tutte le tabelle sono vuote. Modificarli non aggiorna il database. Un database corrotto, con schema incompatibile o non accessibile genera un errore esplicito, senza essere sostituito automaticamente dai testi.

### Salvataggio transazionale

`5` nel menu principale e l'uscita normale salvano l'intero stato delle tre raccolte in una singola transazione SQLite. Le sostituzioni dei record e il loro ordine diventano persistenti insieme; in caso di errore il rollback mantiene l'ultimo stato confermato, senza salvataggi parziali tra libri, utenti e prestiti. Gli errori vengono segnalati e l'uscita normale restituisce `0` solo se il salvataggio finale riesce.

La chiusura dell'input durante un'operazione termina con codice `1`, senza salvare le modifiche successive all'ultimo salvataggio. L'importazione iniziale, se riuscita, è già confermata prima del menu e non viene annullata dalla chiusura dell'input.

Per una copia di sicurezza semplice, chiudere il programma e copiare il database. Non eliminare il database o gli eventuali file ausiliari SQLite durante l'esecuzione; eliminare il database farebbe perdere i salvataggi successivi all'importazione. Il database generato e i relativi file journal/WAL/SHM sono esclusi da Git tramite `.gitignore`.

## Organizzazione del codice e sviluppo

| File | Responsabilità |
| --- | --- |
| `main.py` | Caricamento iniziale, gestione degli errori di avvio, ciclo principale e salvataggio finale. |
| `models.py` | Dataclass `Book`, `User` e `Loan`, nell'ordine dei campi degli archivi. |
| `console.py` | Input validato, operazioni, regole dei prestiti, statistiche e menu. |
| `persistence.py` | Lettura legacy iniziale, schema SQLite, importazione una tantum e salvataggi transazionali. |
| `test_library.py` | Test automatici tramite `unittest`, senza librerie esterne. |
| `web.py`, `templates/`, `static/` | Interfaccia web locale, form protetti e operazioni transazionali. |
| `test_web.py` | Test dell'interfaccia web con database temporanei. |
| `catalog.py`, `catalog_books.json` | Manifest bibliografico, associazione delle copertine per ISBN e importazione esplicita idempotente. |

Gli attributi `total_copies`, `available_copies` e `total_loans` esprimono i contatori senza abbreviazioni. La lettura legacy segue l'ordine dei campi delle dataclass; le query SQLite usano colonne esplicite ricavate dagli stessi modelli e valori parametrizzati. I nomi delle tabelle sono costanti interne. Cambiare modelli o schema richiede una migrazione dedicata e i relativi test di compatibilità; le versioni di schema sconosciute vengono rifiutate.

Eseguire i test dalla radice:

```shell
python -m unittest -v test_library
```

Con Flask installato, includere anche i test web:

```shell
python -m unittest -v test_library test_web
```

Le verifiche coprono gli estremi dei menu, il ritorno dai sottomenu, i prestiti scaduti, prestito e restituzione, le richieste non valide senza mutazioni e le modifiche interrotte. Per SQLite verificano importazione una tantum, database vuoto già inizializzato, round-trip e ordine, conservazione dei testi legacy, parametri SQL, rollback e retry della migrazione, errori del database e confini dei salvataggi CLI. Le prove usano database temporanei e, quando necessario, copie degli archivi: non scrivono sugli originali.

Il logging operativo usa il modulo standard `logging` e non crea file di log. Normalmente mostra avvisi ed errori su stderr. Per abilitare gli eventi informativi:

```shell
python -c "import logging; logging.basicConfig(level=logging.INFO); import main; raise SystemExit(main.main())"
```

Gli eventi registrano operazioni, motivi di rifiuto, conteggi e tipi di errore, senza nomi, email, titoli, ID utente o contenuti dei record. I messaggi interattivi e le liste a video restano distinti dai log.

## Limiti

SQLite rende atomiche le transazioni, ma la CLI non risolve conflitti tra più istanze con copie in memoria dello stesso database. L'importazione controlla struttura, conversioni e rappresentabilità in SQLite, senza introdurre un audit storico di riferimenti, date, contatori o ID duplicati. Gli interi persistiti devono rientrare nell'intervallo SQLite a 64 bit. I dati risiedono in chiaro; autenticazione, esposizione in rete ed esportazione verso i testi non fanno parte dell'applicazione.
