"""İlk sürümdeki 28 lig.

`api_football_id` değerleri `python -m fn verify-leagues` komutuyla API'den
kontrol edilir; yanlış çıkan olursa burada düzeltilir.

`calendar_year`: sezonu takvim yılına göre oynanan ligler (Güney Amerika, Norveç).
API-Football'da sezon numarası, sezonun başladığı yıldır (2024/25 için 2024).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class League:
    code: str            # bizim kalıcı kodumuz, kaynaktan bağımsız
    name: str
    country: str
    tier: int            # 1 = birinci lig, 2 = ikinci lig
    api_football_id: int
    calendar_year: bool = False


LEAGUES: list[League] = [
    # 5 büyük lig ve 2. ligleri
    League("ENG1", "Premier League", "İngiltere", 1, 39),
    League("ENG2", "Championship", "İngiltere", 2, 40),
    League("ESP1", "La Liga", "İspanya", 1, 140),
    League("ESP2", "Segunda División", "İspanya", 2, 141),
    League("ITA1", "Serie A", "İtalya", 1, 135),
    League("ITA2", "Serie B", "İtalya", 2, 136),
    League("GER1", "Bundesliga", "Almanya", 1, 78),
    League("GER2", "2. Bundesliga", "Almanya", 2, 79),
    League("FRA1", "Ligue 1", "Fransa", 1, 61),
    League("FRA2", "Ligue 2", "Fransa", 2, 62),
    # Türkiye
    League("TUR1", "Süper Lig", "Türkiye", 1, 203),
    League("TUR2", "TFF 1. Lig", "Türkiye", 2, 204),
    # Avrupa birinci ligleri
    League("NED1", "Eredivisie", "Hollanda", 1, 88),
    League("POR1", "Primeira Liga", "Portekiz", 1, 94),
    League("BEL1", "Jupiler Pro League", "Belçika", 1, 144),
    League("SRB1", "Super Liga", "Sırbistan", 1, 286),
    League("CRO1", "HNL", "Hırvatistan", 1, 210),
    League("ROU1", "Liga I", "Romanya", 1, 283),
    League("RUS1", "Premier League", "Rusya", 1, 235),
    League("AUT1", "Bundesliga", "Avusturya", 1, 218),
    League("DEN1", "Superliga", "Danimarka", 1, 119),
    League("NOR1", "Eliteserien", "Norveç", 1, 103, calendar_year=True),
    League("SUI1", "Super League", "İsviçre", 1, 207),
    # Güney Amerika
    League("BRA1", "Série A", "Brezilya", 1, 71, calendar_year=True),
    League("ARG1", "Liga Profesional", "Arjantin", 1, 128, calendar_year=True),
    League("URU1", "Primera División", "Uruguay", 1, 268, calendar_year=True),
    League("ECU1", "Liga Pro", "Ekvador", 1, 242, calendar_year=True),
    League("COL1", "Primera A", "Kolombiya", 1, 239, calendar_year=True),
]

BY_CODE = {lg.code: lg for lg in LEAGUES}

assert len(LEAGUES) == 28, len(LEAGUES)
