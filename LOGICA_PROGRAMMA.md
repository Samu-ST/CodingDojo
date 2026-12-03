# Logica del programma

[`main.py`](main.py) è un gestionale da terminale per una biblioteca. Mantiene in memoria il catalogo dei libri, gli utenti e i prestiti. Qui è descritto il flusso previsto dal codice pubblicato sul fork, con i suoi limiti attuali.

## Avvio e menu

All'avvio il programma inizializza le tre raccolte e le popola leggendo gli archivi nella cartella `data`, relativa alla directory da cui viene eseguito. Poi entra nel menu principale e ripete la richiesta di scelta dopo ogni operazione.

| Voce del menu | Operazioni previste |
| --- | --- |
| `1` — Libri | Aggiungere, aggiornare o disattivare un libro, cercare per titolo, autore o categoria, elencare i libri attivi e ordinare per titolo, autore o anno. |
| `2` — Utenti | Aggiungere, aggiornare o disattivare un utente, cercare per nome, cognome o email, elencare gli utenti attivi e consultare lo storico dei prestiti per ID utente. |
| `3` — Prestiti | Registrare un prestito o una restituzione ed elencare i prestiti attivi. La voce per i prestiti scaduti è mostrata, ma non è collegata alla funzione che li elenca. |
| `4` — Statistiche | Riepilogare libri, utenti e prestiti attivi e prestiti scaduti; indicare il libro attivo più prestato e l'utente attivo con il maggior numero di prestiti registrati. |
| `5` — Salva | Scrivere su disco lo stato delle tre raccolte. |
| `0` — Esci | Terminare il menu principale; nei sottomenu `0` è la voce di ritorno prevista. La procedura di uscita tenta un ultimo salvataggio. |

## Modello e regole

- **Libro.** Ha un ID, titolo, autore, categoria, anno, ISBN, numero totale e disponibile di copie, contatore dei prestiti e stato attivo. All'inserimento le copie sono tutte disponibili.
- **Utente.** Ha un ID, nome, cognome, telefono, email, limite configurato di prestiti, contatore dei prestiti e stato attivo.
- **Prestito.** Collega un utente e un libro tramite i loro ID. Registra la data di prestito, la scadenza, l'eventuale data di restituzione e lo stato attivo.

Ogni nuovo record riceve, nella propria raccolta, l'ID successivo al massimo già presente, partendo da `1`. Disattivare un libro o un utente non elimina il record: i rispettivi elenchi e ricerche lo escludono, ma resta negli archivi. Durante una modifica, lasciare vuoto un campo mantiene il valore precedente.

Registrare un prestito imposta la scadenza a 14 giorni dalla data iniziale, riduce di uno le copie disponibili e incrementa i contatori del libro e dell'utente. La restituzione registra la data corrente, chiude il prestito e ripristina una copia disponibile. Un prestito è scaduto se è ancora attivo e la sua scadenza è anteriore a oggi. Il codice non verifica la disponibilità, lo stato attivo del libro o dell'utente, né il limite personale prima di registrare il prestito.

## Archivi e salvataggio

Gli archivi sono file di testo senza intestazione, con un record per riga e campi separati da `|`. L'ordine dei campi è:

```text
data/books.txt  id|titolo|autore|categoria|anno|ISBN|copie_totali|copie_disponibili|prestiti_totali|attivo
data/users.txt  id|nome|cognome|telefono|email|limite_prestiti|prestiti_totali|attivo
data/loans.txt  id|id_utente|id_libro|data_prestito|scadenza|data_restituzione|attivo
```

Le date sono nel formato `AAAA-MM-GG`; la data di restituzione rimane vuota finché il prestito è aperto. Lo stato usa `1` per attivo e `0` per inattivo. Se manca un archivio, la relativa raccolta parte vuota. Il salvataggio riscrive i tre file in sequenza, conservando anche i record inattivi e i prestiti chiusi.

**Limiti della versione pubblicata:** errori di sintassi e di ordine delle definizioni impediscono l'avvio; il validatore esclude `0` e il valore massimo dei menu (incluso `5`, Salva), e il conteggio dei libri nelle statistiche scorre un elemento oltre il catalogo.
