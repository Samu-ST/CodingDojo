# Logica del programma

[`main.py`](main.py) avvia un gestionale da terminale per una biblioteca. Il programma mantiene in memoria il catalogo dei libri, gli utenti e i prestiti e li salva in tre archivi di testo.

## Utilizzo

Usare Python 3.11 o successivo, senza dipendenze esterne. Dalla radice del repository:

```shell
python main.py
```

Il percorso `data` è relativo alla directory corrente: avviare il comando da un'altra cartella usa un altro insieme di archivi. Usare una sola istanza per cartella dati, per evitare sovrascritture concorrenti.

Digitare il numero della voce desiderata e premere Invio. I menu accettano anche gli estremi: `0` torna al menu precedente oppure esce dal menu principale. Scegliere `5` nel menu principale per salvare senza uscire.

## Avvio e menu

All'avvio il programma inizializza le tre raccolte e le popola leggendo gli archivi nella cartella `data`, relativa alla directory da cui viene eseguito. Poi entra nel menu principale e ripete la richiesta di scelta dopo ogni operazione.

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

Ogni nuovo record riceve, nella propria raccolta, l'ID successivo al massimo già presente, partendo da `1`. Disattivare un libro o un utente non elimina il record: i rispettivi elenchi e ricerche lo escludono, ma resta negli archivi. Durante una modifica, lasciare vuoto un campo mantiene il valore precedente.

Registrare un prestito imposta la scadenza a 14 giorni dalla data iniziale, riduce di uno le copie disponibili e incrementa i contatori storici del libro e dell'utente. Prima di procedere, il libro e l'utente devono esistere ed essere attivi, deve esserci almeno una copia disponibile e il numero di prestiti attivi dell'utente deve essere inferiore al suo limite.

La restituzione registra la data corrente, chiude il prestito e ripristina una copia disponibile. Un prestito già chiuso non può essere restituito una seconda volta; il libro deve esistere e il ripristino non può superare il totale delle copie. La restituzione rimane possibile dopo la disattivazione del libro o dell'utente e non decrementa i contatori storici. Un prestito è scaduto se è ancora attivo e la sua scadenza è anteriore a oggi: la scadenza odierna non è ancora scaduta.

Gli ID richiesti da tastiera devono essere interi positivi. Titolo, autore, nome e cognome sono obbligatori alla creazione; anno, copie e limite prestiti devono rientrare rispettivamente negli intervalli inclusivi `1–9999`, `1–1000000` e `1–20`. Gli altri campi testuali sono facoltativi. Il carattere `|` e le interruzioni di riga non sono ammessi nei campi salvati. Una modifica raccoglie prima tutte le risposte: l'interruzione dell'input non applica modifiche parziali.

## Archivi e salvataggio

Gli archivi sono file di testo senza intestazione, con un record per riga e campi separati da `|`. L'ordine dei campi è:

```text
data/books.txt  id|titolo|autore|categoria|anno|ISBN|copie_totali|copie_disponibili|prestiti_totali|attivo
data/users.txt  id|nome|cognome|telefono|email|limite_prestiti|prestiti_totali|attivo
data/loans.txt  id|id_utente|id_libro|data_prestito|scadenza|data_restituzione|attivo
```

Le date sono nel formato `AAAA-MM-GG`; la data di restituzione rimane vuota finché il prestito è aperto. Lo stato usa `1` per attivo e `0` per inattivo. Il formato rimane compatibile con gli archivi esistenti: UTF-8, senza intestazioni o campi aggiuntivi.

Se manca un archivio, la relativa raccolta parte vuota. Errori di accesso, codifica, numero di campi o conversione numerica interrompono l'avvio con un messaggio e codice di uscita `1`, senza riscrivere gli archivi. Le righe vuote vengono ignorate. Un archivio assente non è trattato come un archivio corrotto.

Il salvataggio conserva record inattivi e prestiti chiusi. Prima prepara tutti i nuovi file e le copie di recupero in una sottocartella temporanea di `data`, creata se necessario. Solo quando la preparazione riesce sostituisce gli archivi. Un errore gestito durante la sostituzione avvia il ripristino dei file già sostituiti; se anche il ripristino fallisce, segnala la posizione delle copie di recupero e le conserva. Non cancellare tali copie prima del recupero manuale.

L'uscita normale tenta un salvataggio finale e restituisce codice `0` solo se riesce. La chiusura dell'input durante un'operazione termina invece con codice `1`, senza salvare le modifiche non ancora persistite.

## Organizzazione del codice e sviluppo

| File | Responsabilità |
| --- | --- |
| `main.py` | Caricamento iniziale, gestione degli errori di avvio, ciclo principale e salvataggio finale. |
| `models.py` | Dataclass `Book`, `User` e `Loan`, nell'ordine dei campi degli archivi. |
| `console.py` | Input validato, operazioni, regole dei prestiti, statistiche e menu. |
| `persistence.py` | Conversione dei record, lettura, preparazione dei salvataggi e recupero dopo errori. |
| `test_library.py` | Test automatici tramite `unittest`, senza librerie esterne. |

Gli attributi `total_copies`, `available_copies` e `total_loans` esprimono i contatori senza abbreviazioni. La serializzazione segue l'ordine dei campi delle dataclass: cambiarlo richiede di adeguare insieme modello, lettura, scrittura e test di compatibilità.

Eseguire i test dalla radice:

```shell
python -m unittest -v test_library
```

Le verifiche coprono gli estremi dei menu, il ritorno dai sottomenu, i prestiti scaduti, prestito e restituzione, le richieste non valide senza mutazioni, le modifiche interrotte, gli errori degli archivi, il recupero dei salvataggi e il round-trip dei dati. Le prove CLI copiano gli archivi in directory temporanee: non scrivono sugli originali.

Il logging operativo usa il modulo standard `logging` e non crea file di log. Normalmente mostra avvisi ed errori su stderr. Per abilitare gli eventi informativi:

```shell
python -c "import logging; logging.basicConfig(level=logging.INFO); import main; raise SystemExit(main.main())"
```

Gli eventi registrano operazioni, motivi di rifiuto, conteggi e tipi di errore, senza nomi, email, titoli, ID utente o contenuti dei record. I messaggi interattivi e le liste a video restano distinti dai log.

## Limiti

Il salvataggio usa sostituzioni separate dei tre file: non è una transazione contro arresti improvvisi o mancanza di corrente e non gestisce scritture concorrenti. Gli archivi importati sono controllati per struttura e conversioni, non con una verifica completa di coerenza storica tra ID, date e contatori. Non modificare manualmente gli archivi senza mantenerli coerenti. I dati risiedono in chiaro; autenticazione, interfaccia grafica e funzionalità extra non fanno parte di questa versione.
