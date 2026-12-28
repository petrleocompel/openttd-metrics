"""Czech texts of the dashboards, used by ``generate.py``.

``TEXT`` maps every English text a dashboard shows to its translation; the
generator stops when one is missing or no longer used. ``CARGO`` and
``INDUSTRIES`` translate what the bridge writes into the data, with the names
OpenTTD itself uses in Czech (``lang/czech.txt``). Names of towns, stations,
lines and vehicles are shown as the bridge wrote them; its ``OTTD_LANGUAGE``
decides how the default ones are written.
"""

CARGO = {
    "Passengers": "Cestující", "Coal": "Uhlí", "Mail": "Pošta", "Oil": "Ropa", "Livestock": "Dobytek",
    "Goods": "Zboží", "Grain": "Zrní", "Wood": "Dřevo", "Iron Ore": "Železná ruda", "Steel": "Ocel",
    "Valuables": "Cennosti", "Wheat": "Pšenice", "Paper": "Papír", "Gold": "Zlato", "Food": "Jídlo",
    "Rubber": "Kaučuk", "Fruit": "Ovoce", "Maize": "Kukuřice", "Copper Ore": "Měděná ruda",
    "Water": "Voda", "Diamonds": "Diamanty", "Sugar": "Cukr", "Toys": "Hračky", "Batteries": "Baterie",
    "Sweets": "Bonbony", "Toffee": "Karamel", "Cola": "Kola", "Candyfloss": "Cukrová vata",
    "Bubbles": "Bubliny", "Plastic": "Plast", "Fizzy Drinks": "Limonáda",
    # Not cargoes: a line that carries several, and a vehicle that carries nothing.
    "Mixed": "Smíšený", "None": "Žádný",
}

INDUSTRIES = {
    "Coal Mine": "Uhelný důl", "Power Station": "Elektrárna", "Sawmill": "Pila", "Forest": "Les",
    "Oil Refinery": "Rafinerie", "Oil Rig": "Ropná plošina", "Factory": "Továrna",
    "Printing Works": "Tiskárna", "Steel Mill": "Ocelárna", "Farm": "Farma",
    "Copper Ore Mine": "Důl na měděnou rudu", "Oil Wells": "Ropný vrt", "Bank": "Banka",
    "Food Processing Plant": "Potravinářský závod", "Paper Mill": "Papírna", "Gold Mine": "Zlatý důl",
    "Diamond Mine": "Diamantový důl", "Iron Ore Mine": "Důl na železnou rudu",
    "Fruit Plantation": "Ovocný sad", "Rubber Plantation": "Kaučuková plantáž",
    "Water Supply": "Zdroj vody", "Water Tower": "Vodojem", "Lumber Mill": "Pila",
    "Candyfloss Forest": "Les cukrové vaty", "Sweet Factory": "Továrna na sladkosti",
    "Battery Farm": "Farma na baterie", "Cola Wells": "Kolové studny", "Toy Shop": "Hračkářství",
    "Toy Factory": "Továrna na hračky", "Plastic Fountains": "Plastové fontány",
    "Fizzy Drink Factory": "Sodovkárna", "Bubble Generator": "Generátor bublin",
    "Toffee Quarry": "Karamelolom", "Sugar Mine": "Cukerný důl",
    # What accepts cargo in a town besides its industries.
    "Houses": "Domy",
}

SAVEGAME = "Vyžaduje čtení uložených her (OTTD_SAVE_DIR)."

TEXT = {
    # ---- Shared: dashboards, variables, units ------------------------------------
    "OpenTTD Overview": "OpenTTD Přehled",
    "OpenTTD Lines": "OpenTTD Linky",
    "OpenTTD Stations": "OpenTTD Stanice",
    "OpenTTD Finances": "OpenTTD Finance",
    "OpenTTD Fleet": "OpenTTD Vozový park",
    "OpenTTD Opportunities": "OpenTTD Příležitosti",
    "OpenTTD Cargo": "OpenTTD Náklad",
    "OpenTTD Acceptance": "OpenTTD Příjem nákladu",
    "OpenTTD Company": "OpenTTD Firma",
    "OpenTTD Server": "OpenTTD Server",
    "Data source": "Zdroj dat",
    "Game": "Hra",
    "Company": "Firma",
    "Vehicle type": "Typ vozidla",
    "Cargo": "Náklad",
    "Station type": "Typ stanice",
    "Station or town contains": "Stanice nebo město obsahuje",
    "Line name contains": "Název linky obsahuje",
    "Vehicle or line contains": "Vozidlo nebo linka obsahuje",
    "Industry cargo": "Náklad průmyslu",
    "Industry type": "Typ průmyslu",
    "Accepted by": "Přijímá",
    "Population": "Populace",
    "Town name contains": "Název města obsahuje",
    "Any": "Libovolná",
    "500 or more": "500 a více",
    "1 000 or more": "1 000 a více",
    "2 000 or more": "2 000 a více",
    "5 000 or more": "5 000 a více",
    "suffix: d/min": "suffix: dní/min",
    "suffix: yr": "suffix: roku",
    " of ": " z ",
    "None": "Žádné",
    "No data": "Žádná data",
    "No snapshot": "Žádný snímek",
    "Paused": "Pozastaveno",

    # ---- Vehicle and station types -----------------------------------------------
    "Trains": "Vlaky",
    "Road vehicles": "Silniční vozidla",
    "Aircraft": "Letadla",
    "Ships": "Lodě",
    "Lorries": "Nákladní auta",
    "Buses": "Autobusy",
    "Train station": "Nádraží",
    "Lorry station": "Nákladová rampa",
    "Bus stop": "Autobusová zastávka",
    "Airport": "Letiště",
    "Harbour": "Přístav",
    "Train stations": "Nádraží",
    "Lorry stations": "Nákladové rampy",
    "Bus stops": "Autobusové zastávky",
    "Airports": "Letiště",
    "Harbours": "Přístavy",

    # ---- Snapshot age, shared by the savegame dashboards --------------------------
    "Snapshot age": "Stáří snímku",
    "Age of the savegame this dashboard shows. The bridge reads every autosave the server writes "
    "(every 10 minutes by default); the server does not save while it is paused.":
        "Stáří uložené hry, kterou tento dashboard zobrazuje. Bridge čte každé automatické uložení "
        "serveru (ve výchozím nastavení každých 10 minut); pozastavený server neukládá.",

    # ---- Overview ------------------------------------------------------------------
    "Single-screen overview of an OpenTTD server, sized for a 1920x1080 display.":
        "Přehled serveru OpenTTD na jedné obrazovce, navržený pro rozlišení 1920x1080.",
    "Game date": "Herní datum",
    "Current in-game date.": "Aktuální datum ve hře.",
    "Game speed": "Rychlost hry",
    "In-game days per real minute over the last two polls. Normal speed is about 27; 0 means the game "
    "is paused (a dedicated server pauses while nobody is connected).":
        "Herní dny za skutečnou minutu z posledních dvou měření. Běžná rychlost je asi 27; 0 znamená, "
        "že je hra pozastavená (dedikovaný server se pozastaví, když není nikdo připojen).",
    "Players online": "Hráči online",
    "Connected clients, including spectators.": "Připojení klienti včetně diváků.",
    "Company value": "Hodnota firmy",
    "Company value at the end of the last finished quarter.":
        "Hodnota firmy na konci posledního dokončeného čtvrtletí.",
    "Companies": "Firmy",
    "Companies in the game.": "Firmy ve hře.",
    "Vehicles": "Vozidla",
    "All vehicles of the selected companies.": "Všechna vozidla vybraných firem.",
    "All vehicles.": "Všechna vozidla.",
    "Stations": "Stanice",
    "All stations of the selected companies.": "Všechny stanice vybraných firem.",
    "All stations.": "Všechny stanice.",
    "Cargo last quarter": "Náklad za minulé čtvrtletí",
    "Cargo units delivered in the last finished quarter, summed over the selected companies. "
    "The admin port caps a company at 65,535.":
        "Jednotky nákladu doručené v posledním dokončeném čtvrtletí, sečtené za vybrané firmy. "
        "Admin port hlásí za jednu firmu nejvýše 65 535.",
    "Cargo units delivered in the last finished quarter. The admin port caps a company at 65,535.":
        "Jednotky nákladu doručené v posledním dokončeném čtvrtletí. Admin port hlásí za jednu firmu "
        "nejvýše 65 535.",
    "Data age": "Stáří dat",
    "Time since the bridge last wrote a point. It polls every 15 s by default; a growing value means "
    "the bridge or the game server is down.":
        "Doba od posledního zápisu bridge. Ve výchozím nastavení se dotazuje každých 15 s; rostoucí "
        "hodnota znamená, že neběží bridge nebo herní server.",
    "Bank balance": "Stav na účtu",
    "Money in the bank.": "Peníze na účtu.",
    "Profit this year": "Letošní zisk",
    "Income minus expenses since 1 January of the current game year; resets every year.":
        "Příjmy minus výdaje od 1. ledna aktuálního herního roku; každý rok začíná od nuly.",
    "Loan": "Půjčka",
    "Current loan.": "Aktuální půjčka.",
    "Cargo delivered per quarter": "Doručený náklad za čtvrtletí",
    "Cargo units delivered in the last finished quarter (capped at 65,535 by the admin port).":
        "Jednotky nákladu doručené v posledním dokončeném čtvrtletí (admin port hlásí nejvýše 65 535).",
    "Performance rating": "Hodnocení výkonu",
    "Performance rating of the last finished quarter, 0 to 1000.":
        "Hodnocení výkonu za poslední dokončené čtvrtletí, 0 až 1000.",
    "Vehicles per company": "Vozidla podle firem",
    "Total number of vehicles.": "Celkový počet vozidel.",
    "Cargo this quarter": "Náklad za toto čtvrtletí",
    "Cargo units delivered so far in the running quarter; it starts again at zero every three game "
    "months.":
        "Jednotky nákladu doručené zatím v běžícím čtvrtletí; každé tři herní měsíce začíná od nuly.",
    "Companies now": "Firmy teď",
    "Latest values per company, sorted by company value. Shows the last 3 minutes regardless of the "
    "time range.":
        "Poslední hodnoty za každou firmu, seřazené podle hodnoty firmy. Ukazuje poslední 3 minuty bez "
        "ohledu na zvolené časové období.",
    "Online": "Online",
    "Balance": "Účet",
    "Profit (year)": "Zisk (rok)",
    "Value": "Hodnota",
    "Rating": "Hodnocení",
    "Cargo (qtr)": "Náklad (čtvrtl.)",
    "Vehicles by type": "Vozidla podle typu",
    "Vehicles of the selected companies, stacked by type.": "Vozidla vybraných firem, skládaná podle typu.",
    "Vehicles, stacked by type.": "Vozidla, skládaná podle typu.",
    "Stations by type": "Stanice podle typu",
    "Stations of the selected companies, stacked by facility. A station with several facilities counts "
    "once for each.":
        "Stanice vybraných firem, skládané podle částí. Stanice s více částmi se počítá za každou "
        "z nich.",
    "Stations, stacked by facility. A station with several facilities counts once for each.":
        "Stanice, skládané podle částí. Stanice s více částmi se počítá za každou z nich.",

    # ---- Lines ------------------------------------------------------------------------
    "Which lines make money and which lose it. A line is a vehicle group, or for ungrouped vehicles "
    "the route they share. Needs the savegame reader (OTTD_SAVE_DIR).":
        "Které linky vydělávají a které prodělávají. Linka je skupina vozidel, u nezařazených vozidel "
        "trasa, kterou sdílejí. " + SAVEGAME,
    "Lines": "Linky",
    "Lines with at least one vehicle.": "Linky s alespoň jedním vozidlem.",
    "Losing lines": "Ztrátové linky",
    "Lines whose vehicles together lost money in the last finished game year.":
        "Linky, jejichž vozidla dohromady v posledním dokončeném herním roce prodělala.",
    "Lost on them": "Ztráta na nich",
    "Sum of last year's losses over the losing lines.": "Součet loňských ztrát ztrátových linek.",
    "Profit last year": "Loňský zisk",
    "Vehicle profit of all lines in the last finished game year (income minus running costs; "
    "purchases, construction and loan interest are not part of it).":
        "Zisk vozidel všech linek v posledním dokončeném herním roce (příjmy minus provozní náklady; "
        "nákupy, výstavba a úroky z půjčky se nezapočítávají).",
    "Losing vehicles": "Ztrátová vozidla",
    "Vehicles that lost money in the last finished game year.":
        "Vozidla, která v posledním dokončeném herním roce prodělala.",
    "Worst line": "Nejhorší linka",
    "The line with the lowest profit last year.": "Linka s nejnižším loňským ziskem.",
    "Best line": "Nejlepší linka",
    "The line with the highest profit last year.": "Linka s nejvyšším loňským ziskem.",
    "Lowest profit last year": "Nejnižší loňský zisk",
    "The 12 lines that earned the least in the last finished game year. Red bars lost money.":
        "12 linek, které v posledním dokončeném herním roce vydělaly nejméně. Červené sloupce "
        "prodělaly.",
    "All lines, worst first. Return is last year's profit divided by what the vehicles are worth now. "
    "\"This year\" restarts every 1 January, so early in a year it says little.":
        "Všechny linky od nejhorší. Výnos je loňský zisk dělený současnou hodnotou vozidel. „Letos“ "
        "začíná každého 1. ledna od nuly, takže na začátku roku mnoho neříká.",
    "Line": "Linka",
    "Type": "Typ",
    "Veh.": "Voz.",
    "This year": "Letos",
    "Per vehicle": "Na vozidlo",
    "Return": "Výnos",
    "Losing veh.": "Ztrát. voz.",
    "Worst vehicle": "Nejhorší vozidlo",
    "Fleet value": "Hodnota vozidel",
    "Yearly profit of the six worst lines": "Roční zisk šesti nejhorších linek",
    "Profit of the last finished year at each snapshot, for the six lines that are worst now. A line "
    "that stays below zero is a real loss maker, one dip is usually a bad year.":
        "Zisk za poslední dokončený rok v každém snímku, pro šest linek, které jsou teď nejhorší. "
        "Linka, která zůstává pod nulou, opravdu prodělává; jeden propad bývá jen špatný rok.",
    "Every vehicle, worst first. A vehicle younger than two years is not judged by the game yet.":
        "Všechna vozidla od nejhoršího. Vozidlo mladší než dva roky hra ještě nehodnotí.",
    "Vehicle": "Vozidlo",
    "Route": "Trasa",
    "Age (years)": "Stáří (roky)",
    "Reliability": "Spolehlivost",
    "Capacity": "Kapacita",

    # ---- Stations ----------------------------------------------------------------------
    "Where passengers and cargo pile up and which stations are served badly. The filters apply to "
    "every panel: the cargo, what the station consists of (choose Airport to see only stations with an "
    "airport) and a part of the name of the station or of its town. Needs the savegame reader "
    "(OTTD_SAVE_DIR).":
        "Kde se hromadí cestující a náklad a které stanice jsou obsluhovány špatně. Filtry platí pro "
        "všechny panely: náklad, z čeho se stanice skládá (zvol Letiště a uvidíš jen stanice "
        "s letištěm) a část názvu stanice nebo jejího města. " + SAVEGAME,
    "Stations of the selected type that handle the selected cargo.":
        "Stanice vybraného typu, které odbavují vybraný náklad.",
    "Waiting now": "Čeká teď",
    "Units of the selected cargo waiting at the selected stations.":
        "Jednotky vybraného nákladu čekající ve vybraných stanicích.",
    "Passengers waiting": "Čekající cestující",
    "Passengers waiting at the selected stations. Zero when the Cargo filter excludes passengers.":
        "Cestující čekající ve vybraných stanicích. Nula, pokud filtr Náklad cestující vylučuje.",
    "Fullest station": "Nejplnější stanice",
    "The selected station with the most of the selected cargo waiting.":
        "Vybraná stanice, kde čeká nejvíce vybraného nákladu.",
    "Average rating": "Průměrné hodnocení",
    "Mean rating over the selected stations for the selected cargo. The share of produced cargo a "
    "station receives grows with its rating.":
        "Průměrné hodnocení vybraných stanic pro vybraný náklad. Podíl vyrobeného nákladu, který "
        "stanice dostane, roste s jejím hodnocením.",
    "Poor ratings": "Slabá hodnocení",
    "Station cargoes rated below 38 %, which the game calls poor or worse.":
        "Náklady ve stanicích s hodnocením pod 38 %, které hra označuje jako slabé nebo horší.",
    "Worst served": "Nejhůře obsluhováno",
    "The station cargo with the lowest rating.": "Náklad ve stanici s nejnižším hodnocením.",
    "Most cargo waiting": "Nejvíce čekajícího nákladu",
    "The 12 largest piles. A pile that keeps growing needs more or bigger vehicles.":
        "12 největších hromad. Hromada, která stále roste, potřebuje více vozidel nebo větší.",
    "Waiting": "Čeká",
    "Stations and cargo": "Stanice a náklad",
    "Every cargo a station handles: how much waits, how the station is rated for it and how long ago "
    "a vehicle last loaded it. Type lists what the station consists of.":
        "Každý náklad, který stanice odbavuje: kolik ho čeká, jak je za něj stanice hodnocena a před "
        "jakou dobou ho naposledy naložilo vozidlo. Typ uvádí, z čeho se stanice skládá.",
    "Station": "Stanice",
    "Town": "Město",
    "Days since pickup": "Dní od naložení",
    "Waiting at the six fullest stations": "Čekající náklad v šesti nejplnějších stanicích",
    "The selected cargo waiting at each snapshot, for the six selected stations that are fullest now.":
        "Vybraný náklad čekající v každém snímku, pro šest vybraných stanic, které jsou teď nejplnější.",
    "Lowest ratings": "Nejnižší hodnocení",
    "The 12 worst rated station cargoes. Ratings fall when vehicles come rarely, load slowly or are "
    "old.":
        "12 nejhůře hodnocených nákladů ve stanicích. Hodnocení klesá, když vozidla jezdí zřídka, "
        "nakládají pomalu nebo jsou stará.",
    "Waiting by cargo": "Čekající náklad podle druhu",
    "Cargo waiting at the selected stations at each snapshot, stacked by cargo type.":
        "Náklad čekající ve vybraných stanicích v každém snímku, skládaný podle druhu nákladu.",

    # ---- Finances ------------------------------------------------------------------------
    "The yearly finance window of the selected companies: revenue and running costs per transport "
    "type, and what the rest was spent on. Needs the savegame reader (OTTD_SAVE_DIR).":
        "Roční finanční okno vybraných firem: příjmy a provozní náklady podle druhu dopravy a za co "
        "se utratil zbytek. " + SAVEGAME,
    "The yearly finance window: revenue and running costs per transport type, and what the rest was "
    "spent on. Needs the savegame reader (OTTD_SAVE_DIR).":
        "Roční finanční okno: příjmy a provozní náklady podle druhu dopravy a za co se utratil "
        "zbytek. " + SAVEGAME,
    "Revenue": "Příjmy",
    "Income from delivered cargo in the last finished game year.":
        "Příjmy z doručeného nákladu v posledním dokončeném herním roce.",
    "Running costs": "Provozní náklady",
    "Vehicle running costs in the last finished game year.":
        "Provozní náklady vozidel v posledním dokončeném herním roce.",
    "Property upkeep": "Údržba majetku",
    "Station and infrastructure maintenance in the last finished game year.":
        "Údržba stanic a infrastruktury v posledním dokončeném herním roce.",
    "Operating profit": "Provozní zisk",
    "Revenue minus running costs and property upkeep, last finished game year.":
        "Příjmy minus provozní náklady a údržba majetku, poslední dokončený herní rok.",
    "Operating margin": "Provozní marže",
    "Operating profit as a share of revenue.": "Provozní zisk jako podíl z příjmů.",
    "Invested": "Investováno",
    "Construction and new vehicles bought in the last finished game year.":
        "Výstavba a nová vozidla koupená v posledním dokončeném herním roce.",
    "Loan interest": "Úroky z půjčky",
    "Interest paid in the last finished game year.": "Úroky zaplacené v posledním dokončeném herním roce.",
    "Revenue and running costs last year": "Loňské příjmy a provozní náklady",
    "What each transport type earned and what its vehicles cost to run in the last finished game "
    "year. A type whose costs reach its revenue does not pay for itself.":
        "Kolik každý druh dopravy vydělal a kolik stál provoz jeho vozidel v posledním dokončeném "
        "herním roce. Druh, jehož náklady dosahují příjmů, se nezaplatí.",
    "Spending last year": "Loňské výdaje",
    "Where the money went in the last finished game year, largest first.":
        "Kam šly peníze v posledním dokončeném herním roce, od největší položky.",
    "Spent": "Utraceno",
    "Construction": "Výstavba",
    "New vehicles": "Nová vozidla",
    "Running trains": "Provoz vlaků",
    "Running road vehicles": "Provoz silničních vozidel",
    "Running aircraft": "Provoz letadel",
    "Running ships": "Provoz lodí",
    "Other": "Ostatní",
    "Cargo delivered last quarter": "Náklad doručený za minulé čtvrtletí",
    "Units of each cargo delivered in the last finished quarter.":
        "Jednotky každého nákladu doručené v posledním dokončeném čtvrtletí.",
    "Delivered": "Doručeno",
    "Revenue per year by transport type": "Roční příjmy podle druhu dopravy",
    "Revenue of the last finished game year at each snapshot, stacked by transport type.":
        "Příjmy za poslední dokončený herní rok v každém snímku, skládané podle druhu dopravy.",
    "Profit per year by transport type": "Roční zisk podle druhu dopravy",
    "Revenue minus running costs of the last finished game year, per transport type. Below zero the "
    "type costs more to run than it earns.":
        "Příjmy minus provozní náklady za poslední dokončený herní rok podle druhu dopravy. Pod nulou "
        "stojí provoz víc, než kolik druh vydělá.",
    "Spending per year": "Roční výdaje",
    "Spending of the last finished game year at each snapshot, stacked by category.":
        "Výdaje za poslední dokončený herní rok v každém snímku, skládané podle kategorie.",

    # ---- Fleet -------------------------------------------------------------------------------
    "Age, reliability and use of every vehicle: what needs replacing and what runs empty. Needs the "
    "savegame reader (OTTD_SAVE_DIR).":
        "Stáří, spolehlivost a využití každého vozidla: co potřebuje vyměnit a co jezdí prázdné. "
        + SAVEGAME,
    "Vehicles in the snapshot.": "Vozidla ve snímku.",
    "Average age": "Průměrné stáří",
    "Mean vehicle age.": "Průměrné stáří vozidel.",
    "Past their lifespan": "Za hranicí životnosti",
    "Vehicles older than their design life. Their reliability keeps falling until they are replaced.":
        "Vozidla starší, než je jejich životnost. Jejich spolehlivost klesá, dokud nejsou vyměněna.",
    "Average reliability": "Průměrná spolehlivost",
    "Mean reliability at the moment of the snapshot. It drops between services.":
        "Průměrná spolehlivost v okamžiku snímku. Mezi servisy klesá.",
    "Stopped": "Zastaveno",
    "Vehicles stopped by the player, in a depot or on the line.":
        "Vozidla zastavená hráčem, v depu nebo na trati.",
    "Crashed": "Havarováno",
    "Wrecks still on the map.": "Vraky, které jsou ještě na mapě.",
    "Running": "V provozu",
    "Load now": "Vytížení teď",
    "Share of the total capacity that was loaded at the moment of the snapshot.":
        "Podíl celkové kapacity, který byl v okamžiku snímku naložen.",
    "Least life left": "Nejméně zbývající životnosti",
    "The 12 vehicles closest to the end of their design life. Below zero they are overdue for "
    "replacement.":
        "12 vozidel nejblíže konci životnosti. Pod nulou už měla být vyměněna.",
    "Years left": "Zbývá let",
    "Every vehicle, the one closest to replacement first. Load is the share of capacity in use at the "
    "moment of the snapshot.":
        "Všechna vozidla, první to, které je nejblíže výměně. Vytížení je podíl kapacity využitý "
        "v okamžiku snímku.",
    "Breakdowns": "Poruchy",
    "Load": "Vytížení",
    "State": "Stav",
    "Average reliability by type": "Průměrná spolehlivost podle typu",
    "Mean reliability of each vehicle type at every snapshot. A falling trend means the fleet is "
    "ageing or serviced too rarely.":
        "Průměrná spolehlivost každého typu vozidel v každém snímku. Klesající trend znamená, že "
        "vozový park stárne nebo je servisován příliš zřídka.",
    "Fleet value by type": "Hodnota vozidel podle typu",
    "What the vehicles are worth at every snapshot, stacked by type. Value falls as vehicles age and "
    "rises with purchases.":
        "Hodnota vozidel v každém snímku, skládaná podle typu. Hodnota klesá se stárnutím vozidel "
        "a roste s nákupy.",
    "Number of vehicles at every snapshot, stacked by type.":
        "Počet vozidel v každém snímku, skládaný podle typu.",

    # ---- Opportunities -----------------------------------------------------------------------
    "Where to build next: towns and industries that produce a lot and have little or none of it "
    "carried away. Counts cover the last twelve game months. Needs the savegame reader "
    "(OTTD_SAVE_DIR).":
        "Kde stavět příště: města a průmysl, které hodně produkují a málo nebo nic se z nich "
        "neodváží. Počty jsou za posledních dvanáct herních měsíců. " + SAVEGAME,
    "Towns served": "Obsluhovaná města",
    "Towns from which at least one passenger was carried in the last twelve months, of all towns.":
        "Města, ze kterých byl za posledních dvanáct měsíců odvezen alespoň jeden cestující, ze "
        "všech měst.",
    "Passengers carried": "Přepravení cestující",
    "Share of all passengers generated on the map that was carried, last twelve months.":
        "Podíl všech cestujících vzniklých na mapě, který byl přepraven, posledních dvanáct měsíců.",
    "Left behind in towns": "Neodvezeno z měst",
    "Passengers generated in towns you already serve that nobody carried, last twelve months.":
        "Cestující vzniklí ve městech, která už obsluhuješ, které nikdo neodvezl, posledních dvanáct "
        "měsíců.",
    "Industries served": "Obsluhovaný průmysl",
    "Producing industries from which some cargo was carried in the last twelve months, of all "
    "producing industries.":
        "Produkující průmysl, ze kterého byl za posledních dvanáct měsíců odvezen nějaký náklad, ze "
        "všeho produkujícího průmyslu.",
    "Industry cargo carried": "Přepravený náklad průmyslu",
    "Share of all cargo produced by industries on the map that was carried, last twelve months.":
        "Podíl veškerého nákladu vyrobeného průmyslem na mapě, který byl přepraven, posledních "
        "dvanáct měsíců.",
    "Left behind at industries": "Neodvezeno z průmyslu",
    "Cargo produced at industries you already serve that nobody carried, last twelve months.":
        "Náklad vyrobený v průmyslu, který už obsluhuješ, který nikdo neodvezl, posledních dvanáct "
        "měsíců.",
    "Largest untouched town": "Největší neobsluhované město",
    "The town that generates the most passengers and has none carried.":
        "Město, kde vzniká nejvíce cestujících a žádný není odvezen.",
    "Largest towns without service": "Největší města bez obsluhy",
    "Towns nobody carries passengers from, by passengers generated in the last twelve months.":
        "Města, ze kterých nikdo nevozí cestující, podle cestujících vzniklých za posledních dvanáct "
        "měsíců.",
    "Passengers per year": "Cestujících za rok",
    "Most passengers left behind": "Nejvíce neodvezených cestujících",
    "Towns you already serve, by passengers that were generated but not carried. More stops or more "
    "vehicles here pay off without new track.":
        "Města, která už obsluhuješ, podle cestujících, kteří vznikli, ale nebyli odvezeni. Více "
        "zastávek nebo vozidel se tu vyplatí bez nových kolejí.",
    "Left behind per year": "Neodvezeno za rok",
    "Towns": "Města",
    "Every town, largest first, with the passengers and mail it generated in the last twelve months "
    "and the share that was carried.":
        "Všechna města od největšího, s cestujícími a poštou vzniklými za posledních dvanáct měsíců "
        "a podílem, který byl přepraven.",
    "Passengers / year": "Cestující / rok",
    "Carried": "Přepraveno",
    "Share": "Podíl",
    "Left behind": "Neodvezeno",
    "Mail / year": "Pošta / rok",
    "Mail share": "Podíl pošty",
    "Largest industries without service": "Největší průmysl bez obsluhy",
    "Industries nobody carries anything from, by cargo produced in the last twelve months.":
        "Průmysl, ze kterého nikdo nic nevozí, podle nákladu vyrobeného za posledních dvanáct měsíců.",
    "Produced per year": "Vyrobeno za rok",
    "Most cargo left behind": "Nejvíce neodvezeného nákladu",
    "Industries you already serve, by cargo that was produced but not carried. A low share also "
    "holds back the station rating, and with it the production.":
        "Průmysl, který už obsluhuješ, podle nákladu, který byl vyroben, ale nebyl odvezen. Nízký "
        "podíl také sráží hodnocení stanice a s ním i produkci.",
    "Industries": "Průmysl",
    "Every industry that produced something in the last twelve months, largest first.":
        "Veškerý průmysl, který za posledních dvanáct měsíců něco vyrobil, od největšího.",
    "Industry": "Průmysl",
    "Produced / year": "Vyrobeno / rok",

    # ---- Cargo -------------------------------------------------------------------------------
    "One view per cargo type: what the map produces, how much of it is carried, what waits at "
    "stations, what the fleet can hold and what was delivered. Needs the savegame reader "
    "(OTTD_SAVE_DIR).":
        "Pohled podle druhu nákladu: co mapa produkuje, kolik se z toho přepraví, co čeká ve "
        "stanicích, kolik uveze vozový park a co bylo doručeno. " + SAVEGAME,
    "Delivered last quarter": "Doručeno za minulé čtvrtletí",
    "Units of all cargo delivered in the last finished quarter.":
        "Jednotky veškerého nákladu doručené v posledním dokončeném čtvrtletí.",
    "Cargo types delivered": "Doručené druhy nákladu",
    "Different cargo types delivered in the last finished quarter.":
        "Počet různých druhů nákladu doručených v posledním dokončeném čtvrtletí.",
    "Most delivered": "Nejvíce doručeno",
    "The cargo with the most units delivered in the last finished quarter.":
        "Náklad s nejvíce doručenými jednotkami v posledním dokončeném čtvrtletí.",
    "Waiting at stations": "Čeká ve stanicích",
    "Units of all cargo waiting at stations.": "Jednotky veškerého nákladu čekající ve stanicích.",
    "Fleet capacity": "Kapacita vozidel",
    "Total capacity of all vehicles.": "Celková kapacita všech vozidel.",
    "Produced on the map": "Vyrobeno na mapě",
    "Everything towns and industries produced in the last twelve months.":
        "Vše, co města a průmysl vyprodukovaly za posledních dvanáct měsíců.",
    "Share carried": "Přepravený podíl",
    "Share of the map's production that was carried away, last twelve months, all companies.":
        "Podíl produkce mapy, který byl odvezen, posledních dvanáct měsíců, všechny firmy.",
    "Share of the map's production that was carried away, last twelve months.":
        "Podíl produkce mapy, který byl odvezen, posledních dvanáct měsíců.",
    "Delivered per quarter": "Doručeno za čtvrtletí",
    "Units delivered in the last finished quarter at each snapshot, stacked by cargo.":
        "Jednotky doručené v posledním dokončeném čtvrtletí v každém snímku, skládané podle nákladu.",
    "Share of production carried": "Přepravený podíl produkce",
    "How much of what the whole map produced was carried away in the last twelve months, per cargo. "
    "A short bar is a market nobody has taken yet.":
        "Kolik z toho, co celá mapa vyprodukovala, bylo za posledních dvanáct měsíců odvezeno, podle "
        "nákladu. Krátký sloupec je trh, který ještě nikdo neobsadil.",
    "Fleet capacity by cargo": "Kapacita vozidel podle nákladu",
    "Capacity of all vehicles, by the cargo they are fitted for.":
        "Kapacita všech vozidel podle nákladu, pro který jsou upravena.",
    "Share of production carried over time": "Přepravený podíl produkce v čase",
    "Share of the map's production of each cargo that was carried, at each snapshot.":
        "Podíl produkce mapy u každého nákladu, který byl přepraven, v každém snímku.",
    "Per cargo: what the map produced and how much of it was carried in the last twelve months, what "
    "waits at stations now, what the fleet can hold and what was delivered in the last finished "
    "quarter.":
        "Podle nákladu: co mapa vyprodukovala a kolik z toho bylo přepraveno za posledních dvanáct "
        "měsíců, co teď čeká ve stanicích, kolik uveze vozový park a co bylo doručeno v posledním "
        "dokončeném čtvrtletí.",
    "Delivered / qtr": "Doručeno / čtvrtl.",

    # ---- Acceptance ----------------------------------------------------------------------------
    "Which town accepts which cargo, through its houses or through an industry that belongs to it, "
    "and how much was delivered there. Houses are read from the map in the savegame. Needs the "
    "savegame reader (OTTD_SAVE_DIR, and OTTD_NEWGRF_DIR when the game uses a house NewGRF).":
        "Které město přijímá který náklad, svými domy nebo průmyslem, který k němu patří, a kolik tam "
        "bylo doručeno. Domy se čtou z mapy v uložené hře. Vyžaduje čtení uložených her "
        "(OTTD_SAVE_DIR, a OTTD_NEWGRF_DIR, pokud hra používá NewGRF s domy).",
    "Houses": "Domy",
    "Towns accepting": "Přijímající města",
    "Towns that accept at least one of the selected cargoes. Counted are towns where a bus or lorry "
    "stop on the best spot gets at least 8/8 of the cargo from houses, and towns with an industry that "
    "takes it.":
        "Města, která přijímají alespoň jeden z vybraných nákladů. Počítají se města, kde autobusová "
        "zastávka nebo nákladová rampa na nejlepším místě dostane od domů alespoň 8/8 nákladu, "
        "a města s průmyslem, který ho bere.",
    "Industries accepting": "Přijímající průmysl",
    "Industries that take one of the selected cargoes.": "Průmysl, který bere některý z vybraných nákladů.",
    "People in these towns": "Obyvatel v těchto městech",
    "Population of the towns listed below.": "Populace měst uvedených níže.",
    "Delivered last month": "Doručeno minulý měsíc",
    "Units of the selected cargoes delivered to the listed towns and their industries in the last "
    "finished month, by all companies.":
        "Jednotky vybraných nákladů doručené do uvedených měst a jejich průmyslu v posledním "
        "dokončeném měsíci, všemi firmami.",
    "Already delivered to": "Už se doručuje do",
    "Listed towns that received one of the selected cargoes in the last twelve months.":
        "Uvedená města, která za posledních dvanáct měsíců dostala některý z vybraných nákladů.",
    "Largest without delivery": "Největší bez doručení",
    "The largest listed town that received none of the selected cargoes in the last twelve months.":
        "Největší uvedené město, které za posledních dvanáct měsíců nedostalo žádný z vybraných "
        "nákladů.",
    "Most delivered to": "Nejvíce doručeno do",
    "The listed town that received the most of the selected cargoes in the last twelve months.":
        "Uvedené město, které za posledních dvanáct měsíců dostalo nejvíce vybraných nákladů.",
    "What each town accepts": "Co které město přijímá",
    "Every town that accepts one of the selected cargoes, largest first, with a column per cargo. A "
    "number such as 14/8 is what the houses give a bus or lorry stop on the best spot of the town: 8/8 "
    "is the least a station needs, and the more there is, the less the exact spot matters. A name is "
    "an industry of the town that takes the cargo. Empty means not accepted.":
        "Všechna města, která přijímají některý z vybraných nákladů, od největšího, se sloupcem pro "
        "každý náklad. Číslo jako 14/8 je to, co domy dají autobusové zastávce nebo nákladové rampě "
        "na nejlepším místě města: 8/8 je minimum, které stanice potřebuje, a čím je číslo vyšší, tím "
        "méně záleží na přesném místě. Název je průmysl města, který náklad bere. Prázdné pole "
        "znamená, že město náklad nepřijímá.",
    "Towns accepting each cargo": "Města přijímající jednotlivé náklady",
    "Number of listed towns that accept each cargo through their houses, and through an industry.":
        "Počet uvedených měst, která přijímají daný náklad svými domy, a počet těch, která ho "
        "přijímají průmyslem.",
    "Deliveries": "Doručení",
    "Every accepting town and cargo with what was delivered there by all companies, most delivered "
    "first. A zero is a place that accepts the cargo and gets none.":
        "Každé přijímající město a náklad s tím, co tam všechny firmy doručily, od největšího "
        "doručení. Nula je místo, které náklad přijímá a žádný nedostává.",
    "Last month": "Minulý měsíc",
    "Last 12 months": "Posledních 12 měsíců",

    # ---- Company ---------------------------------------------------------------------------------
    "How the company develops from quarter to quarter: value, rating, cargo, cash and yearly result.":
        "Jak se firma vyvíjí od čtvrtletí ke čtvrtletí: hodnota, hodnocení, náklad, hotovost a roční "
        "výsledek.",
    "How the company develops from quarter to quarter: value, rating, cargo, cash and yearly result. "
    "With several companies selected, money and cargo are summed and each chart shows one line per "
    "company.":
        "Jak se firma vyvíjí od čtvrtletí ke čtvrtletí: hodnota, hodnocení, náklad, hotovost a roční "
        "výsledek. Při výběru více firem se peníze a náklad sčítají a každý graf má jednu čáru za "
        "firmu.",
    "Value growth": "Růst hodnoty",
    "Change of the company value between the last two finished quarters.":
        "Změna hodnoty firmy mezi posledními dvěma dokončenými čtvrtletími.",
    "Performance rating of the last finished quarter, 0 to 1000. The average if several companies are "
    "selected.":
        "Hodnocení výkonu za poslední dokončené čtvrtletí, 0 až 1000. Při výběru více firem průměr.",
    "Rating change": "Změna hodnocení",
    "Points gained or lost between the last two finished quarters.":
        "Body získané nebo ztracené mezi posledními dvěma dokončenými čtvrtletími.",
    "Cargo units delivered in the last finished quarter (the admin port caps a company at 65,535).":
        "Jednotky nákladu doručené v posledním dokončeném čtvrtletí (admin port hlásí za jednu firmu "
        "nejvýše 65 535).",
    "Cargo growth": "Růst nákladu",
    "Change of delivered cargo between the last two finished quarters.":
        "Změna doručeného nákladu mezi posledními dvěma dokončenými čtvrtletími.",
    "Net cash": "Čistá hotovost",
    "Money in the bank minus the loan.": "Peníze na účtu minus půjčka.",
    "Income minus expenses since 1 January of the current game year.":
        "Příjmy minus výdaje od 1. ledna aktuálního herního roku.",
    "Company value at the end of each finished quarter.":
        "Hodnota firmy na konci každého dokončeného čtvrtletí.",
    "Money in the bank minus the loan. Below zero the company lives on credit.":
        "Peníze na účtu minus půjčka. Pod nulou firma žije na dluh.",
    "Performance rating of each finished quarter, 0 to 1000.":
        "Hodnocení výkonu za každé dokončené čtvrtletí, 0 až 1000.",
    "Net result per year": "Roční čistý výsledek",
    "Revenue minus all spending of the last finished game year, at each savegame snapshot. Unlike "
    "vehicle profit this includes purchases, construction and loan interest. Needs the savegame "
    "reader.":
        "Příjmy minus všechny výdaje za poslední dokončený herní rok, v každém snímku uložené hry. Na "
        "rozdíl od zisku vozidel zahrnuje nákupy, výstavbu a úroky z půjčky. Vyžaduje čtení "
        "uložených her.",
    "Net result": "Čistý výsledek",
    "Cargo units delivered in each finished quarter (capped at 65,535 by the admin port).":
        "Jednotky nákladu doručené v každém dokončeném čtvrtletí (admin port hlásí nejvýše 65 535).",
    "Cargo delivered": "Doručený náklad",
    "Lowest local authority ratings": "Nejnižší hodnocení místní správy",
    "The ten towns that like the company least, on the game's scale from -1000 to 1000. At -200 or "
    "below (red) the local authority refuses new stations. Needs the savegame reader.":
        "Deset měst, která mají firmu nejméně ráda, na herní stupnici od -1000 do 1000. Při -200 "
        "a méně (červeně) místní správa odmítá nové stanice. Vyžaduje čtení uložených her.",

    # ---- Server ------------------------------------------------------------------------------------
    "The server itself: game clock and speed, who is online, how long people played, and the size of "
    "the savegame.":
        "Samotný server: herní čas a rychlost, kdo je online, jak dlouho se hrálo a velikost uložené "
        "hry.",
    "Online now": "Online teď",
    "Play time": "Doba hraní",
    "Time with at least one client connected, within the selected time range.":
        "Doba, kdy byl připojen alespoň jeden klient, ve zvoleném časovém období.",
    "Game time passed": "Uplynulý herní čas",
    "In-game years that passed within the selected time range.":
        "Herní roky, které uplynuly ve zvoleném časovém období.",
    "Bridge data age": "Stáří dat z bridge",
    "Time since the bridge last heard from the admin port. A growing value means the bridge or the "
    "game server is down.":
        "Doba od poslední zprávy z admin portu. Rostoucí hodnota znamená, že neběží bridge nebo herní "
        "server.",
    "Savegame size": "Velikost uložené hry",
    "Size of the newest savegame on disk.": "Velikost nejnovější uložené hry na disku.",
    "Players and spectators": "Hráči a diváci",
    "Connected clients: those in a company and those only watching.":
        "Připojení klienti: ti, kteří hrají za firmu, a ti, kteří se jen dívají.",
    "Playing": "Hrají",
    "Watching": "Dívají se",
    "In-game days per real minute. About 27 at normal speed, 0 while paused, lower when the server "
    "cannot keep up.":
        "Herní dny za skutečnou minutu. Asi 27 při běžné rychlosti, 0 při pozastavení, méně, když "
        "server nestíhá.",
    "Days per minute": "Dní za minutu",
    "Game year": "Herní rok",
    "The in-game date over real time. Flat stretches are pauses.":
        "Herní datum ve skutečném čase. Rovné úseky jsou pozastavení.",
    "Year": "Rok",
    "Players per company": "Hráči podle firem",
    "Connected clients playing as each company.": "Připojení klienti hrající za jednotlivé firmy.",
    "Vehicles, lines and stations": "Vozidla, linky a stanice",
    "What the savegame holds at each snapshot.": "Co uložená hra obsahuje v každém snímku.",
    "Size of each savegame the bridge read. It grows with the network.":
        "Velikost každé uložené hry, kterou bridge přečetl. Roste s dopravní sítí.",
    "Size": "Velikost",
    "Time to read a savegame": "Doba čtení uložené hry",
    "How long the bridge needed to decompress and read each savegame.":
        "Jak dlouho bridge potřeboval na rozbalení a přečtení každé uložené hry.",
    "Read time": "Doba čtení",

    # Map
    "OpenTTD Map": "OpenTTD Mapa",
    "Where on the map the problems are: full and badly rated stations, towns and industries nobody "
    "carries anything from, and vehicles that lose money, break down or are worn out. Shows the newest "
    "savegame. Needs the savegame reader with a map directory (OTTD_SAVE_DIR and OTTD_MAP_DIR).":
        "Kde na mapě jsou problémy: plné a špatně hodnocené stanice, města a průmysl, odkud nikdo nic "
        "nevozí, a vozidla, která prodělávají, mají poruchu nebo dosluhují. Ukazuje nejnovější uloženou "
        "hru. Vyžaduje čtení uložených her se složkou pro mapu (OTTD_SAVE_DIR a OTTD_MAP_DIR).",
    "Layers": "Vrstvy",
    "Waiting heat map": "Heat mapa čekání",
    "Traffic heat map": "Heat mapa provozu",
    "Towns by": "Města podle",
    "Passengers": "Cestující",
    "Mail": "Pošta",
    "Vehicles by": "Vozidla podle",
    "Life left": "Zbývající životnost",
    "Map version": "Verze mapy",
    "Game map": "Herní mapa",
    "Map": "Mapa",
    "The game map as the newest savegame has it, with the layers chosen above. Circles are stations: "
    "the larger, the more is waiting; the colour is the worst rating. Squares are towns and triangles "
    "industries: the larger, the more they produce; red ones have nothing carried away, amber ones "
    "less than half. Stars are vehicles, coloured by what Vehicles by says. Lines are the routes: along "
    "the rails and roads from each stop of a line to the next, straight for ships and aircraft. Red "
    "ones lost money last year, amber ones have a losing vehicle or are too new to judge. The heat "
    "maps show where cargo piles up and where vehicles crowd. Point at anything for its numbers, at "
    "the dot on a route for the line; scroll to zoom.":
        "Herní mapa podle nejnovější uložené hry s vrstvami zvolenými nahoře. Kolečka jsou stanice: čím "
        "větší, tím víc toho čeká; barva je nejhorší hodnocení. Čtverce jsou města a trojúhelníky "
        "průmysl: čím větší, tím víc produkují; z červených se neodváží nic, z oranžových méně než "
        "polovina. Hvězdičky jsou vozidla, obarvená podle volby Vozidla podle. Čáry jsou trasy: po "
        "kolejích a silnicích od každé zastávky linky k další, u lodí a letadel rovně. Červené loni "
        "prodělaly, oranžové mají prodělávající vozidlo nebo jsou na hodnocení příliš nové. Heat mapy "
        "ukazují, kde se hromadí náklad a kde se tlačí vozidla. Najetím na cokoli zobrazíš čísla, u "
        "linky na tečku na trase; kolečkem myši přiblížíš.",
    "Line routes": "Trasy linek",
    "From": "Odkud",
    "To": "Kam",
    "Stations whose worst rating for the selected cargo is below 38 %, which the game calls poor or "
    "worse.":
        "Stanice, jejichž nejhorší hodnocení pro vybraný náklad je pod 38 %, což hra označuje jako slabé "
        "nebo horší.",
    "Towns without service": "Města bez obsluhy",
    "Towns that generated the cargo chosen under Towns by in the last twelve months and had none of it "
    "carried.":
        "Města, která za posledních dvanáct měsíců vytvořila náklad zvolený v Města podle a nic z něj "
        "nebylo odvezeno.",
    "Industries without service": "Průmysl bez obsluhy",
    "Industries that produced the selected cargo in the last twelve months and had none of it carried.":
        "Průmysl, který za posledních dvanáct měsíců vyrobil vybraný náklad a nic z něj nebylo odvezeno.",
    "Vehicles losing money": "Prodělávající vozidla",
    "Vehicles at least two years old that made a loss in the last finished game year.":
        "Vozidla stará aspoň dva roky, která byla v posledním dokončeném herním roce ve ztrátě.",
    "Broken down now": "Právě v poruše",
    "Vehicles standing still with a breakdown at the moment of the snapshot.":
        "Vozidla, která v okamžiku snímku stála kvůli poruše.",
    "Broken down": "Porucha",
    "Now": "Teď",
    "Generated per year": "Vytvořeno za rok",
    "Needs attention": "Vyžaduje pozornost",
    "Worth watching": "Ke sledování",
    "Fine": "V pořádku",
    "Show details": "Zobrazit podrobnosti",
    "Stations to look at": "Stanice k řešení",
    "The selected stations, fullest first, with their worst rating for the selected cargo. Click a "
    "name for the station's details.":
        "Vybrané stanice od nejplnější, s nejhorším hodnocením pro vybraný náklad. Kliknutím na název "
        "zobrazíš podrobnosti stanice.",
    "Nothing carried away": "Nic se neodváží",
    "Towns and industries that produced something in the last twelve months and had none of it "
    "carried, largest first. Towns count the cargo chosen under Towns by.":
        "Města a průmysl, které za posledních dvanáct měsíců něco vyprodukovaly a nic z toho nebylo "
        "odvezeno, od největších. U měst se počítá náklad zvolený v Města podle.",
    "Place": "Místo",
    "Per year": "Za rok",
    "Vehicles to look at": "Vozidla k řešení",
    "Vehicles that need attention or are worth watching by what Vehicles by says: a loss last year, "
    "low reliability or little life left.":
        "Vozidla, která podle volby Vozidla podle vyžadují pozornost nebo stojí za sledování: loňská "
        "ztráta, nízká spolehlivost nebo málo zbývající životnosti.",
}
