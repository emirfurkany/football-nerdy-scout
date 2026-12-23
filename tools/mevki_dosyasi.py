"""fn/data/positions.csv.gz ve spots.csv.gz dosyalarını üretir (elle, veri seti yenilenince bir kez çalıştırılır).

Kaynak: https://github.com/dcaribou/transfermarkt-datasets (CC0). İndirme adresi:
https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/<tablo>.csv.gz
Gerekli tablolar: players, games, game_lineups (yaklaşık 135 MB).

Kullanım:  python tools/mevki_dosyasi.py <indirilen dosyaların klasörü>

Çıktı: oyuncu başına bir satır; ad, doğum tarihi, profil mevkisi, ayak ve sezon sezon hangi mevkide
kaç maça ilk 11'de başladığı. spots.csv.gz aynı sayımı sahadaki tam yerle (10 numara, sol kanat, üçlüde
stoper...) tutar; yaklaşık roller (fn/approx.py) kullanır. "E2024" = Temmuz 2024 - Haziran 2025, "C2024" = Ocak - Aralık 2024.
"""
import csv
import gzip
import io
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fn.approx import FIRST_SPOT_YEAR, SPOTS_FILE, spot_code  # noqa: E402
from fn.positions import DATA_FILE, FIELDS, from_transfermarkt  # noqa: E402


def read(folder: Path, name: str):
    with gzip.open(folder / f"{name}.csv.gz", "rt", encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


def main(folder: Path) -> None:
    formation = {}
    for g in read(folder, "games"):
        formation[(g["game_id"], g["home_club_id"])] = g["home_club_formation"]
        formation[(g["game_id"], g["away_club_id"])] = g["away_club_formation"]

    players = {p["player_id"]: p for p in read(folder, "players")}
    main_pos = {pid: from_transfermarkt(p["sub_position"]) for pid, p in players.items()}

    counts: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    spots: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    for r in read(folder, "game_lineups"):
        pid = r["player_id"]
        if r["type"] != "starting_lineup" or pid not in players:
            continue
        pos = from_transfermarkt(r["position"], formation.get((r["game_id"], r["club_id"])), main_pos[pid])
        if pos is None:
            continue
        year, month = int(r["date"][:4]), int(r["date"][5:7])
        counts[pid][f"E{year if month >= 7 else year - 1}"][pos] += 1
        counts[pid][f"C{year}"][pos] += 1
        code = spot_code(r["position"], formation.get((r["game_id"], r["club_id"])))
        if code and year >= FIRST_SPOT_YEAR:
            spots[pid][f"E{year if month >= 7 else year - 1}"][code] += 1
            spots[pid][f"C{year}"][code] += 1

    rows = [[pid, p["name"], p["date_of_birth"][:10], main_pos[pid] or "", p["foot"], p["height_in_cm"],
             _seasons(counts[pid])] for pid, p in sorted(players.items(), key=lambda x: int(x[0]))]
    _write(DATA_FILE, FIELDS, rows)
    _write(SPOTS_FILE, ["tm_id", "seasons"], [[pid, _seasons(spots[pid])] for pid in sorted(spots, key=int)])


def _seasons(by_season: dict[str, Counter]) -> str:
    return ";".join(f"{s}:" + ",".join(f"{k}={n}" for k, n in c.most_common()) for s, c in sorted(by_season.items()))


def _write(path: Path, header: list[str], rows: list[list]) -> None:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(gzip.compress(buf.getvalue().encode("utf-8"), 9, mtime=0))
    print(f"{path}: {len(rows)} oyuncu, {path.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
