# fn/data

| Dosya | Depoda | Kaynak | Nasıl üretilir |
| --- | --- | --- | --- |
| `approx_roles.json` | var | [StatsBomb Open Data](https://github.com/statsbomb/open-data) (2015/16) üzerinde kurulan formüllerin katsayıları; ham veri içermez | elde hazır |
| `positions.csv.gz`, `spots.csv.gz` | **yok** | [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) | `python tools/mevki_dosyasi.py <indirilen klasör>` |
| `keepers.csv.gz` | **yok** | FBref / Opta kaynaklı ölçümler | `python tools/kaleci_dosyasi.py <indirilen klasör>` |

Son üç dosya üçüncü taraf verisi olduğu için paylaşılmaz. Dosyalar yokken site çalışır: mevkiler
API-Football'un 4 grubuyla kalır, ayrıntılı mevkiye dayanan roller ve kaleci rolleri boş gelir, ilgili testler atlanır.
