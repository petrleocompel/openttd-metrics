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
    "Trams": "Tramvaje",
    "Train station": "Nádraží",
    "Lorry station": "Nákladová rampa",
    "Bus stop": "Autobusová zastávka",
    "Tram stop": "Tramvajová zastávka",
    "Airport": "Letiště",
    "Harbour": "Přístav",
    "Train stations": "Nádraží",
    "Lorry stations": "Nákladové rampy",
    "Bus stops": "Autobusové zastávky",
    "Tram stops": "Tramvajové zastávky",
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
    "Vehicles of the selected companies, stacked by type. The game counts a tram as a bus or a lorry; "
    "which are trams comes from the newest savegame.":
        "Vozidla vybraných firem, skládaná podle typu. Hra počítá tramvaj jako autobus nebo nákladní auto; "
        "které z nich jsou tramvaje, říká nejnovější uložená hra.",
    "Vehicles, stacked by type. The game counts a tram as a bus or a lorry; which are trams comes from "
    "the newest savegame.":
        "Vozidla, skládaná podle typu. Hra počítá tramvaj jako autobus nebo nákladní auto; které z nich "
        "jsou tramvaje, říká nejnovější uložená hra.",
    "Stations by type": "Stanice podle typu",
    "Stations of the selected companies, stacked by facility. A station with several facilities counts "
    "once for each. A stop on tram track alone is a tram stop.":
        "Stanice vybraných firem, skládané podle částí. Stanice s více částmi se počítá za každou "
        "z nich. Zastávka jen na tramvajových kolejích je tramvajová zastávka.",
    "Stations, stacked by facility. A station with several facilities counts once for each. A stop on "
    "tram track alone is a tram stop.":
        "Stanice, skládané podle částí. Stanice s více částmi se počítá za každou z nich. Zastávka jen "
        "na tramvajových kolejích je tramvajová zastávka.",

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
    # ---- Shared by the newer dashboards ------------------------------------------
    "Dashboards": "Dashboardy",
    "suffix: d": "suffix: d",
    "suffix: mo": "suffix: měs.",
    "suffix: tiles": "suffix: polí",
    "suffix:×": "suffix:×",
    "In use": "Využito",
    "Capacity in use": "Využití kapacity",
    "Lowest rating": "Nejnižší hodnocení",
    "Stops": "Zastávky",
    "Change": "Změna",
    "Then": "Tehdy",
    "Status": "Stav",
    "Gone": "Zaniklo",
    "New": "Nové",
    "Yes": "Ano",
    "No": "Ne",

    # ---- Capacity ----------------------------------------------------------------
    "OpenTTD Capacity": "OpenTTD Kapacita linek",
    "Where a line needs more vehicles and where it has more than it fills. Every line is set against "
    "what waits at its stops: the cargo it carries, how the stops are rated for it and how full its "
    "vehicles were when the game was saved. Needs the savegame reader with a map (OTTD_SAVE_DIR and "
    "OTTD_MAP_DIR), as the stops of a line come with its route.":
        "Kde linka potřebuje víc vozidel a kde jich má víc, než naplní. Každá linka se porovná s tím, co "
        "čeká na jejích zastávkách: náklad, který vozí, jak jsou pro něj zastávky hodnoceny a jak plná "
        "byla její vozidla v okamžiku uložení hry. Vyžaduje čtení uložených her s mapou (OTTD_SAVE_DIR a "
        "OTTD_MAP_DIR), protože zastávky linky se zjišťují spolu s její trasou.",
    "Far behind": "Výrazně nestíhá",
    "More vehicles": "Chce víc vozidel",
    "Could spare some": "Lze ubrat",
    "Lines and cargoes": "Linky a náklady",
    "Lines with vehicles that carry something, counted once for every cargo they carry.":
        "Linky s vozidly, která něco vozí, započítané jednou za každý náklad, který vozí.",
    "Lines with 5 or more loads of their whole fleet waiting at their stops.":
        "Linky, na jejichž zastávkách čeká aspoň pětinásobek toho, co uvezou všechna jejich vozidla dohromady.",
    "Too few vehicles": "Málo vozidel",
    "Lines with at least a whole fleet's load waiting at their stops, or with a stop rated below 38 % "
    "for their cargo.":
        "Linky, na jejichž zastávkách čeká aspoň tolik, kolik uvezou všechna jejich vozidla dohromady, "
        "nebo se zastávkou hodnocenou pro jejich náklad pod 38 %.",
    "Lines with several vehicles, less than 10 % of a fleet's load waiting, every stop rated 62 % or "
    "better and vehicles less than 30 % full when the game was saved.":
        "Linky s více vozidly, kde čeká méně než 10 % toho, co vozidla uvezou, každá zastávka je "
        "hodnocena aspoň 62 % a vozidla byla v okamžiku uložení hry plná z méně než 30 %.",
    "Share of that capacity that was loaded when the game was saved. Vehicles that carry cargo one "
    "way and return empty cannot get much above half.":
        "Podíl této kapacity, který byl v okamžiku uložení hry naložen. Vozidla, která vozí náklad jedním "
        "směrem a vracejí se prázdná, se nedostanou o moc výš než na polovinu.",
    "Furthest behind": "Nejvíc nestíhá",
    "The line with the most cargo waiting at its stops for what its vehicles hold.":
        "Linka, na jejíchž zastávkách čeká nejvíc nákladu v poměru k tomu, co její vozidla uvezou.",
    "Emptiest": "Nejprázdnější",
    "The line with several vehicles that were the emptiest when the game was saved.":
        "Linka s více vozidly, která byla v okamžiku uložení hry nejprázdnější.",
    "Most waiting for what the line holds": "Nejvíc čeká v poměru ke kapacitě linky",
    "Fleet loads waiting": "Čeká (násobek kapacity)",
    "The 12 lines with the most cargo at their stops, counted in loads of all their vehicles "
    "together: at 2 the whole fleet would have to load twice to clear what waits now.":
        "12 linek s nejvíce nákladem na zastávkách, počítáno v násobcích toho, co uvezou všechna jejich "
        "vozidla dohromady: při hodnotě 2 by všechna vozidla musela naložit dvakrát, aby odvezla, co teď čeká.",
    "Lines and what waits for them": "Linky a co na ně čeká",
    "Every line and cargo, the ones that need vehicles first. Waiting adds up the line's cargo at "
    "all its stops; a pile at a stop several lines call at is split between them by what their "
    "vehicles hold. Fleet loads is that pile in loads of all the line's vehicles together, and "
    "Lowest rating the worst among its stops.":
        "Každá linka a náklad, nejdřív ty, které potřebují vozidla. Čeká sčítá náklad linky na všech "
        "jejích zastávkách; hromada na zastávce, kam jezdí víc linek, se mezi ně dělí podle toho, kolik "
        "jejich vozidla uvezou. Násobek kapacity je tato hromada v násobcích toho, co uvezou všechna "
        "vozidla linky dohromady, a Nejnižší hodnocení je nejhorší z jejích zastávek.",
    "Fleet loads": "Násobek kapacity",
    "Verdict": "Verdikt",
    "Emptiest vehicles": "Nejprázdnější vozidla",
    "The 12 lines with several vehicles whose vehicles were the emptiest when the game was saved. "
    "One snapshot can catch a line at a bad moment: look at it again after the next save.":
        "12 linek s více vozidly, jejichž vozidla byla v okamžiku uložení hry nejprázdnější. Jeden snímek "
        "může linku zachytit v nevhodné chvíli: podívej se znovu po dalším uložení.",
    "Stops of these lines": "Zastávky těchto linek",
    "What waits at each stop of each line, of the cargo the line carries, the largest piles first. "
    "For this line is the part of the pile that falls to the line when other lines call there too.":
        "Co čeká na každé zastávce každé linky z nákladu, který linka vozí, od největších hromad. "
        "Pro tuto linku je část hromady, která na linku připadá, když tam jezdí i jiné linky.",
    "For this line": "Pro tuto linku",
    "Share of the capacity of the selected lines that was loaded at each snapshot, by vehicle type.":
        "Podíl kapacity vybraných linek, který byl v každém snímku naložen, podle typu vozidla.",

    # ---- Line --------------------------------------------------------------------
    "OpenTTD Line": "OpenTTD Detail linky",
    "One line in detail: what it earns, how full its vehicles are, where it goes and what waits at its "
    "stops. Choose the line above, or click a line on another dashboard. Needs the savegame reader "
    "with a map (OTTD_SAVE_DIR and OTTD_MAP_DIR) for the route and the stops.":
        "Jedna linka podrobně: kolik vydělává, jak plná jsou její vozidla, kudy jede a co čeká na jejích "
        "zastávkách. Linku vyber nahoře, nebo klikni na linku na jiném dashboardu. Pro trasu a zastávky "
        "vyžaduje čtení uložených her s mapou (OTTD_SAVE_DIR a OTTD_MAP_DIR).",
    "Carries": "Vozí",
    "What kind of vehicles the line has and what they carry.": "Jaká vozidla linka má a co vozí.",
    "Vehicles on the line.": "Vozidla na lince.",
    "Profit of its vehicles in the last finished game year: income minus running costs.":
        "Zisk jejích vozidel v posledním dokončeném herním roce: příjmy minus provozní náklady.",
    "Profit of its vehicles in the running game year. It restarts every 1 January.":
        "Zisk jejích vozidel v běžícím herním roce. Každého 1. ledna začíná znovu od nuly.",
    "Last year's profit divided by the number of vehicles.": "Loňský zisk dělený počtem vozidel.",
    "Share of the capacity of its vehicles that was loaded when the game was saved.":
        "Podíl kapacity jejích vozidel, který byl v okamžiku uložení hry naložen.",
    "Different stations in the orders of its vehicles.": "Různé stanice v příkazech jejích vozidel.",
    "Profit": "Zisk",
    "Last finished year": "Poslední dokončený rok",
    "Running year": "Běžící rok",
    "Profit of the line at each snapshot. The last finished year changes once a game year; the running "
    "year climbs from 1 January and starts again.":
        "Zisk linky v každém snímku. Poslední dokončený rok se mění jednou za herní rok; běžící rok roste "
        "od 1. ledna a pak začíná znovu.",
    "Where the line goes, along the rails and roads, or straight for ships and aircraft. Circles are "
    "its stops: the larger, the more is waiting there; the colour is the worst rating. Stars are its "
    "vehicles: red ones lost money last year. Point at anything for its numbers.":
        "Kudy linka jede, po kolejích a silnicích, u lodí a letadel přímou čarou. Kolečka jsou její "
        "zastávky: čím větší, tím víc tam čeká; barva je nejhorší hodnocení. Hvězdičky jsou její vozidla: "
        "červená loni prodělala. Najetím na cokoli zobrazíš čísla.",
    "The vehicles of the line, the one that earned the least first. A vehicle younger than two years "
    "has not had a full year to earn anything yet.":
        "Vozidla linky od toho, které vydělalo nejméně. Vozidlo mladší než dva roky ještě nemělo celý rok "
        "na to, aby něco vydělalo.",
    "Share of the capacity of its vehicles that was loaded at each snapshot. One snapshot can catch the "
    "line at a bad moment; the run of them shows how full it travels.":
        "Podíl kapacity jejích vozidel, který byl v každém snímku naložen. Jeden snímek může linku zachytit "
        "v nevhodné chvíli; jejich řada ukáže, jak plná jezdí.",
    "Waiting at its stops": "Čeká na jejích zastávkách",
    "What waits at each of its stops at each snapshot, of the cargo the line carries. A pile that "
    "keeps growing needs more or bigger vehicles.":
        "Co čeká na každé její zastávce v každém snímku z nákladu, který linka vozí. Hromada, která stále "
        "roste, potřebuje víc vozidel nebo větší.",
    "What waits at each stop, of the cargo the line carries, and how the stop is rated for it. For "
    "this line is the part of the pile that falls to the line when other lines call there too.":
        "Co čeká na každé zastávce z nákladu, který linka vozí, a jak je pro něj zastávka hodnocena. "
        "Pro tuto linku je část hromady, která na linku připadá, když tam jezdí i jiné linky.",

    # ---- Station -----------------------------------------------------------------
    "OpenTTD Station": "OpenTTD Detail stanice",
    "One station in detail: what waits there, how it is rated for each cargo and which lines call "
    "there. Choose the station above, or click a station on another dashboard. Needs the savegame "
    "reader (OTTD_SAVE_DIR), with a map (OTTD_MAP_DIR) for the lines and the map.":
        "Jedna stanice podrobně: co tam čeká, jak je hodnocena pro každý náklad a které linky tam jezdí. "
        "Stanici vyber nahoře, nebo klikni na stanici na jiném dashboardu. Vyžaduje čtení uložených her "
        "(OTTD_SAVE_DIR), pro linky a mapu i s mapou (OTTD_MAP_DIR).",
    "Consists of": "Skládá se z",
    "What the station has: a train station, a lorry station, a bus stop, an airport, a harbour.":
        "Co stanice má: nádraží, nákladovou rampu, autobusovou zastávku, letiště, přístav.",
    "The town the station belongs to.": "Město, ke kterému stanice patří.",
    "Units of all cargo waiting at the station.": "Jednotky veškerého nákladu čekajícího ve stanici.",
    "Cargo types": "Druhy nákladu",
    "Cargoes the station has a rating for: the ones a vehicle has loaded here.":
        "Náklady, pro které má stanice hodnocení: ty, které tu už nějaké vozidlo naložilo.",
    "The worst of its ratings. The share of produced cargo a station receives grows with its rating.":
        "Nejhorší z jejích hodnocení. Podíl vyrobeného nákladu, který stanice dostane, roste s hodnocením.",
    "Without pickup": "Bez naložení",
    "Days since a vehicle last loaded the cargo that has waited the longest.":
        "Dny od chvíle, kdy vozidlo naposledy naložilo náklad, který čeká nejdéle.",
    "Lines calling": "Linek zastavuje",
    "Lines that have the station in their orders.": "Linky, které mají stanici ve svých příkazech.",
    "What waits at the station at each snapshot, stacked by cargo. A pile that keeps growing needs "
    "more or bigger vehicles.":
        "Co čeká ve stanici v každém snímku, skládané podle nákladu. Hromada, která stále roste, "
        "potřebuje víc vozidel nebo větší.",
    "Rating by cargo": "Hodnocení podle nákladu",
    "How the station is rated for each cargo at each snapshot. Ratings fall when vehicles come "
    "rarely, load slowly or are old, and below 50 % the station receives less of what is produced.":
        "Jak je stanice hodnocena pro každý náklad v každém snímku. Hodnocení klesá, když vozidla jezdí "
        "zřídka, nakládají pomalu nebo jsou stará, a pod 50 % dostává stanice méně z toho, co se vyrobí.",
    "Cargo now": "Náklad teď",
    "Every cargo the station handles: how much waits, how the station is rated for it and how long "
    "ago a vehicle last loaded it.":
        "Každý náklad, který stanice odbavuje: kolik čeká, jak je pro něj stanice hodnocena a před jakou "
        "dobou ho vozidlo naposledy naložilo.",
    "Lines that call here": "Linky, které tu zastavují",
    "The lines that have the station in their orders, the one that earned the least first, and "
    "where their vehicles go from here. Click a line for its details.":
        "Linky, které mají stanici ve svých příkazech, od té, která vydělala nejméně, a kam jejich "
        "vozidla odtud jedou. Kliknutím na linku zobrazíš její podrobnosti.",
    "Next stops": "Další zastávky",
    "Where its lines go": "Kam jedou její linky",
    "The routes of the lines that call at the station, and the station itself as a circle: the larger, "
    "the more is waiting there; the colour is its worst rating. Red routes lost money last year. "
    "Point at the dot on a route for the line.":
        "Trasy linek, které ve stanici zastavují, a stanice sama jako kolečko: čím větší, tím víc tam "
        "čeká; barva je její nejhorší hodnocení. Červené trasy loni prodělaly. Najetím na tečku na trase "
        "zobrazíš linku.",
    "Days since the last pickup": "Dní od posledního naložení",
    "How long ago a vehicle last loaded each cargo. The longer, the lower the rating.":
        "Před jakou dobou vozidlo naposledy naložilo každý náklad. Čím déle, tím nižší hodnocení.",

    # ---- Changes -----------------------------------------------------------------
    "OpenTTD Changes": "OpenTTD Co se změnilo",
    "What changed: the newest savegame against one from a number of game years ago. Which lines earn "
    "less than they did, where ratings fell and piles grew, which industries produce more or less or "
    "are gone, and which towns grew. If the history does not reach that far back, the oldest savegame "
    "there is stands in. Needs the savegame reader (OTTD_SAVE_DIR).":
        "Co se změnilo: nejnovější uložená hra proti té z doby před několika herními lety. Které linky "
        "vydělávají méně než dřív, kde kleslo hodnocení a narostly hromady, který průmysl vyrábí víc, "
        "méně nebo zanikl a která města vyrostla. Když historie tak daleko nesahá, použije se nejstarší "
        "uložená hra, která je k dispozici. Vyžaduje čtení uložených her (OTTD_SAVE_DIR).",
    "Compare with": "Porovnat s",
    "1 year ago": "před 1 rokem",
    "2 years ago": "před 2 lety",
    "5 years ago": "před 5 lety",
    "10 years ago": "před 10 lety",
    "Compared over": "Porovnáno za",
    "Game time between the two savegames that are compared. It is at least what Compare with "
    "says, unless the history is shorter than that.":
        "Herní čas mezi dvěma porovnávanými uloženými hrami. Je aspoň takový, jaký říká Porovnat s, "
        "pokud není historie kratší.",
    "Line profit": "Zisk linek",
    "How the profit of all lines in the last finished year changed between the two savegames.":
        "Jak se mezi oběma uloženými hrami změnil zisk všech linek za poslední dokončený rok.",
    "Turned to loss": "Nově ve ztrátě",
    "Lines that made a profit then and make a loss now.": "Linky, které tehdy vydělávaly a teď prodělávají.",
    "How the number of vehicles changed.": "Jak se změnil počet vozidel.",
    "Ratings that fell": "Kleslá hodnocení",
    "Station cargoes rated at least 10 points lower than then.":
        "Náklady ve stanicích hodnocené aspoň o 10 bodů hůř než tehdy.",
    "Industries gone": "Zaniklý průmysl",
    "Industries that produced something then and nothing in the last twelve months now: they "
    "closed, or stand idle.":
        "Průmysl, který tehdy něco vyráběl a teď za posledních dvanáct měsíců nic: zavřel, nebo stojí.",
    "How the population of all towns together changed.": "Jak se změnila populace všech měst dohromady.",
    "Largest profit drops": "Největší propady zisku",
    "The 12 lines whose profit of the last finished year fell the most between the two savegames.":
        "12 linek, jejichž zisk za poslední dokončený rok mezi oběma uloženými hrami klesl nejvíc.",
    "Largest profit gains": "Největší nárůsty zisku",
    "The 12 lines whose profit of the last finished year rose the most between the two savegames.":
        "12 linek, jejichž zisk za poslední dokončený rok mezi oběma uloženými hrami vzrostl nejvíc.",
    "Lines then and now": "Linky tehdy a teď",
    "Every line in either savegame, the one that lost the most profit first. A line that was renamed "
    "shows as one that is gone and one that is new.":
        "Každá linka z jedné či druhé uložené hry, od té, která na zisku ztratila nejvíc. Přejmenovaná "
        "linka se ukáže jako jedna zaniklá a jedna nová.",
    "Veh. then": "Voz. tehdy",
    "Veh. now": "Voz. teď",
    "Profit then": "Zisk tehdy",
    "Profit now": "Zisk teď",
    "Ratings that fell most": "Hodnocení, která klesla nejvíc",
    "The 12 station cargoes whose rating fell the most, in percentage points.":
        "12 nákladů ve stanicích, jejichž hodnocení kleslo nejvíc, v procentních bodech.",
    "Piles that grew most": "Hromady, které narostly nejvíc",
    "More waiting": "Čeká navíc",
    "The 12 station cargoes of which the most more waits now than then.":
        "12 nákladů ve stanicích, kterých teď čeká oproti tehdejšku nejvíc navíc.",
    "Industries that changed": "Průmysl, který se změnil",
    "Industries whose production over twelve months changed by a quarter or more, and those that "
    "are gone (closed, or idle for a year) or new. The largest drop first.":
        "Průmysl, jehož výroba za dvanáct měsíců se změnila o čtvrtinu a víc, a ten, který zanikl "
        "(zavřel, nebo rok stojí) nebo je nový. Od největšího propadu.",
    "Every town with its population now and how it changed, the one that grew the most first.":
        "Každé město se současnou populací a její změnou, od toho, které vyrostlo nejvíc.",

    # ---- Towns and Industries ----------------------------------------------------
    "OpenTTD Towns and Industries": "OpenTTD Města a průmysl",
    "How the towns and industries of the map develop over the selected time range: which towns grow, "
    "what the industries produce and how that changes. Changes are counted from the first savegame "
    "in the time range to the newest. Needs the savegame reader (OTTD_SAVE_DIR).":
        "Jak se města a průmysl na mapě vyvíjejí ve zvoleném časovém období: která města rostou, co "
        "průmysl vyrábí a jak se to mění. Změny se počítají od první uložené hry v časovém období po "
        "nejnovější. Vyžaduje čtení uložených her (OTTD_SAVE_DIR).",
    "People living in the selected towns.": "Lidé žijící ve vybraných městech.",
    "Population growth": "Růst populace",
    "How the population of the selected towns changed over the time range.":
        "Jak se za časové období změnila populace vybraných měst.",
    "Towns growing": "Rostoucí města",
    "Selected towns with more people now than at the start of the time range, of all selected towns.":
        "Vybraná města, která mají teď víc lidí než na začátku časového období, ze všech vybraných měst.",
    "Fastest growing": "Roste nejrychleji",
    "The selected town that gained the most people over the time range.":
        "Vybrané město, kterému za časové období přibylo nejvíc lidí.",
    "What the selected industries produced in the last twelve months.":
        "Co vybraný průmysl vyrobil za posledních dvanáct měsíců.",
    "Production change": "Změna výroby",
    "How the yearly production of the selected industries changed over the time range.":
        "Jak se za časové období změnila roční výroba vybraného průmyslu.",
    "Industries producing": "Vyrábějící průmysl",
    "Selected industries that produced something in the last twelve months.":
        "Vybraný průmysl, který za posledních dvanáct měsíců něco vyrobil.",
    "Population of the six largest towns": "Populace šesti největších měst",
    "People in the six largest of the selected towns at each snapshot. A town grows faster when more "
    "of its stations are served, and a city twice as fast as a town.":
        "Lidé v šesti největších z vybraných měst v každém snímku. Město roste rychleji, když je "
        "obsluhováno víc jeho stanic, a velkoměsto dvakrát rychleji než město.",
    "Towns that grew most": "Města, která vyrostla nejvíc",
    "New inhabitants": "Noví obyvatelé",
    "The 12 selected towns that gained the most people over the time range.":
        "12 vybraných měst, kterým za časové období přibylo nejvíc lidí.",
    "Every selected town, largest first, with the people it gained or lost over the time range.":
        "Všechna vybraná města od největšího, s lidmi, kteří jim za časové období přibyli nebo ubyli.",
    "Growth": "Růst",
    "Production by cargo": "Výroba podle nákladu",
    "What the selected industries produced in the twelve months before each snapshot, stacked by cargo.":
        "Co vybraný průmysl vyrobil za dvanáct měsíců před každým snímkem, skládané podle nákladu.",
    "Largest changes in production": "Největší změny výroby",
    "Change per year": "Změna za rok",
    "The selected industries whose yearly production changed the most over the time range, the six "
    "largest drops and the six largest gains.":
        "Vybraný průmysl, jehož roční výroba se za časové období změnila nejvíc: šest největších propadů "
        "a šest největších nárůstů.",
    "Every selected industry that produced something in the last twelve months, largest first, with "
    "how its yearly production changed over the time range.":
        "Veškerý vybraný průmysl, který za posledních dvanáct měsíců něco vyrobil, od největšího, s tím, "
        "jak se jeho roční výroba za časové období změnila.",

    # ---- Subsidies ---------------------------------------------------------------
    "OpenTTD Subsidies": "OpenTTD Dotace",
    "The subsidies of the game: what is on offer and for how long, whether there are stations at both "
    "ends already, and what has been awarded. A subsidy goes to the first company that carries the "
    "cargo from the one place to the other, and its deliveries between the two then pay more for as "
    "long as the subsidy runs. Needs the savegame reader (OTTD_SAVE_DIR), with a map (OTTD_MAP_DIR) "
    "for the map and the distances.":
        "Dotace ve hře: co je v nabídce a jak dlouho, jestli už na obou koncích stojí stanice a co bylo "
        "přiděleno. Dotaci získá první firma, která náklad z jednoho místa do druhého doveze, a její "
        "dodávky mezi těmito místy pak vynášejí víc po celou dobu trvání dotace. Vyžaduje čtení uložených "
        "her (OTTD_SAVE_DIR), pro mapu a vzdálenosti i s mapou (OTTD_MAP_DIR).",
    "Offered": "Nabízené",
    "Awarded": "Přidělené",
    "Subsidies nobody has won yet. The first company to carry the cargo between the two places wins.":
        "Dotace, které ještě nikdo nezískal. Získá je první firma, která náklad mezi oběma místy doveze.",
    "Subsidies that have been won and still run.": "Dotace, které někdo získal a které ještě běží.",
    "Lapsing soon": "Brzy propadnou",
    "Offers that are withdrawn within two months if nobody wins them.":
        "Nabídky, které do dvou měsíců zaniknou, pokud je nikdo nezíská.",
    "Shortest offer": "Nejkratší nabídka",
    "Tiles between the two places of the offer that is the shortest way, east-west plus north-south.":
        "Počet polí mezi oběma místy nabídky s nejkratší trasou, východ–západ plus sever–jih.",
    "Both ends served": "S oběma stanicemi",
    "Offers between two places that both have a station in their town already: a line between "
    "those stations may be all it takes.":
        "Nabídky mezi dvěma místy, která už obě mají ve svém městě stanici: možná stačí jen linka mezi "
        "těmito stanicemi.",
    "Awards end in": "Přidělené končí za",
    "Months until the first of the awarded subsidies ends.":
        "Měsíce do konce té z přidělených dotací, která skončí první.",
    "Pays": "Vynáší",
    "How many times the usual payment a delivery under a subsidy earns. It is a setting of the game.":
        "Kolikanásobek běžné platby vynese dodávka s dotací. Je to nastavení hry.",
    "Offers": "Nabídky",
    "What is on offer, the one that lapses first at the top. Stations at origin and at destination count "
    "the stations in the town at that end, or in the town an industry belongs to: with stations at "
    "both ends the subsidy may only need a line between them. Click a place for what it produces.":
        "Co je v nabídce, nahoře ta, která propadne první. Stanic na začátku a Stanic v cíli počítají "
        "stanice ve městě na daném konci, nebo ve městě, ke kterému průmysl patří: se stanicemi na obou "
        "koncích může dotaci stačit jen linka mezi nimi. Kliknutím na místo zobrazíš, co produkuje.",
    "Distance": "Vzdálenost",
    "Months left": "Zbývá měsíců",
    "Stations at origin": "Stanic na začátku",
    "Stations at destination": "Stanic v cíli",
    "Subsidies on the map": "Dotace na mapě",
    "A line from where each subsidy starts to where it ends: blue while it is on offer, green once "
    "awarded. Circles are the stations: the larger, the more is waiting there; the colour is the "
    "worst rating. Point at the dot in the middle of a line for the subsidy.":
        "Čára od začátku každé dotace k jejímu cíli: modrá, dokud je v nabídce, zelená po přidělení. "
        "Kolečka jsou stanice: čím větší, tím víc tam čeká; barva je nejhorší hodnocení. Najetím na tečku "
        "uprostřed čáry zobrazíš dotaci.",
    "Subsidy routes": "Trasy dotací",
    "Subsidies": "Dotace",
    "Subsidy": "Dotace",
    "Awarded subsidies": "Přidělené dotace",
    "The subsidies that run, the one that ends first at the top, and the company that won each.":
        "Běžící dotace, nahoře ta, která skončí první, a firma, která každou získala.",
    "The subsidies that run, the one that ends first at the top.":
        "Běžící dotace, nahoře ta, která skončí první.",
    "Stations at the ends of the offers": "Stanice na koncích nabídek",
    "The stations in the towns the offers start or end in: the ones a new line could use. Click a "
    "station for its details.":
        "Stanice ve městech, kde nabídky začínají nebo končí: ty, které by nová linka mohla využít. "
        "Kliknutím na stanici zobrazíš její podrobnosti.",
    "Offered and awarded": "Nabízené a přidělené",
    "How many subsidies were on offer and how many ran at each snapshot.":
        "Kolik dotací bylo v každém snímku v nabídce a kolik jich běželo.",

    # ---- Vehicle Models ----------------------------------------------------------
    "OpenTTD Vehicle Models": "OpenTTD Modely vozidel",
    "The vehicle models in use: what each earns per vehicle, how reliable its vehicles are and how "
    "far the model is through its life. A vehicle is as reliable as its model is when it is "
    "serviced, so the vehicles of a model past its best break down more every year. Needs the "
    "savegame reader (OTTD_SAVE_DIR); models of a vehicle NewGRF are named when the bridge can read "
    "the NewGRF (OTTD_NEWGRF_DIR).":
        "Používané modely vozidel: kolik každý vydělá na vozidlo, jak spolehlivá jsou jeho vozidla a v "
        "jaké fázi života model je. Vozidlo je tak spolehlivé, jak spolehlivý je jeho model ve chvíli "
        "servisu, takže vozidla modelu za zenitem mají poruch rok od roku víc. Vyžaduje čtení uložených "
        "her (OTTD_SAVE_DIR); modely z NewGRF s vozidly mají název, pokud bridge může NewGRF přečíst "
        "(OTTD_NEWGRF_DIR).",
    "At its best": "Na vrcholu",
    "Past its best": "Za zenitem",
    "Models in use": "Používané modely",
    "Different vehicle models that have at least one vehicle.":
        "Různé modely vozidel, které mají aspoň jedno vozidlo.",
    "Vehicles of these models.": "Vozidla těchto modelů.",
    "Best earner": "Nejlépe vydělává",
    "The model whose vehicles earned the most each in the last finished game year.":
        "Model, jehož vozidla v posledním dokončeném herním roce vydělala v průměru nejvíc.",
    "Worst earner": "Nejhůř vydělává",
    "The model whose vehicles earned the least each in the last finished game year.":
        "Model, jehož vozidla v posledním dokončeném herním roce vydělala v průměru nejméně.",
    "Past their best": "Za zenitem",
    "Models whose reliability falls from year to year. Their vehicles come out of every service "
    "less reliable than before.":
        "Modely, jejichž spolehlivost rok od roku klesá. Jejich vozidla vyjíždějí z každého servisu "
        "méně spolehlivá než dřív.",
    "No longer sold": "Už se neprodávají",
    "Models in use that cannot be bought any more: their vehicles cannot be replaced like for like.":
        "Používané modely, které už nejdou koupit: jejich vozidla nelze nahradit stejným modelem.",
    "Least reliable": "Nejporuchovější",
    "The model whose vehicles had the lowest reliability on average when the game was saved.":
        "Model, jehož vozidla měla v okamžiku uložení hry v průměru nejnižší spolehlivost.",
    "Profit per vehicle": "Zisk na vozidlo",
    "Last year's profit of each model divided by the number of its vehicles, for the 15 models that "
    "earn the most. Vehicles bought during the year pull a model down.":
        "Loňský zisk každého modelu dělený počtem jeho vozidel, pro 15 modelů, které vydělávají nejvíc. "
        "Vozidla koupená během roku model stahují dolů.",
    "Models": "Modely",
    "Every model in use, the one that earns the least per vehicle first. Capacity and Age are the "
    "average of its vehicles, Reliability what they had when the game was saved and Bought now what a "
    "new or freshly serviced vehicle of the model gets. A model is new while its reliability still "
    "rises, then at its best for some years, and past its best once it falls.":
        "Každý používaný model, od toho, který vydělá na vozidlo nejméně. Kapacita a Stáří jsou průměr "
        "jeho vozidel, Spolehlivost to, co měla v okamžiku uložení hry, a Při koupi to, co dostane nové "
        "nebo čerstvě servisované vozidlo modelu. Model je nový, dokud jeho spolehlivost roste, pak je "
        "několik let na vrcholu a za zenitem, jakmile začne klesat.",
    "Model": "Model",
    "Bought now": "Při koupi",
    "Model is": "Model je",
    "On sale": "V prodeji",
    "Vehicles by model": "Vozidla podle modelu",
    "How many vehicles of each model there were at each snapshot, stacked: how the fleet shifts from "
    "one model to another.":
        "Kolik vozidel každého modelu bylo v každém snímku, skládané: jak se vozový park přesouvá od "
        "jednoho modelu k druhému.",
    "Least reliable models": "Nejméně spolehlivé modely",
    "The 12 models whose vehicles were the least reliable on average when the game was saved. "
    "Below 50 % a vehicle breaks down often.":
        "12 modelů, jejichž vozidla byla v okamžiku uložení hry v průměru nejméně spolehlivá. Pod 50 % "
        "má vozidlo poruchu často.",
    "Vehicles to replace": "Vozidla k výměně",
    "Worn out": "Dosluhuje",
    "Model not sold": "Model se neprodává",
    "Model past its best": "Model za zenitem",
    "Vehicles past the age their model is built for, and vehicles of a model that is past its best "
    "or no longer sold, the one with the least life left first. Click a vehicle to find it in the fleet.":
        "Vozidla starší, než na kolik je jejich model stavěný, a vozidla modelu, který je za zenitem nebo "
        "se už neprodává, od toho, kterému zbývá nejméně života. Kliknutím na vozidlo ho najdeš ve "
        "vozovém parku.",
    "Reason": "Důvod",

    # ---- Infrastructure ----------------------------------------------------------
    "OpenTTD Infrastructure": "OpenTTD Infrastruktura",
    "What the companies have built: rail by type, roads, signals, canals, station tiles and airports, "
    "counted the way the game's infrastructure window counts them, and how that grew over the selected "
    "time range. The monthly upkeep is what the game charges for it; it stays at zero while the "
    "game's infrastructure maintenance setting is off. Needs the savegame reader (OTTD_SAVE_DIR).":
        "Co firmy postavily: koleje podle typu, silnice, návěstidla, kanály, pole stanic a letiště, "
        "počítáno tak, jak je počítá herní okno infrastruktury, a jak to ve zvoleném časovém období "
        "rostlo. Měsíční údržba je to, co si za to hra účtuje; zůstává na nule, dokud je herní nastavení "
        "údržby infrastruktury vypnuté. Vyžaduje čtení uložených her (OTTD_SAVE_DIR).",
    "What the company has built: rail by type, roads, signals, canals, station tiles and airports, "
    "counted the way the game's infrastructure window counts them, and how that grew over the selected "
    "time range. The monthly upkeep is what the game charges for it; it stays at zero while the "
    "game's infrastructure maintenance setting is off. Needs the savegame reader (OTTD_SAVE_DIR).":
        "Co firma postavila: koleje podle typu, silnice, návěstidla, kanály, pole stanic a letiště, "
        "počítáno tak, jak je počítá herní okno infrastruktury, a jak to ve zvoleném časovém období "
        "rostlo. Měsíční údržba je to, co si za to hra účtuje; zůstává na nule, dokud je herní nastavení "
        "údržby infrastruktury vypnuté. Vyžaduje čtení uložených her (OTTD_SAVE_DIR).",
    "Rail": "Koleje",
    "Roads": "Silnice",
    "Tram track": "Tramvajové koleje",
    "Signals": "Návěstidla",
    "Canals": "Kanály",
    "Station tiles": "Pole stanic",
    "Railway": "Železnice",
    "Electrified railway": "Elektrizovaná železnice",
    "Monorail": "Monorail",
    "Maglev": "Maglev",
    "Road": "Silnice",
    "Tramway": "Tramvajová trať",
    "Pieces of rail of all types. A tile holds one or two pieces of plain track; points, crossings, "
    "bridges and tunnels count for more, as in the game.":
        "Kusy kolejí všech typů. Na jednom poli je jeden nebo dva kusy prosté koleje; výhybky, křížení, "
        "mosty a tunely se počítají za víc, stejně jako ve hře.",
    "Electrified": "Elektrizováno",
    "Share of the rail that is not plain railway: electrified railway, monorail and maglev.":
        "Podíl kolejí, které nejsou obyčejná železnice: elektrizovaná železnice, monorail a maglev.",
    "Pieces of road and tram track the companies own. The roads of the towns belong to nobody.":
        "Kusy silnic a tramvajových kolejí, které firmy vlastní. Silnice měst nepatří nikomu.",
    "Pieces of road and tram track the company owns. The roads of the towns are not its own.":
        "Kusy silnic a tramvajových kolejí, které firma vlastní. Silnice měst jí nepatří.",
    "Signals on the rail.": "Návěstidla na kolejích.",
    "Tiles of train stations, road stops, docks and waypoints. Airports are counted apart.":
        "Pole nádraží, silničních zastávek, přístavů a směrových bodů. Letiště se počítají zvlášť.",
    "Airports and heliports.": "Letiště a heliporty.",
    "Monthly upkeep": "Měsíční údržba",
    "What the game charges a month for all of it. Zero while the game's infrastructure maintenance "
    "setting is off; rail and road types of a NewGRF are left out, as their price is not known.":
        "Co si hra měsíčně účtuje za všechno dohromady. Nula, dokud je herní nastavení údržby "
        "infrastruktury vypnuté; typy kolejí a silnic z NewGRF se nezapočítávají, protože jejich cena "
        "není známa.",
    "Track by type": "Tratě podle typu",
    "Pieces of rail, road and tram track at each snapshot, stacked by type.":
        "Kusy kolejí, silnic a tramvajových kolejí v každém snímku, skládané podle typu.",
    "Signals, station tiles and canals": "Návěstidla, pole stanic a kanály",
    "What else stands on the map at each snapshot. Canals count the tiles of canals, locks and ship depots.":
        "Co dalšího stojí na mapě v každém snímku. Kanály počítají pole kanálů, zdymadel a lodních dep.",
    "Built now": "Postaveno teď",
    "Everything in the infrastructure window, the largest first: how much there is, how much of it "
    "was added within the time range and what it costs a month.":
        "Vše z okna infrastruktury od největší položky: kolik toho je, kolik přibylo v časovém období a "
        "kolik to stojí měsíčně.",
    "What": "Co",
    "Pieces": "Kusů",
    "Added": "Přibylo",
    "Added in the time range": "Přibylo v časovém období",
    "How much more of each there is now than at the start of the time range. Less than before "
    "shows as a bar to the left: something was removed.":
        "O kolik je čeho teď víc než na začátku časového období. Když je toho méně než dřív, míří "
        "sloupec doleva: něco bylo odstraněno.",
    "Rail per train": "Kolejí na vlak",
    "Pieces of rail for every train at each snapshot. It falls when trains are added to the rail "
    "there is, and rises when rail is built that few trains use yet.":
        "Kusy kolejí připadající na jeden vlak v každém snímku. Klesá, když na stávající koleje přibývají "
        "vlaky, a roste, když se staví koleje, po kterých zatím jezdí málo vlaků.",
    "Monthly upkeep by kind": "Měsíční údržba podle druhu",
    "What the game charges a month for each kind of infrastructure at each snapshot, stacked. "
    "Flat at zero while the game's infrastructure maintenance setting is off.":
        "Co si hra měsíčně účtuje za každý druh infrastruktury v každém snímku, skládané. Zůstává na "
        "nule, dokud je herní nastavení údržby infrastruktury vypnuté.",

    # ---- Cargo distribution: shared -------------------------------------------------
    "Station name contains": "Název stanice obsahuje",
    "Cargo links": "Spoje nákladu",
    "Links": "Spoje",
    "Planned": "Plán",
    "No route": "Bez trasy",
    "Without a route": "Bez trasy",
    "Transfer": "Přestup",
    "Days": "Dní",
    "Units of the selected cargo that wait for any station: the game has planned no way for them, and "
    "the next vehicle of any line takes them.":
        "Jednotky vybraného nákladu, které čekají na libovolnou stanici: hra pro ně nenaplánovala trasu "
        "a vezme je nejbližší vozidlo kterékoli linky.",
    "The game map as the newest savegame has it, with the layers chosen above. Circles are stations: "
    "the larger, the more is waiting; the colour is the worst rating. Squares are towns and triangles "
    "industries: the larger, the more they produce; red ones have nothing carried away, amber ones "
    "less than half. Stars are vehicles, coloured by what Vehicles by says. Lines are the routes: along "
    "the rails and roads from each stop of a line to the next, straight for ships and aircraft. Red "
    "ones lost money last year, amber ones have a losing vehicle or are too new to judge. Cargo links "
    "are the links of the game's cargo distribution, straight from a station to the next one a vehicle "
    "stops at, coloured like the game's own link graph: red ones have more to carry than fits, amber "
    "ones are nearly full. The dot a third of the way along tells about the link that starts at the "
    "nearer station. The heat maps show where cargo piles up and where vehicles crowd. Point at "
    "anything for its numbers, at the dot on a route for the line; scroll to zoom.":
        "Herní mapa podle nejnovější uložené hry s vrstvami zvolenými nahoře. Kolečka jsou stanice: čím "
        "větší, tím víc toho čeká; barva je nejhorší hodnocení. Čtverce jsou města a trojúhelníky "
        "průmysl: čím větší, tím víc produkují; z červených se neodváží nic, z oranžových méně než "
        "polovina. Hvězdičky jsou vozidla, obarvená podle volby Vozidla podle. Čáry jsou trasy: po "
        "kolejích a silnicích od každé zastávky linky k další, u lodí a letadel rovně. Červené loni "
        "prodělaly, oranžové mají prodělávající vozidlo nebo jsou na hodnocení příliš nové. Spoje "
        "nákladu jsou spoje herní distribuce nákladu, rovně od stanice k další, kde vozidlo zastaví, "
        "obarvené jako herní graf toku nákladu: červené mají odvézt víc, než se vejde, oranžové jsou "
        "téměř plné. Tečka ve třetině cesty patří spoji, který začíná v bližší stanici. Heat mapy "
        "ukazují, kde se hromadí náklad a kde se tlačí vozidla. Najetím na cokoli zobrazíš čísla, u "
        "linky na tečku na trase; kolečkem myši přiblížíš.",

    # ---- Links ------------------------------------------------------------------------
    "OpenTTD Links": "OpenTTD Spoje",
    "The links of the game's cargo distribution: one cargo from a station to the next one a vehicle "
    "stops at. For every link the game adds up what its vehicles could carry and what they did carry, "
    "and plans how much to send over it; the game's own link graph shows the same numbers. The "
    "filters choose the cargo and the stations at either end. Needs the savegame reader "
    "(OTTD_SAVE_DIR), with a map (OTTD_MAP_DIR) for the map.":
        "Spoje herní distribuce nákladu: jeden náklad ze stanice do další, kde vozidlo zastaví. U každého "
        "spoje hra sčítá, kolik by jeho vozidla uvezla a kolik opravdu odvezla, a plánuje, kolik po něm "
        "pošle; stejná čísla ukazuje herní graf toku nákladu. Filtry vybírají náklad a stanice na "
        "kterémkoli konci. Vyžaduje čtení uložených her (OTTD_SAVE_DIR), pro mapu i s mapou (OTTD_MAP_DIR).",
    "Links between the selected stations for the selected cargo. There and back are two links.":
        "Spoje mezi vybranými stanicemi pro vybraný náklad. Tam a zpět jsou dva spoje.",
    "Overloaded": "Přetížené",
    "Links that carried, or are planned to carry, all their vehicles can hold or more. The game "
    "hands out all the cargo there is, whether it fits or not: what does not fit waits.":
        "Spoje, které odvezly nebo mají podle plánu odvézt všechno, co jejich vozidla uvezou, nebo víc. "
        "Hra rozdělí veškerý náklad, ať se vejde, nebo ne: co se nevejde, čeká.",
    "Nearly full": "Téměř plné",
    "Links loaded to 80 % or more, with a little room left.":
        "Spoje vytížené na 80 % a víc, kde ještě trochu místa zbývá.",
    "Carrying nothing": "Nic nevozí",
    "Links whose vehicles carried nothing over the last months. Vehicles that bring cargo one way "
    "return over such a link.":
        "Spoje, jejichž vozidla za poslední měsíce nic neodvezla. Po takovém spoji se vracejí vozidla, "
        "která vozí náklad jedním směrem.",
    "What the selected links carried, as a share of what their vehicles could have carried.":
        "Kolik vybrané spoje odvezly, jako podíl toho, co by jejich vozidla uvezla.",
    "Units of the selected cargo that wait at the selected stations for any station: the game has "
    "planned no way for them, and the next vehicle of any line takes them.":
        "Jednotky vybraného nákladu, které ve vybraných stanicích čekají na libovolnou stanici: hra pro "
        "ně nenaplánovala trasu a vezme je nejbližší vozidlo kterékoli linky.",
    "Distribution": "Distribuce",
    "Manual": "Ruční",
    "Asymmetric": "Asymetrická",
    "Symmetric": "Symetrická",
    "Mixed": "Smíšená",
    "Unknown": "Neznámá",
    "How the game hands cargo out among destinations (the Cargo distribution settings): manually, "
    "asymmetrically or symmetrically. Mixed when passengers, mail, valuables and the other cargo "
    "are not all set alike. With manual distribution the game plans nothing and no cargo waits for "
    "a particular station.":
        "Jak hra rozděluje náklad mezi cíle (nastavení Distribuce nákladu): ručně, asymetricky nebo "
        "symetricky. Smíšená, když cestující, pošta, cennosti a ostatní náklad nejsou nastaveny stejně. "
        "Při ruční distribuci hra nic neplánuje a žádný náklad nečeká na konkrétní stanici.",
    "Most loaded links": "Nejvytíženější spoje",
    "The 12 links with the most to carry for what their vehicles hold: the larger of what they "
    "carried and what the game plans to send, as a share of their capacity. Above 100 % cargo is "
    "left waiting.":
        "12 spojů, které mají odvézt nejvíc v poměru k tomu, co jejich vozidla uvezou: větší z toho, co "
        "odvezly, a toho, co hra plánuje poslat, jako podíl jejich kapacity. Nad 100 % náklad zůstává čekat.",
    "Every link, the most loaded first. Capacity is what the vehicles that travelled the link could "
    "have carried in a month, Carried what they did carry and Planned what the game plans to send "
    "over it; Load is the larger of the last two as a share of the capacity, which is what the "
    "game's link graph colours the link by. Waiting is what waits at the first station for exactly "
    "this link, and Days how long the vehicles take.":
        "Každý spoj, od nejvytíženějšího. Kapacita je, kolik by vozidla, která spoj projela, uvezla za "
        "měsíc, Přepraveno kolik opravdu odvezla a Plán kolik hra plánuje po spoji poslat; Vytížení je "
        "větší z posledních dvou jako podíl kapacity, podle čehož spoj barví herní graf toku nákladu. "
        "Čeká je to, co v první stanici čeká právě na tento spoj, a Dní, jak dlouho vozidlům cesta trvá.",
    "Links on the map": "Spoje na mapě",
    "The selected links, straight from station to station and coloured like the game's own link "
    "graph: red ones have more to carry than fits, amber ones are nearly full. A line stands for "
    "both directions and takes the colour of the fuller one; the dot a third of the way along tells "
    "about the link that starts at the nearer station. Circles are the stations: the larger, the "
    "more is waiting.":
        "Vybrané spoje, rovně od stanice ke stanici a obarvené jako herní graf toku nákladu: červené "
        "mají odvézt víc, než se vejde, oranžové jsou téměř plné. Čára platí pro oba směry a má barvu "
        "toho plnějšího; tečka ve třetině cesty patří spoji, který začíná v bližší stanici. Kolečka "
        "jsou stanice: čím větší, tím víc tam čeká.",
    "Waiting without a route": "Čeká bez trasy",
    "Cargo that waits for any station, the largest piles first: the game has planned no way for it, "
    "because the station has no link for the cargo yet or the plan is not finished. The next "
    "vehicle of any line takes it. Waiting is all of that cargo at the station.":
        "Náklad, který čeká na libovolnou stanici, od největších hromad: hra pro něj nenaplánovala "
        "trasu, protože stanice pro ten náklad ještě nemá spoj nebo plán není hotový. Vezme ho nejbližší "
        "vozidlo kterékoli linky. Čeká je všechen takový náklad ve stanici.",
    "Carried and planned against capacity": "Přepraveno a plán proti kapacitě",
    "What the selected links could carry in a month, what they carried and what the game plans to "
    "send over them, added up at each snapshot.":
        "Kolik by vybrané spoje uvezly za měsíc, kolik odvezly a kolik hra plánuje po nich poslat, "
        "sečteno v každém snímku.",

    # ---- Capacity, with cargo distribution ---------------------------------------------
    "Where a line needs more vehicles and where it has more than it fills, for a game with cargo "
    "distribution. Cargo there waits for one particular next station, so every line is set against "
    "what waits for the links it serves: from each of its stops to the next. How full its vehicles "
    "travel is what the game measured on those links over the last months. Needs the savegame reader "
    "(OTTD_SAVE_DIR).":
        "Kde linka potřebuje víc vozidel a kde jich má víc, než naplní, pro hru s distribucí nákladu. "
        "Náklad v ní čeká na jednu konkrétní další stanici, takže se každá linka porovná s tím, co čeká "
        "na spoje, které obsluhuje: z každé její zastávky do další. Jak plná její vozidla jezdí, je to, "
        "co hra na těch spojích naměřila za poslední měsíce. Vyžaduje čtení uložených her (OTTD_SAVE_DIR).",
    "Lines with 5 or more loads of their whole fleet waiting for their links.":
        "Linky, na jejichž spoje čeká aspoň pětinásobek toho, co uvezou všechna jejich vozidla dohromady.",
    "Lines with at least a whole fleet's load waiting for their links, or with a stop rated below 38 % "
    "for their cargo.":
        "Linky, na jejichž spoje čeká aspoň tolik, kolik uvezou všechna jejich vozidla dohromady, nebo se "
        "zastávkou hodnocenou pro jejich náklad pod 38 %.",
    "Lines with several vehicles, less than 10 % of a fleet's load waiting, every stop rated 62 % or "
    "better and less than 30 % of the capacity of their links used over the last months.":
        "Linky s více vozidly, kde čeká méně než 10 % toho, co vozidla uvezou, každá zastávka je "
        "hodnocena aspoň 62 % a z kapacity jejich spojů se za poslední měsíce využilo méně než 30 %.",
    "Share of the capacity of the links of these lines that was used over the last months, as the "
    "game's link graph has it. Vehicles that carry cargo one way and return empty cannot get much "
    "above half.":
        "Podíl kapacity spojů těchto linek, který se za poslední měsíce využil, jak ho vede herní graf "
        "toku nákladu. Vozidla, která vozí náklad jedním směrem a vracejí se prázdná, se nedostanou o "
        "moc výš než na polovinu.",
    "The line with the most cargo waiting for its links for what its vehicles hold.":
        "Linka, na jejíž spoje čeká nejvíc nákladu v poměru k tomu, co její vozidla uvezou.",
    "The line with several vehicles that used the least of the capacity of its links.":
        "Linka s více vozidly, která z kapacity svých spojů využila nejméně.",
    "The 12 lines with the most cargo waiting for their links, counted in loads of all their "
    "vehicles together: at 2 the whole fleet would have to load twice to clear what waits now.":
        "12 linek, na jejichž spoje čeká nejvíc nákladu, počítáno v násobcích toho, co uvezou všechna "
        "jejich vozidla dohromady: při hodnotě 2 by všechna vozidla musela naložit dvakrát, aby odvezla, "
        "co teď čeká.",
    "Every line and cargo, the ones that need vehicles first. Waiting adds up what waits for the "
    "links of the line, from each stop to the next, and its part of the cargo at its stops that "
    "waits for any station; No route is that part. What several lines could take is split between "
    "them by what their vehicles hold. Fleet loads is all of it in loads of the line's vehicles "
    "together. In use is what the game measured on the links over the last months, and Planned what "
    "the game plans to send over them, both as a share of their capacity: above 100 % the game "
    "hands the line more than it can carry.":
        "Každá linka a náklad, nejdřív ty, které potřebují vozidla. Čeká sčítá, co čeká na spoje linky, "
        "z každé zastávky do další, a její díl nákladu, který na jejích zastávkách čeká na libovolnou "
        "stanici; Bez trasy je tento díl. Co by mohlo odvézt víc linek, se mezi ně dělí podle toho, "
        "kolik jejich vozidla uvezou. Násobek kapacity je to všechno v násobcích toho, co uvezou vozidla "
        "linky dohromady. Využito je, co hra na spojích naměřila za poslední měsíce, a Plán, kolik hra "
        "plánuje po nich poslat, obojí jako podíl jejich kapacity: nad 100 % hra lince přiděluje víc, "
        "než uveze.",
    "Emptiest links": "Nejprázdnější spoje",
    "The 12 lines with several vehicles that used the least of the capacity of their links over "
    "the last months. A link several lines serve counts for each of them.":
        "12 linek s více vozidly, které z kapacity svých spojů za poslední měsíce využily nejméně. Spoj, "
        "který obsluhuje víc linek, se počítá každé z nich.",
    "Links of these lines": "Spoje těchto linek",
    "Every link of each line, from a stop to the next, with what waits for it at the first of the "
    "two, the largest piles first. For this line is the part that falls to the line when other lines "
    "serve the link too. Load is the larger of what the link carried and what the game plans to "
    "send over it, as a share of its capacity: the colour the game's own link graph gives it.":
        "Každý spoj každé linky, ze zastávky do další, s tím, co na něj v první z nich čeká, od "
        "největších hromad. Pro tuto linku je část, která na linku připadá, když spoj obsluhují i jiné "
        "linky. Vytížení je větší z toho, co spoj odvezl, a toho, co hra plánuje po něm poslat, jako "
        "podíl jeho kapacity: barva, jakou mu dává herní graf toku nákladu.",

    # ---- Line, with cargo distribution --------------------------------------------------
    "Waiting for its links": "Čeká na její spoje",
    "What waits at each of its stops for the next stop of the line at each snapshot, of the cargo the "
    "line carries. Cargo that waits there for another line is not counted. A pile that keeps growing "
    "needs more or bigger vehicles.":
        "Co na každé její zastávce čeká v každém snímku na další zastávku linky, z nákladu, který linka "
        "vozí. Náklad, který tam čeká na jinou linku, se nepočítá. Hromada, která stále roste, potřebuje "
        "víc vozidel nebo větší.",
    "Every link of the line, from a stop to the next: what waits for it, and what its vehicles could "
    "carry, did carry and are planned to carry in a month, as the game's link graph has it. Load is "
    "the larger of carried and planned as a share of the capacity. Other lines that serve the same "
    "link are in these numbers too.":
        "Každý spoj linky, ze zastávky do další: co na něj čeká a kolik by jeho vozidla za měsíc uvezla, "
        "kolik odvezla a kolik mají podle plánu odvézt, jak to vede herní graf toku nákladu. Vytížení je "
        "větší z přepraveného a plánu jako podíl kapacity. V těchto číslech jsou i jiné linky, které "
        "obsluhují stejný spoj.",

    # ---- Station, with cargo distribution ------------------------------------------------
    "One station in detail, for a game with cargo distribution: what waits there and for which next "
    "station, how it is rated for each cargo and which lines call there. Choose the station above, "
    "or click a station on another dashboard. Needs the savegame reader (OTTD_SAVE_DIR), with a map "
    "(OTTD_MAP_DIR) for the map.":
        "Jedna stanice podrobně, pro hru s distribucí nákladu: co tam čeká a na kterou další stanici, jak "
        "je hodnocena pro každý náklad a které linky tam jezdí. Stanici vyber nahoře, nebo klikni na "
        "stanici na jiném dashboardu. Vyžaduje čtení uložených her (OTTD_SAVE_DIR), pro mapu i s mapou "
        "(OTTD_MAP_DIR).",
    "Units that wait for any station: the game has planned no way for them, and the next vehicle "
    "of any line takes them.":
        "Jednotky, které čekají na libovolnou stanici: hra pro ně nenaplánovala trasu a vezme je "
        "nejbližší vozidlo kterékoli linky.",
    "Every cargo the station handles. Of what waits, Transfer came from another station and changes "
    "vehicles here, and No route waits for any station. Per month is what arrives here to be carried "
    "away, as the game's link graph counts it, and Since pickup the days since a vehicle last loaded "
    "the cargo.":
        "Každý náklad, který stanice odbavuje. Z toho, co čeká, přijel Přestup z jiné stanice a tady "
        "přestupuje a Bez trasy čeká na libovolnou stanici. Za měsíc je, kolik sem přibude k odvezení, "
        "jak to počítá herní graf toku nákladu, a Od naložení jsou dny od chvíle, kdy vozidlo náklad "
        "naposledy naložilo.",
    "Per month": "Za měsíc",
    "Since pickup": "Od naložení",
    "The lines that have the station in their orders and where their vehicles go from here. A line "
    "with several cargoes is Mixed. Click a line for its details.":
        "Linky, které mají stanici ve svých příkazech, a kam jejich vozidla odtud jedou. Linka s více "
        "náklady má Smíšený. Kliknutím na linku zobrazíš její podrobnosti.",
    "Where its cargo goes": "Kam míří její náklad",
    "The links that lead from the station, one for each cargo and next station: what waits for it, "
    "and what its vehicles could carry, did carry and are planned to carry in a month, as the game's "
    "link graph has it. Load is the larger of carried and planned as a share of the capacity.":
        "Spoje, které ze stanice vedou, jeden pro každý náklad a další stanici: co na něj čeká a kolik "
        "by jeho vozidla za měsíc uvezla, kolik odvezla a kolik mají podle plánu odvézt, jak to vede "
        "herní graf toku nákladu. Vytížení je větší z přepraveného a plánu jako podíl kapacity.",

    # ---- Stations, with cargo distribution -----------------------------------------------
    "Every cargo a station handles: how much waits, how the station is rated for it and how long ago a "
    "vehicle last loaded it. Type lists what the station consists of. Of what waits, Transfer came "
    "from another station and changes vehicles here, and No route waits for any station: the game has "
    "planned no way for it.":
        "Každý náklad, který stanice odbavuje: kolik čeká, jak je pro něj stanice hodnocena a před jakou "
        "dobou ho vozidlo naposledy naložilo. Typ uvádí, z čeho se stanice skládá. Z toho, co čeká, "
        "přijel Přestup z jiné stanice a tady přestupuje a Bez trasy čeká na libovolnou stanici: hra pro "
        "něj nenaplánovala trasu.",

    # ---- Advice --------------------------------------------------------------------------
    "OpenTTD Advice": "OpenTTD Doporučení",
    "What the network needs, for a game with cargo distribution: which lines to strengthen, where "
    "other vehicles would do more than further ones, which lines to thin out and what to look at in "
    "the game. Everything is worked out from the game's own link graph, a month of traffic: a link "
    "is one cargo from a station to the next one its vehicles stop at, and it belongs to the lines "
    "that travel it and have room for its cargo. The estimates are linear: add vehicles in steps and "
    "look again a month or two of game time later. Needs the savegame reader (OTTD_SAVE_DIR) of "
    "bridge 2.12 or newer.":
        "Co síť potřebuje, pro hru s distribucí nákladu: které linky posílit, kde by jiná vozidla "
        "pomohla víc než další, které linky prořídit a na co se podívat ve hře. Vše se počítá z herního "
        "grafu toku nákladu, z měsíce provozu: spoj je jeden náklad ze stanice do další, kde jeho "
        "vozidla zastavují, a patří linkám, které po něm jezdí a mají pro jeho náklad místo. Odhady "
        "jsou lineární: přidávej vozidla po krocích a po měsíci či dvou herního času se podívej znovu. "
        "Vyžaduje čtení uložených her (OTTD_SAVE_DIR) v bridge 2.12 nebo novějším.",
    "Missing per month": "Chybí za měsíc",
    "What the game plans to send over the links of the selected lines beyond what their vehicles "
    "can carry, in a month, all cargoes together.":
        "Kolik hra plánuje poslat po spojích vybraných linek nad to, co jejich vozidla uvezou, za "
        "měsíc, všechny náklady dohromady.",
    "To strengthen": "K posílení",
    "Lines with links that have more to carry than fits, counted once for every cargo they carry.":
        "Linky se spoji, které mají vézt víc, než se vejde, počítané jednou za každý náklad, který vozí.",
    "To thin out": "K prořídnutí",
    "Lines with several vehicles whose busiest link is loaded under 50 %.":
        "Linky s více vozidly, jejichž nejvytíženější spoj je vytížen pod 50 %.",
    "Other vehicles": "Jiná vozidla",
    "Pairs of stations between which one cargo has more to carry than fits while the vehicles have "
    "plenty of room for another.":
        "Dvojice stanic, mezi nimiž má jeden náklad vézt víc, než se vejde, zatímco pro jiný mají "
        "vozidla místa dost.",
    "Overloaded links": "Přetížené spoje",
    "Links that carried, or are planned to carry, more than their vehicles can hold.":
        "Spoje, které přepravily nebo mají podle plánu přepravit víc, než jejich vozidla uvezou.",
    "Long queues": "Dlouhé fronty",
    "Links with 500 or more waiting for them, 6 months of their capacity or more.":
        "Spoje, na které čeká 500 a víc kusů, aspoň 6 měsíců jejich kapacity.",
    "Cargo left behind": "Náklad zůstává",
    "Links with 200 or more waiting for them, more than 2 months of what they carried, although "
    "their vehicles used under 60 % of their room.":
        "Spoje, na které čeká 200 a víc kusů, víc než 2 měsíce toho, co přepravily, přestože jejich "
        "vozidla využila pod 60 % svého místa.",
    "Strengthen": "Posílit",
    "Lines by the capacity they miss in a month, one row for every cargo: the mail vans of a train "
    "are judged apart from its coaches. Capacity, Planned and Waiting are the line's part of the "
    "links it travels. Load is the larger of planned and carried as a share of the capacity over "
    "all its links, Worst the same on its worst link. More veh. is how many vehicles like those "
    "that carry the cargo would bring the load down to 80 %: several times the "
    "fleet means the line has outgrown its vehicles and needs longer trains or another kind of "
    "transport. Two rows of one line are not added up; take the larger.":
        "Linky podle kapacity, která jim za měsíc chybí, jeden řádek za každý náklad: poštovní vozy "
        "vlaku se posuzují zvlášť od osobních. Kapacita, Plán a Čeká jsou podíl linky na spojích, po "
        "kterých jezdí. Vytížení je větší z plánu a přepraveného jako podíl kapacity přes všechny její "
        "spoje, Nejhorší totéž na jejím nejhorším spoji. Přidat voz. je, kolik vozidel, jako jsou ta, "
        "která náklad vozí, by srazilo vytížení na 80 %: několikanásobek flotily znamená, že linka "
        "svým vozidlům odrostla a potřebuje delší vlaky nebo jiný druh dopravy. Dva řádky jedné linky "
        "se nesčítají; platí ten větší.",
    "Missing": "Chybí",
    "Worst": "Nejhorší",
    "More veh.": "Přidat voz.",
    "Thin out": "Prořídit",
    "Lines with several vehicles whose busiest link, of any cargo, is loaded under 50 %, those with "
    "the most vehicles to spare first. Keep is how many vehicles still leave that link at 80 %. Look "
    "at the line before taking vehicles away: one that is full one way and empty the other is not "
    "listed, but one whose links are new may be.":
        "Linky s více vozidly, jejichž nejvytíženější spoj, ať veze cokoli, je vytížen pod 50 %; "
        "nejdřív ty, které mohou uvolnit nejvíc vozidel. Nechat je, kolik vozidel ten spoj stále "
        "udrží na 80 %. Než vozidla ubereš, podívej se na linku: ta, která je jedním směrem plná a "
        "druhým prázdná, tu není, ale linka s novými spoji tu být může.",
    "Keep": "Nechat",
    "Busiest": "Špička",
    "Other vehicles instead of more": "Jiná vozidla místo dalších",
    "Two stations between which one cargo is loaded to 120 % or more while another, with room for "
    "100 or more, stays under 40 %. The room is there, for the wrong cargo: swapping wagons or "
    "vehicles helps before adding any. Each cargo is shown with its load: the larger of planned and "
    "carried as a share of the capacity.":
        "Dvě stanice, mezi nimiž je jeden náklad vytížen na 120 % a víc, zatímco jiný, s místem pro "
        "100 a víc kusů, zůstává pod 40 %. Místo tam je, jen pro špatný náklad: výměna vozů nebo "
        "vozidel pomůže dřív než přidávání. U každého nákladu je jeho vytížení: větší z plánu a "
        "přepraveného jako podíl kapacity.",
    "Overloaded cargo": "Přetížený náklad",
    "Idle cargo": "Nevyužitý náklad",
    "Months": "Měsíců",
    "Queues": "Fronty",
    "The long queues and the cargo left behind, by how many months of the link's capacity wait for "
    "it. A link can be only a little over its capacity and still have years of cargo waiting, which "
    "the monthly numbers do not show. Where In use is under 60 %, the vehicles "
    "travel part-empty past the queue: look at the orders of the lines that travel the link, for a "
    "stop without loading, a leg that is travelled rarely or a conditional order. Where it is full, "
    "the link needs more capacity.":
        "Dlouhé fronty a náklad, který zůstává, podle toho, kolik měsíců kapacity spoje na něj čeká. "
        "Spoj může být jen lehce přes kapacitu, a přesto na něj čeká náklad na roky, což měsíční čísla "
        "neukážou. Kde je Využito pod 60 %, jezdí vozidla kolem fronty poloprázdná: podívej se na "
        "příkazy linek, které po spoji jezdí, jestli tam není zastávka bez nakládky, zřídka ježděný "
        "úsek nebo podmíněný příkaz. Kde je spoj plný, potřebuje víc kapacity.",
    "Not picked up": "Nikdo nenabral",
    "Cargo nothing picked up for 20 days or more, with 100 or more waiting, the longest first. No "
    "line stops there any more, or the vehicles that do arrive with no room left.":
        "Náklad, který nikdo nenabral 20 dní a déle a čeká ho 100 a víc kusů, nejdelší první. Buď tam "
        "už žádná linka nestaví, nebo vozidla, která staví, přijíždějí plná.",
}
