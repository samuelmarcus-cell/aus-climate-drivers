"""Typical Australian impacts of each driver, from published studies.

Each cell of the matrix is one short claim drawn from a paper or Bureau page that
was read in full. The structure is plain data so the claims can be checked and
edited without touching the page code:

  REFS   numbered sources, in the order they appear in the reference list
  COLS   driver states (matrix columns); `key` links a column to today's state
  ROWS   impacts (matrix rows); each maps a column key to a cell

A cell is (mark, short text, fuller sentence for the tooltip, [reference keys]).
mark: "up" = more of this impact, "down" = less, "mix" = mixed or caveated.
A column missing from a row means no established signal in the studies read.
"""

REFS = {
    "tozer23": ("Tozer et al. 2023", "Impacts of ENSO on Australian rainfall: what not to expect", "JSHESS", "https://doi.org/10.1071/ES22034"),
    "risbey09": ("Risbey et al. 2009", "On the remote drivers of rainfall variability in Australia", "Monthly Weather Review", "https://doi.org/10.1175/2009MWR2861.1"),
    "bom16": ("Bureau of Meteorology 2016", "What is La Niña and how does it impact Australia?", "Bureau article", "https://www.bom.gov.au/climate/updates/articles/a020.shtml"),
    "hendon07": ("Hendon et al. 2007", "Australian rainfall and surface temperature variations associated with the Southern Hemisphere annular mode", "Journal of Climate", "https://doi.org/10.1175/JCLI4134.1"),
    "cowan23": ("Cowan et al. 2023", "The combined influence of the Madden–Julian oscillation and El Niño–Southern Oscillation on Australian rainfall", "Journal of Climate", "https://doi.org/10.1175/JCLI-D-22-0357.1"),
    "lim19": ("Lim et al. 2019", "Australian hot and dry extremes induced by weakenings of the stratospheric polar vortex", "Nature Geoscience", "https://doi.org/10.1038/s41561-019-0456-x"),
    "pepler21": ("Pepler and Dowdy 2021", "Intense east coast lows and associated rainfall in eastern Australia", "JSHESS", "https://doi.org/10.1071/ES20013"),
    "reddy21": ("Reddy et al. 2021", "Interactive influence of ENSO and IOD on contiguous heatwaves in Australia", "Environmental Research Letters", "https://doi.org/10.1088/1748-9326/ac3e9a"),
    "marshall23": ("Marshall et al. 2023", "Madden–Julian Oscillation impacts on Australian temperatures and extremes", "Journal of Climate", "https://doi.org/10.1175/JCLI-D-22-0413.1"),
    "harris19": ("Harris and Lucas 2019", "Understanding the variability of Australian fire weather between 1973 and 2017", "PLOS ONE", "https://doi.org/10.1371/journal.pone.0222328"),
    "taylor23": ("Taylor et al. 2023", "Associations between Australian climate drivers and extreme weekly fire danger", "International Journal of Wildland Fire", "https://doi.org/10.1071/WF23060"),
    "hall01": ("Hall et al. 2001", "The modulation of tropical cyclone activity in the Australian region by the Madden–Julian Oscillation", "Monthly Weather Review", "https://doi.org/10.1175/1520-0493(2001)129%3C2970:TMOTCA%3E2.0.CO;2"),
    "gregory24": ("Gregory et al. 2024", "Sub-seasonal to seasonal drivers of regional marine heatwaves around Australia", "Climate Dynamics", "https://doi.org/10.1007/s00382-024-07226-x"),
    "feng13": ("Feng et al. 2013", "La Niña forces unprecedented Leeuwin Current warming in 2011", "Scientific Reports", "https://doi.org/10.1038/srep01277"),
    "bomsnow": ("Bureau of Meteorology 2020", "When is it going to snow? Getting a fix on what can make a good season", "Bureau article", "https://www.bom.gov.au/climate/updates/articles/a016.shtml"),
    "yu21": ("Yu and Ginoux 2021", "Assessing the contribution of the ENSO and MJO to Australian dust activity", "Atmospheric Chemistry and Physics", "https://doi.org/10.5194/acp-21-8511-2021"),
    "holmes25": ("Holmes et al. 2025", "Seasonal sea level forecasts for the Australian coast", "JSHESS", "https://doi.org/10.1071/ES24047"),
}

# key: which of today's states lights up this column (matched in build_site.py)
COLS = [
    ("elnino", "El Niño"), ("lanina", "La Niña"), ("piod", "Positive IOD"), ("niod", "Negative IOD"),
    ("psam", "Positive SAM"), ("nsam", "Negative SAM"), ("mjo", "Active MJO"), ("wvortex", "Weak spring vortex"),
]

ROWS = [
    ("Rainfall", {
        "elnino": ("down", "Drier east, spring",
                   "In 1950–2021, 16 of 24 El Niño springs were in the driest third for eastern Australia, about twice the usual odds; the signal is weak on the eastern seaboard itself.", ["tozer23"]),
        "lanina": ("up", "Wetter east, spring–summer",
                   "15 of 24 La Niña springs were in the wettest third for eastern Australia (about twice the usual odds), but Sydney and much of the coast showed no significant shift. Eastern Dec–Mar rain averages about 20% above normal in La Niña.", ["tozer23", "bom16"]),
        "piod": ("down", "Drier south and centre, Jun–Oct",
                 "The IOD is linked to rainfall over central and southern Australia from June to October, a signal that remains once ENSO is removed.", ["risbey09"]),
        "niod": ("up", "Wetter south and centre, Jun–Oct",
                 "Negative IOD favours June–October rain over central and southern Australia, though its pattern is not simply the reverse of a positive event.", ["risbey09"]),
        "psam": ("mix", "Drier far south in winter; wetter SE coast in summer",
                 "High SAM dries the far south-west and the south-east west of the Alps in winter, and wets the southern mainland east coast and east Tasmania in summer while drying west Tasmania.", ["hendon07"]),
        "nsam": ("mix", "Wetter far south in winter; drier SE coast in summer",
                 "Low SAM brings more winter rain to the far south-west and south-east, and less summer rain to the southern east coast.", ["hendon07"]),
        "mjo": ("mix", "Phases 5–6 wetter north in summer",
                "Summer: phases 5–6 give about 65–75% odds of above-median weekly rain in the Top End; phases 8, 1 and 2 suppress it. Spring: phases 5–6 wet, 2–3 dry over the Murray–Darling Basin.", ["cowan23"]),
        "wvortex": ("down", "Drier east, Oct–Jan",
                    "After weak spring vortices, eastern rainfall falls (most in central Queensland); a bottom-fifth dry season is 4–8 times as likely over much of Queensland and northern NSW.", ["lim19"]),
    }),
    ("Heavy rain, floods and East Coast Lows", {
        "elnino": ("down", "Fewer severe east-coast floods",
                   "The east coast has had about half as many severe floods in El Niño years as in La Niña years.", ["bom16"]),
        "lanina": ("up", "Flood-prone; more deep winter ECLs",
                   "12 of 18 La Niña events since 1900 brought floods somewhere in Australia. Deep East Coast Lows were more frequent in La Niña winters (7.7 days) than El Niño (4.1), though total ECL numbers did not differ significantly.", ["bom16", "pepler21"]),
        "niod": ("up", "More ECL rain, winter–spring",
                 "East Coast Low rainfall is most strongly linked to negative IOD in winter and spring; it raises the rain these lows bring rather than their number.", ["pepler21"]),
        "psam": ("up", "Heavy weekly rain up to 3× on SE coast, summer",
                 "Upper-fifth weekly rain is up to about three times as likely in high-SAM summers on the south-east coast.", ["hendon07"]),
        "nsam": ("up", "Heavy weekly rain 1.5–2× in far south, winter",
                 "Upper-fifth weekly rain is about 1.5 times as likely in low-SAM winters in the south-east, and up to twice as likely in the south-west.", ["hendon07"]),
    }),
    ("Heat", {
        "elnino": ("up", "Larger, longer heatwaves, Nov–Mar",
                   "Strong El Niño seasons, especially with a positive IOD, had significantly larger and longer heatwaves (1958–2020), with high pressure over the Tasman Sea.", ["reddy21"]),
        "lanina": ("down", "Cooler days south of the tropics",
                   "La Niña usually brings cooler-than-average days across most of the mainland south of the tropics and warmer nights in the north and east. Strong La Niña with a strong negative IOD had the smallest, shortest heatwaves.", ["bom16", "reddy21"]),
        "piod": ("up", "Adds to El Niño heatwaves",
                 "Strong El Niño with a positive IOD gave the clearest increase in heatwave area and duration.", ["reddy21"]),
        "niod": ("down", "With La Niña, smaller heatwaves",
                 "Strong La Niña with strong negative IOD gave the largest significant decreases in heatwave metrics.", ["reddy21"]),
        "psam": ("down", "Cooler summer days, south-central and east",
                 "High SAM lowers summer maxima across south-central and eastern Australia; Sydney's hottest-tenth threshold was passed on 22 of 333 high-SAM days against 53 of 348 low-SAM days.", ["hendon07"]),
        "nsam": ("up", "Hotter summer days, south-central and east",
                 "Low SAM raises summer maxima across south-central and eastern Australia.", ["hendon07"]),
        "mjo": ("mix", "Spring: phases 2–3 heat ×2 in south",
                "Spring: top-tenth heat about twice as likely in southern Australia in phases 2–3 and half as likely in 6–7. Summer: phases 4–5 warm Tasmania and the southern coast; 8, 1, 2 warm the far north.", ["marshall23"]),
        "wvortex": ("up", "Hot season 4–8× in Qld and northern NSW",
                    "After weak spring vortices, a top-fifth hot season (Oct–Jan) is 4–8 times as likely over much of Queensland and northern NSW.", ["lim19"]),
    }),
    ("Fire weather", {
        "elnino": ("up", "Higher, esp. east; spring sets up summer",
                   "Higher Niño 3.4 goes with higher fire danger, strongest in the east; spring ENSO leads summer fire weather. Extreme weekly fire danger is more likely broadly, most in the south-east in spring.", ["harris19", "taylor23"]),
        "lanina": ("down", "Mostly lower odds",
                   "La Niña mostly lowers the odds of extreme weekly fire danger, with exceptions such as south-west WA in spring.", ["taylor23"]),
        "piod": ("up", "Higher in south and west; SE in spring",
                 "Positive IOD goes with higher fire danger in southern and western Australia in winter and across the south-east in spring; with El Niño it worsens Victoria and southern SA more than either alone.", ["harris19", "taylor23"]),
        "niod": ("down", "Mostly lower odds in spring",
                 "Negative IOD mostly lowers the odds of extreme fire danger in spring.", ["taylor23"]),
        "psam": ("mix", "Mixed; little clear signal",
                 "A lagged positive SAM raised summer odds in the north and east coast in one 10-year study, with no clear mechanism.", ["taylor23"]),
        "nsam": ("up", "Higher; up to 3× in summer",
                 "Negative SAM is the main fire-weather driver on the central NSW coast in spring–summer, and raises the odds of extreme weekly fire danger in all seasons, up to about three times in summer.", ["harris19", "taylor23"]),
        "mjo": ("mix", "Phase 5 summer south; 8 spring north-east",
                "Extreme weekly fire danger was more likely in phase 5 in summer over the south and phase 8 in spring over the north and east (2003–2012 only).", ["taylor23"]),
        "wvortex": ("up", "Fire weather 4–8× in Qld, N NSW",
                    "After weak spring vortices, a top-fifth fire-weather season is 4–8 times as likely over Queensland, northern NSW and north-east SA.", ["lim19"]),
    }),
    ("Tropical cyclones", {
        "elnino": ("down", "Fewer landfalls",
                   "About half as many cyclones cross the coast in El Niño years as in La Niña years.", ["bom16"]),
        "lanina": ("up", "More, ~2× landfalls, earlier start",
                   "La Niña typically brings more cyclones, about twice El Niño's landfalls, and an earlier first crossing; the only years with several severe Queensland landfalls were La Niña years.", ["bom16"]),
        "mjo": ("up", "Active phase: formation ~2× in the west",
                "When the MJO's wet phase is over the region, cyclone formation west of 135°E is almost double its average and about four times its dry-phase rate (20 years of data, an OLR-based MJO index).", ["hall01"]),
    }),
    ("Marine heatwaves", {
        "elnino": ("mix", "Fewer off WA; NW and Tasman as it decays",
                   "El Niño lowers marine-heatwave risk off the west coast and NE Queensland, but decaying El Niño raises it on the North West Shelf and in the Tasman Sea in autumn.", ["gregory24"]),
        "lanina": ("up", "Ningaloo Niño off WA; NE Qld",
                   "La Niña speeds the Leeuwin Current and drives marine heatwaves off WA (Feb–Mar 2011: +2.7 °C); it also raises risk off NE Queensland in winter–spring.", ["feng13", "gregory24"]),
        "piod": ("down", "Fewer on the North West Shelf",
                 "Positive IOD reduces marine-heatwave likelihood on the North West Shelf in all seasons.", ["gregory24"]),
        "niod": ("up", "More on NW Shelf, winter–spring",
                 "Negative IOD strongly raises marine-heatwave risk on the North West Shelf in winter–spring, partly because it co-occurs with La Niña.", ["gregory24"]),
        "psam": ("mix", "Tasman and NE Qld, mostly La Niña's signal",
                 "Positive SAM goes with very high marine-heatwave hazard in the Tasman Sea and off NE Queensland, but mostly through its link to La Niña.", ["gregory24"]),
        "mjo": ("up", "Phases 6–7 Tasman and NE Qld, summer",
                "Summer phases 6–7 heat NE Queensland and the Tasman Sea; phases 2–3 give the strongest warming on the North West Shelf.", ["gregory24"]),
    }),
    ("Snow and frost", {
        "elnino": ("down", "Less alpine snow",
                   "El Niño years average about 35 cm less peak snow depth, with a season about two weeks shorter above 1 m.", ["bomsnow"]),
        "lanina": ("mix", "Wet but often too warm",
                   "La Niña is wet but can be warm enough for rain at altitude; seven of the past eight La Niña years (to 2020) had below-average peak snow.", ["bomsnow"]),
        "piod": ("down", "Less snow",
                 "Positive IOD goes with drier conditions and lower snow depths, especially alongside El Niño.", ["bomsnow"]),
        "niod": ("up", "Usually more snow",
                 "Negative IOD years have generally had above-average snow depths.", ["bomsnow"]),
        "psam": ("mix", "Less snow; more frost in winter",
                 "Peak snow depth averages almost 80 cm lower in positive than negative SAM years. High-SAM winters bring clear-sky frosts: hard frost almost twice as likely at Rutherglen.", ["bomsnow", "hendon07"]),
        "nsam": ("up", "More snow",
                 "Negative SAM years average about 240 cm peak snow depth, the strongest driver link to snow.", ["bomsnow"]),
        "mjo": ("up", "Phases 6–7 double cold winter nights, NE Qld",
                "In winter, cold nights more than double over north-east Queensland in phases 6–7.", ["marshall23"]),
    }),
    ("Dust", {
        "elnino": ("up", "More dust inland SE, following summer",
                   "Winter El Niño is followed 3–6 months later by more summer dust over the lee of the Great Dividing Range, the Barwon–Darling and the Riverina (2000–2019).", ["yu21"]),
        "mjo": ("up", "Phases 3–6 amplify El Niño's dust in SE",
                "MJO phases 3–6 strengthen El Niño's effect on dust, especially extreme events, in south-eastern Australia.", ["yu21"]),
    }),
    ("Coastal sea level", {
        "elnino": ("down", "Lower on north and west coasts",
                   "ENSO explains up to 60% of monthly sea-level variance on the north-west and west coasts, with anomalies up to ±20 cm. West-coast sea level tracks the Pacific trade winds, which weaken in El Niño.", ["holmes25", "feng13"]),
        "lanina": ("up", "Higher on north and west coasts",
                   "La Niña raises sea level on the north and west coasts: Fremantle was about 0.29 m above normal in Jan–Feb 2011.", ["feng13", "holmes25"]),
        "piod": ("mix", "Little effect once ENSO removed",
                 "Separated from ENSO, the IOD drives little coastal sea-level variability.", ["holmes25"]),
        "niod": ("mix", "Little effect once ENSO removed",
                 "Separated from ENSO, the IOD drives little coastal sea-level variability.", ["holmes25"]),
    }),
]
