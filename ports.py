"""
Oman's three main industrial ports: features and international partners / agreements,
plus Oman's trade agreements (they apply to goods exported through any Omani port).
Every item carries the source id of data/sources.csv.
"""

PORTS = {
    "Port of Duqm": {
        "zones": ["Duqm (SEZAD)"],
        "features": [
            ("2,200 m commercial quay and 18 m draft, able to handle all vessels", "S33"),
            ("Three main berths: commercial, government, and liquid & bulk", "S34"),
            ("5,000 ha of leasable industrial and logistics land inside SEZAD", "S34"),
            ("Fully integrated in the Special Economic Zone at Duqm (SEZAD)", "S33"),
            ("Nine berths, 14 jib cranes and two graving docks", "S49"),
        ],
        "partners": [
            ("🇧🇪 Belgium", "Port of Duqm Company is a 50/50 joint venture between ASYAD (Oman) and Consortium Antwerp Port",
             "S34"),
            ("🇧🇪 Belgium", "28-year concession (2014) for Consortium Antwerp Port to operate, develop and manage the port "
                           "and its industrial land", "S35"),
            ("🇨🇳 China", "Sino-Oman (Duqm) Industrial Park by Oman Wanfang: about USD 10.7 billion pledged in 2016",
             "S36"),
            ("🌏 Several countries", "Investment committed by China, India, Kuwait, the UAE, Qatar, Jordan and Lebanon "
                                    "estimated at over USD 14 billion", "S33"),
            ("🇸🇦 Saudi Arabia", "Aramco's trading arm agreed with OQ (2021) to explore feedstock supply to the Duqm "
                                "refinery", "S37"),
        ],
    },
    "Port of Sohar": {
        "zones": ["Sohar Freezone", "Sohar Industrial City (Madayn)", "Khazaen Economic City", "Al Rawdah Special Economic Zone",
                  "Al Buraimi Industrial City (Madayn)", "Ibri Industrial City (Madayn)", "Al Dhahirah Economic Zone (EZAD)",
                  "Rusayl Industrial City (Madayn)", "Samail Industrial City (Madayn)", "Muscat Airport Free Zone",
                  "Nizwa Industrial City (Madayn)", "Mahas Industrial City (Madayn)", "Sur Industrial City (Madayn)",
                  "Al Mudhaibi Industrial City (Madayn)", "Mainland (outside zones)"],
        "features": [
            ("Deep-sea port with an adjacent free zone, midway between Dubai and Muscat", "S38"),
            ("Deep-water jetties for the world's largest ships; container, dry bulk, liquid, gas and general-cargo terminals",
             "S50"),
            ("Three industrial clusters: logistics, petrochemicals and metals", "S40"),
            ("One of only a few bulk terminals in the world able to take Valemax ore carriers (400,000 t)", "S41"),
            ("Container services that used to call at Muscat were moved to Sohar", "S42"),
        ],
        "partners": [
            ("🇳🇱 Netherlands", "Managed by Sohar Industrial Port Company, a 50:50 joint venture between ASYAD (Oman) and "
                               "the Port of Rotterdam (MoU signed 2002)", "S38"),
            ("🇧🇷 Brazil", "Vale: USD 1.4 billion iron-ore pellet plant and distribution centre (agreement 2008 with the Omani "
                          "government and the Port of Rotterdam)", "S41"),
            ("🇭🇰 Hong Kong", "Hutchison Ports operates the container terminal", "S39"),
            ("🇳🇱 Netherlands", "C. Steinweg operates the general-cargo terminal; Advario runs liquid bulk", "S39"),
            ("🇮🇳 India / 🇫🇷 France", "Jindal Power & Steel, Larsen & Toubro and Air Liquide have plants in the port",
             "S40"),
        ],
    },
    "Port of Salalah": {
        "zones": ["Salalah Free Zone", "Raysut Industrial City (Madayn)", "Al Mazunah Free Zone"],
        "features": [
            ("Container terminal: 2.4 km quay, 7 berths with up to 18 m draft for the largest container ships", "S43"),
            ("Container capacity raised from 4.5 to 6.5 million TEU after a USD 300 million expansion", "S44"),
            ("General-cargo and liquid-bulk terminal: 20 Mt/y dry bulk and over 6 Mt/y liquid products", "S45"),
            ("Ranked the second most efficient container port in the world (2023)", "S43"),
            ("Next to the Salalah Free Zone and Al Mazunah Free Zone; away from the Strait of Hormuz", "S46"),
        ],
        "partners": [
            ("🇩🇰 Denmark", "APM Terminals (Maersk group) holds 30 % of Salalah Port Services under a concession "
                           "agreement and manages the terminals", "S43"),
            ("🇩🇰 🇩🇪 Denmark & Germany", "Hub of the Gemini Cooperation between Maersk and Hapag-Lloyd (from 2025)",
             "S44"),
            ("🇺🇸 United States", "Goods with 35 % value added in Oman qualify under the US-Oman FTA; the port is a "
                                 "US Secure Freight Initiative charter port", "S43"),
        ],
    },
}

# Oman's trade agreements: products made in Oman get lower or zero duty in these markets
TRADE_AGREEMENTS = [
    ("Gulf Cooperation Council customs union", "🇧🇭 🇰🇼 🇶🇦 🇸🇦 🇦🇪", "Goods", "Jan 2003", "S47"),
    ("Greater Arab Free Trade Area (GAFTA)", "16 Arab countries", "Goods", "Jan 1998", "S47"),
    ("US–Oman Free Trade Agreement", "🇺🇸", "Goods & services", "Jan 2009", "S47"),
    ("GCC–Singapore Free Trade Agreement", "🇸🇬", "Goods & services", "Sep 2013", "S47"),
    ("India–Oman Comprehensive Economic Partnership Agreement (CEPA)", "🇮🇳", "Goods, services, investment",
     "Signed 18 Dec 2025, in force 1 Jun 2026", "S48"),
]


def port_for_zone(zone):
    for name, d in PORTS.items():
        if zone in d["zones"]:
            return name
    return "Port of Sohar"


# ---------------------------------------------------------------------------
# Map data: port positions, partner countries (approximate city coordinates) and card details
# ---------------------------------------------------------------------------
PORT_XY = {"Port of Duqm": (19.65, 57.70), "Port of Sohar": (24.50, 56.61), "Port of Salalah": (16.95, 54.01)}
PORT_PHOTO = {"Port of Duqm": 1, "Port of Sohar": 2, "Port of Salalah": 3}
PORT_CHIPS = {
    "Port of Duqm": ["18 m draft", "2.2 km quay", "50/50 with Antwerp", "5,000 ha land"],
    "Port of Sohar": ["50/50 with Rotterdam", "Valemax-ready jetty", "3 industrial clusters"],
    "Port of Salalah": ["6.5 M TEU/y", "18 m draft", "2nd most efficient (2023)", "APM / Maersk 30 %"],
}
PARTNER_GEO = {
    "Port of Duqm": [("Belgium (Antwerp)", 51.22, 4.40), ("China", 39.90, 116.40), ("India", 28.61, 77.21),
                     ("Kuwait", 29.37, 47.98), ("UAE", 24.45, 54.38), ("Qatar", 25.29, 51.53),
                     ("Jordan", 31.95, 35.93), ("Lebanon", 33.89, 35.50), ("Saudi Arabia", 24.71, 46.68)],
    "Port of Sohar": [("Netherlands (Rotterdam)", 51.92, 4.48), ("Brazil (Vale)", -22.91, -43.17),
                      ("Hong Kong (Hutchison)", 22.32, 114.17), ("India (Jindal, L&T)", 19.08, 72.88),
                      ("France (Air Liquide)", 48.86, 2.35)],
    "Port of Salalah": [("Denmark (Maersk / APM)", 55.68, 12.57), ("Germany (Hapag-Lloyd)", 53.55, 9.99),
                        ("United States (FTA)", 38.90, -77.04)],
}
AGREEMENT_GEO = [("GCC: Bahrain", 26.07, 50.56), ("GCC: Kuwait", 29.37, 47.98), ("GCC: Qatar", 25.29, 51.53),
                 ("GCC: Saudi Arabia", 24.71, 46.68), ("GCC: UAE", 24.45, 54.38), ("GAFTA: Egypt", 30.04, 31.24),
                 ("GAFTA: Morocco", 34.02, -6.84), ("GAFTA: Jordan", 31.95, 35.93), ("US-Oman FTA", 38.90, -77.04),
                 ("GCC-Singapore FTA", 1.35, 103.82), ("India-Oman CEPA", 28.61, 77.21)]
MUSCAT = (23.59, 58.41)
