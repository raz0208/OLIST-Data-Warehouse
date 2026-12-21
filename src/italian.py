"""Italian version of the dashboard: English text in src/app.py -> Italian text.

The {fields} are filled in by app.py and must stay the same in both languages.
A text that is missing here is shown in English.
"""
from numbers import Number
from string import Formatter

MONTHS = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
          "agosto", "settembre", "ottobre", "novembre", "dicembre"]

TEXT = {
    # ---------- Page, filters and header ----------
    "Olist sales dashboard": "Dashboard delle vendite Olist",
    "Running the queries…": "Esecuzione delle query…",
    "The warehouse is not ready. Run `python src/run.py` first.\n\n{err}":
        "Il data warehouse non è pronto. Esegui prima `python src/run.py`.\n\n{err}",
    "Filters": "Filtri",
    "Year": "Anno",
    "All years": "Tutti gli anni",
    "Customer state": "Stato del cliente",
    "All states": "Tutti gli stati",
    "Category": "Categoria",
    "All categories": "Tutte le categorie",
    "With a category selected, delivery, rating, customer and payment figures cover "
    "the orders that contain at least one item from it.":
        "Se selezioni una categoria, i dati su consegne, valutazioni, clienti e pagamenti riguardano "
        "gli ordini che contengono almeno un suo articolo.",
    "Revenue is the price of items sold, without freight. Canceled and unavailable orders are left out.":
        "Il fatturato è il prezzo degli articoli venduti, senza la spedizione. "
        "Gli ordini annullati e non disponibili sono esclusi.",
    "No orders match these filters. Remove one to see data again.":
        "Nessun ordine corrisponde a questi filtri. Rimuovine uno per rivedere i dati.",
    "R$ {:.1f}M": "R$ {:.1f} mln",
    "R$ {:.0f}K": "R$ {:.0f} mila",
    "Revenue": "Fatturato",
    "Orders": "Ordini",
    "Average order": "Ordine medio",
    # Short names, because the boxes at the top are narrow
    "Late deliveries": "Ritardi",
    "Average rating": "Voto medio",
    "Repeat rate": "Riacquisti",
    "Sales": "Vendite",
    "Geography": "Geografia",
    "Deliveries": "Consegne",
    "Satisfaction": "Soddisfazione",
    "Customers and payments": "Clienti e pagamenti",
    ":material/auto_awesome: AI analyst": ":material/auto_awesome: Analista IA",
    "Delivery risk": "Rischio di ritardo",

    # ---------- Data and SQL ----------
    "See the data and SQL": "Vedi i dati e l'SQL",
    "Query": "Query",
    "Overview": "Panoramica",
    "Sales by month": "Vendite per mese",
    "Category share": "Quota per categoria",
    "Purchases by state": "Acquisti per stato",
    "In out state": "Dentro e fuori dallo stato",
    "In state by state": "Acquisti nello stesso stato",
    "Delivery overview": "Panoramica delle consegne",
    "Delivery by state": "Consegne per stato",
    "Late by month": "Ritardi per mese",
    "Rating by category": "Valutazione per categoria",
    "Rating by state": "Valutazione per stato",
    "Delay correlation": "Correlazione con il ritardo",
    "Rating by delay": "Valutazione per ritardo",
    "Installments": "Rate",

    # ---------- 1. Sales ----------
    "January 2017 to August 2018, without the incomplete first and last months":
        "Da gennaio 2017 ad agosto 2018, senza i primi e gli ultimi mesi, incompleti",
    "By month of purchase": "Per mese di acquisto",
    "Monthly revenue": "Fatturato mensile",
    "In R$. {period}.": "In R$. {period}.",
    "<b>R$ {revenue:,.0f}</b><br>{orders:,} orders": "<b>R$ {revenue:,.0f}</b><br>{orders:,} ordini",
    "Average order value": "Valore medio dell'ordine",
    "In R$ per order. {period}.": "In R$ per ordine. {period}.",
    "<b>R$ {aov:,.2f}</b><br>{orders:,} orders": "<b>R$ {aov:,.2f}</b><br>{orders:,} ordini",
    "Revenue by category": "Fatturato per categoria",
    "% of revenue. The {shown} largest of {total} categories make up {pct:.0f}%.":
        "% del fatturato. Le {shown} categorie più grandi su {total} valgono il {pct:.0f}%.",
    "% of revenue": "% del fatturato",

    # ---------- 2. Geography ----------
    "Where orders come from": "Da dove arrivano gli ordini",
    "Share of orders by customer state. Darker is more.":
        "Quota di ordini per stato del cliente. Più scuro significa di più.",
    "Share of orders by customer state. Brighter is more.":
        "Quota di ordini per stato del cliente. Più chiaro significa di più.",
    "<b>{orders:,} orders</b><br>R$ {revenue:,.0f}<br>{state}":
        "<b>{orders:,} ordini</b><br>R$ {revenue:,.0f}<br>{state}",
    "Top states by purchases": "Stati con più acquisti",
    "Number of orders": "Numero di ordini",
    "<b>{orders:,} orders</b> ({orders_pct:.1f}%)<br>R$ {revenue:,.0f}<br>{state}":
        "<b>{orders:,} ordini</b> ({orders_pct:.1f}%)<br>R$ {revenue:,.0f}<br>{state}",
    "In-state and out-of-state purchases": "Acquisti dentro e fuori dallo stato",
    "Share of items bought from a seller in the customer's own state, or in another one":
        "Quota di articoli acquistati da un venditore dello stesso stato del cliente o di un altro stato",
    "In-state": "Stesso stato",
    "Out-of-state": "Altro stato",
    "{type}: {pct:.0f}% ({items:,} items, average freight R$ {freight:.2f})":
        "{type}: {pct:.0f}% ({items:,} articoli, spedizione media R$ {freight:.2f})",
    "<b>{pct:.1f}%</b><br>{items:,} items<br>{type}": "<b>{pct:.1f}%</b><br>{items:,} articoli<br>{type}",
    "States that buy most from their own sellers": "Stati che comprano di più dai propri venditori",
    "% of items bought in-state": "% di articoli acquistati nello stesso stato",
    "<b>{in_state_pct:.1f}%</b> of {items:,} items<br>{state}":
        "<b>{in_state_pct:.1f}%</b> di {items:,} articoli<br>{state}",

    # ---------- 3. Deliveries ----------
    "No delivered orders match these filters.": "Nessun ordine consegnato corrisponde a questi filtri.",
    "Average delivery time": "Tempo medio di consegna",
    "Days from purchase to delivery, by customer state. Overall: {days:.1f} days.":
        "Giorni dall'acquisto alla consegna, per stato del cliente. In totale: {days:.1f} giorni.",
    "{avg_days:.0f} d": "{avg_days:.0f} g",
    "<b>{avg_days:.1f} days</b><br>{delivered_orders:,} delivered orders<br>{state}":
        "<b>{avg_days:.1f} giorni</b><br>{delivered_orders:,} ordini consegnati<br>{state}",
    "Late deliveries by state": "Consegne in ritardo per stato",
    "% of delivered orders that arrived after the estimated date. Highest {shown}.":
        "% di ordini consegnati arrivati dopo la data stimata. I {shown} valori più alti.",
    "% of delivered orders that arrived after the estimated date":
        "% di ordini consegnati arrivati dopo la data stimata",
    "<b>{late_pct:.1f}%</b> of {delivered_orders:,} orders<br>{state}":
        "<b>{late_pct:.1f}%</b> di {delivered_orders:,} ordini<br>{state}",
    "Late deliveries over time": "Consegne in ritardo nel tempo",
    "% of delivered orders, by month of purchase": "% di ordini consegnati, per mese di acquisto",
    "<b>{late_pct:.1f}%</b> of {delivered_orders:,} orders":
        "<b>{late_pct:.1f}%</b> di {delivered_orders:,} ordini",

    # ---------- 4. Satisfaction ----------
    "No rated deliveries match these filters.": "Nessuna consegna valutata corrisponde a questi filtri.",
    "Rating by arrival": "Valutazione per data di arrivo",
    "Average rating out of 5, compared with the estimated delivery date":
        "Valutazione media su 5, rispetto alla data di consegna stimata",
    "<b>{avg_rating:.2f}</b> from {rated_orders:,} orders<br>{arrival}":
        "<b>{avg_rating:.2f}</b> su {rated_orders:,} ordini<br>{arrival}",
    "Over 7 days early": "Oltre 7 giorni in anticipo",
    "1 to 7 days early": "Da 1 a 7 giorni in anticipo",
    "On the estimated day": "Nel giorno stimato",
    "1 to 3 days late": "Da 1 a 3 giorni in ritardo",
    "4 to 7 days late": "Da 4 a 7 giorni in ritardo",
    "Over 7 days late": "Oltre 7 giorni in ritardo",
    "Correlation with the rating": "Correlazione con la valutazione",
    "From -1 to +1. Zero means no linear link.": "Da -1 a +1. Zero significa nessun legame lineare.",
    "Days of delay": "Giorni di ritardo",
    "Days to deliver": "Giorni per la consegna",
    "A negative number means that ratings fall as the days go up. Delay is counted "
    "from the estimated date, so early orders have a negative delay.":
        "Un numero negativo significa che le valutazioni scendono quando i giorni aumentano. Il ritardo si "
        "conta dalla data stimata, quindi gli ordini in anticipo hanno un ritardo negativo.",
    "with at least {shown} rated orders": "con almeno {shown} ordini valutati",
    "with any rated order": "con almeno un ordine valutato",
    "<b>{avg_rating:.2f}</b> from {rated_orders:,} orders<br>{category}":
        "<b>{avg_rating:.2f}</b> su {rated_orders:,} ordini<br>{category}",
    "Best rated categories": "Categorie con le valutazioni migliori",
    "Worst rated categories": "Categorie con le valutazioni peggiori",
    "Average rating out of 5, categories {note}": "Valutazione media su 5, categorie {note}",
    "<b>{avg_rating:.2f}</b> from {rated_orders:,} orders<br>{state}":
        "<b>{avg_rating:.2f}</b> su {rated_orders:,} ordini<br>{state}",
    "Rating by customer state": "Valutazione per stato del cliente",
    "Average rating out of 5. Brighter is better.": "Valutazione media su 5. Più chiaro significa migliore.",
    "Average rating out of 5. Darker is better.": "Valutazione media su 5. Più scuro significa migliore.",
    "Lowest rated states": "Stati con le valutazioni più basse",
    "Average rating out of 5": "Valutazione media su 5",

    # ---------- 5. Customers and payments ----------
    "Returning customers": "Clienti che ritornano",
    "People who bought on two or more different days, within the filters":
        "Persone che hanno acquistato in due o più giorni diversi, nei limiti dei filtri",
    "Repeat purchase rate": "Tasso di riacquisto",
    "Out of {customers:,.0f} customers": "Su {customers:,.0f} clienti",
    "Rate with same-day orders": "Tasso con ordini dello stesso giorno",
    "Also counts people whose orders were all placed on the same day":
        "Conta anche le persone che hanno fatto tutti gli ordini nello stesso giorno",
    "Payment methods": "Metodi di pagamento",
    "% of payments. One order can have several.": "% dei pagamenti. Un ordine può averne più di uno.",
    "<b>{payments:,} payments</b><br>R$ {value:,.0f}<br>{payment_type}":
        "<b>{payments:,} pagamenti</b><br>R$ {value:,.0f}<br>{payment_type}",
    "Credit card": "Carta di credito",
    "Debit card": "Carta di debito",
    "Voucher": "Buono",
    "Boleto": "Boleto",
    "Credit card installments": "Rate con carta di credito",
    "Number of payments by number of installments": "Numero di pagamenti per numero di rate",
    "No credit card payments match these filters.":
        "Nessun pagamento con carta di credito corrisponde a questi filtri.",
    "<b>%{y:,} payments</b><br>R$ %{customdata:,.0f} on average<br>%{x} installments<extra></extra>":
        "<b>%{y:,} pagamenti</b><br>R$ %{customdata:,.0f} in media<br>Rate: %{x}<extra></extra>",

    # ---------- 6. AI analyst. The model answers in the language of the question. ----------
    "Why do customers in {state} ({name}) give low ratings, "
    "compared with Brazil as a whole? What should Olist do?":
        "Perché i clienti in {state} ({name}) danno valutazioni basse, "
        "rispetto al Brasile nel suo complesso? Che cosa dovrebbe fare Olist?",
    "Analyze the negative reviews of the category {category}. Is the problem the "
    "delivery, the product or the seller? What should Olist do?":
        "Analizza le recensioni negative della categoria {category}. Il problema è la "
        "consegna, il prodotto o il venditore? Che cosa dovrebbe fare Olist?",
    "Why are deliveries to {state} ({name}) late more often "
    "than in Brazil as a whole? What should Olist do?":
        "Perché le consegne in {state} ({name}) sono in ritardo più spesso "
        "che nel Brasile nel suo complesso? Che cosa dovrebbe fare Olist?",
    "Added details on {found}.": "Aggiunti i dettagli su: {found}.",
    "The model is reading the data…": "Il modello sta leggendo i dati…",
    "The model did not answer: {err}": "Il modello non ha risposto: {err}",
    "Ask the AI analyst": "Chiedi all'analista IA",
    "A language model running on this computer reads summaries from the warehouse and a "
    "sample of reviews, then suggests causes and actions. Nothing leaves the computer. "
    "It uses the year filter only. An answer takes about a minute.":
        "Un modello linguistico in esecuzione su questo computer legge i riepiloghi del data warehouse e un "
        "campione di recensioni, poi suggerisce cause e azioni. Nessun dato lascia il computer. "
        "Usa solo il filtro dell'anno. Una risposta richiede circa un minuto.",
    "Ollama is not running. Install it from ollama.com and start it, "
    "then run `ollama pull {model}` in a terminal.":
        "Ollama non è in esecuzione. Installalo da ollama.com e avvialo, "
        "poi esegui `ollama pull {model}` in un terminale.",
    "Ollama has no model yet. Run `ollama pull {model}` in a terminal, then reload this page.":
        "Ollama non ha ancora un modello. Esegui `ollama pull {model}` in un terminale, poi ricarica la pagina.",
    "Model": "Modello",
    "State": "Stato",
    "**Low ratings in a state**": "**Valutazioni basse in uno stato**",
    "Diagnose ratings": "Analizza le valutazioni",
    "Why does {state} have low ratings?": "Perché {state} ha valutazioni basse?",
    "**Negative reviews in a category**": "**Recensioni negative in una categoria**",
    "Analyze reviews": "Analizza le recensioni",
    "What do the negative reviews of {category} say?":
        "Che cosa dicono le recensioni negative della categoria {category}?",
    "**Late deliveries in a state**": "**Consegne in ritardo in uno stato**",
    "Diagnose delays": "Analizza i ritardi",
    "Why are deliveries to {state} late?": "Perché le consegne in {state} sono in ritardo?",
    "Or ask your own question": "Oppure fai una domanda",
    "For example: which categories should we fix first, and why?":
        "Per esempio: quali categorie dovremmo sistemare per prime, e perché?",
    "Ask": "Chiedi",
    "Answered by {model} in {seconds:.0f} seconds. "
    "Check important numbers against the other tabs before acting on them.":
        "Risposta di {model} in {seconds:.0f} secondi. "
        "Verifica i numeri importanti nelle altre schede prima di agire.",
    "See the data sent to the model": "Vedi i dati inviati al modello",

    # ---------- 7. Delivery risk ----------
    "Training the model…": "Addestramento del modello…",
    "Will this order arrive late?": "Questo ordine arriverà in ritardo?",
    "A model that scores each new order with the information known at checkout. It was "
    "trained on orders bought before April 2018 and tested on the "
    "{orders:,} delivered after. Not affected by the filters.":
        "Un modello che valuta ogni nuovo ordine con le informazioni note al momento dell'acquisto. È stato "
        "addestrato sugli ordini precedenti ad aprile 2018 e testato sui "
        "{orders:,} consegnati dopo. Non dipende dai filtri.",
    "Late orders caught in the riskiest 10%": "Ritardi individuati nel 10% più a rischio",
    "A random 10% of orders would hold 10% of the late ones":
        "Un 10% di ordini scelto a caso conterrebbe il 10% dei ritardi",
    "Late rate in the riskiest 10%": "Tasso di ritardo nel 10% più a rischio",
    "Against {rate:.1%} for all orders in the test period": "Contro {rate:.1%} per tutti gli ordini del periodo di test",
    "AUC": "AUC",
    "0.5 means guessing, 1.0 means perfect": "0,5 significa tirare a caso, 1,0 significa perfetto",
    "**Try an order**": "**Prova un ordine**",
    "Seller state": "Stato del venditore",
    "Days promised to the customer": "Giorni promessi al cliente",
    "Order value (R$)": "Valore dell'ordine (R$)",
    "Freight (R$)": "Spedizione (R$)",
    "Weight (g)": "Peso (g)",
    "Month of purchase": "Mese di acquisto",
    "Items": "Articoli",
    "Sellers": "Venditori",
    "Lower risk than average": "Rischio inferiore alla media",
    "Higher risk than average": "Rischio superiore alla media",
    "High risk: worth acting on": "Rischio alto: conviene intervenire",
    "Chance of arriving late": "Probabilità di arrivare in ritardo",
    "**{verdict}.** That is {times:.1f} times the average order ({rate:.1%}).":
        "**{verdict}.** È {times:.1f} volte il rischio di un ordine medio ({rate:.1%}).",
    "Ways to act on a high score: promise a later date, choose a seller nearer the "
    "customer, or ship this order first.":
        "Come intervenire su un rischio alto: promettere una data più lontana, scegliere un venditore più "
        "vicino al cliente o spedire prima questo ordine.",
    "What the model relies on": "Su che cosa si basa il modello",
    "Share of the model's accuracy that comes from each factor":
        "Quota della precisione del modello che deriva da ogni fattore",
    # The factor names come from LABELS in src/predict.py
    "Seller in the same state": "Venditore nello stesso stato",
    "Number of items": "Numero di articoli",
    "Number of sellers": "Numero di venditori",
    "Order value": "Valore dell'ordine",
    "Freight": "Spedizione",
    "Weight": "Peso",
    "Days promised": "Giorni promessi",
}

# Every name must be different: the menus tell the categories apart by their name.
CATEGORIES = {
    "agro_industry_and_commerce": "Agroindustria e commercio",
    "air_conditioning": "Climatizzazione",
    "art": "Arte",
    "arts_and_craftmanship": "Arti e artigianato",
    "audio": "Audio",
    "auto": "Auto",
    "baby": "Neonati",
    "bed_bath_table": "Letto, bagno e tavola",
    "books_general_interest": "Libri di interesse generale",
    "books_imported": "Libri importati",
    "books_technical": "Libri tecnici",
    "cds_dvds_musicals": "CD e DVD musicali",
    "christmas_supplies": "Articoli natalizi",
    "cine_photo": "Cinema e foto",
    "computers": "Computer",
    "computers_accessories": "Accessori per computer",
    "consoles_games": "Console e videogiochi",
    "construction_tools_construction": "Edilizia: utensili da costruzione",
    "construction_tools_lights": "Edilizia: illuminazione",
    "construction_tools_safety": "Edilizia: sicurezza",
    "cool_stuff": "Articoli originali",
    "costruction_tools_garden": "Edilizia: giardino",
    "costruction_tools_tools": "Edilizia: attrezzi",
    "diapers_and_hygiene": "Pannolini e igiene",
    "drinks": "Bevande",
    "dvds_blu_ray": "DVD e Blu-ray",
    "electronics": "Elettronica",
    "fashio_female_clothing": "Moda: abbigliamento donna",
    "fashion_bags_accessories": "Moda: borse e accessori",
    "fashion_childrens_clothes": "Moda: abbigliamento bambini",
    "fashion_male_clothing": "Moda: abbigliamento uomo",
    "fashion_shoes": "Moda: scarpe",
    "fashion_sport": "Moda: sport",
    "fashion_underwear_beach": "Moda: intimo e mare",
    "fixed_telephony": "Telefonia fissa",
    "flowers": "Fiori",
    "food": "Alimentari",
    "food_drink": "Alimentari e bevande",
    "furniture_bedroom": "Mobili per la camera da letto",
    "furniture_decor": "Mobili e decorazioni",
    "furniture_living_room": "Mobili per il soggiorno",
    "furniture_mattress_and_upholstery": "Materassi e imbottiti",
    "garden_tools": "Attrezzi da giardino",
    "health_beauty": "Salute e bellezza",
    "home_appliances": "Elettrodomestici",
    "home_appliances_2": "Elettrodomestici 2",
    "home_comfort_2": "Comfort per la casa 2",
    "home_confort": "Comfort per la casa",
    "home_construction": "Costruzione della casa",
    "housewares": "Casalinghi",
    "industry_commerce_and_business": "Industria, commercio e affari",
    "kitchen_dining_laundry_garden_furniture": "Mobili per cucina, lavanderia e giardino",
    "la_cuisine": "La cuisine",
    "luggage_accessories": "Valigie e accessori",
    "market_place": "Marketplace",
    "music": "Musica",
    "musical_instruments": "Strumenti musicali",
    "office_furniture": "Mobili per ufficio",
    "party_supplies": "Articoli per feste",
    "perfumery": "Profumeria",
    "pet_shop": "Animali domestici",
    "security_and_services": "Sicurezza e servizi",
    "signaling_and_security": "Segnaletica e sicurezza",
    "small_appliances": "Piccoli elettrodomestici",
    "small_appliances_home_oven_and_coffee": "Piccoli elettrodomestici: forno e caffè",
    "sports_leisure": "Sport e tempo libero",
    "stationery": "Cartoleria",
    "tablets_printing_image": "Tablet, stampa e immagini",
    "telephony": "Telefonia",
    "toys": "Giocattoli",
    "unknown": "Sconosciuta",
    "watches_gifts": "Orologi e regali",
}

# Month names and separators for the axes of the Plotly charts
PLOTLY = {"locale": "it", "locales": {"it": {"dictionary": {}, "format": {
    "months": [m.capitalize() for m in MONTHS],
    "shortMonths": [m[:3].capitalize() for m in MONTHS],
    "decimal": ",", "thousands": ".",
}}}}


class ItalianNumbers(Formatter):
    """Like str.format, with numbers written the Italian way: 1,234.5 -> 1.234,5"""

    def format_field(self, value, spec):
        text = super().format_field(value, spec)
        return text.translate(str.maketrans(",.", ".,")) if isinstance(value, Number) else text
