"""Komut satırı: `python -m fn <komut>`

Komutlar:
  init-db          Veritabanını ve tabloları oluşturur (bir kez).
  verify-leagues   28 ligin API'deki karşılığını kontrol eder (1 istek).
  plan SEZON [LİG ...]  Çekilecek ligleri sıraya koyar. Ör: plan 2024  veya  plan 2024 TUR1
  unplan SEZON     O sezonun bekleyen işlerini sıradan siler.
  fetch [--max N]  Sıradaki sayfaları çeker (günlük hak kadar, veya en fazla N istek).
  load [--all]     Arşivdeki yeni cevapları veritabanına işler (--all: hepsini baştan).
  build            Arama tablosunu (90 dk başına, en iyi %X, sıralama) yeniden üretir.
  daily            fetch + load + build: her gün otomatik çalışan komut.
  status           Ne kadar veri var, sırada ne bekliyor, bugün kaç istek harcandı.
  site [--port N]  Siteyi bilgisayarda açar (tarayıcıda http://127.0.0.1:8000).
"""
import argparse
import os
import sys
import time
from contextlib import contextmanager

from sqlalchemy import func, select


def _pid_alive(pid: int) -> bool:
    """Bu numaralı işlem hâlâ çalışıyor mu (Windows ve diğerleri)."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        handle = k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(handle, ctypes.byref(code))
        k32.CloseHandle(handle)
        return bool(ok) and code.value == 259          # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@contextmanager
def run_lock(max_age_hours: float = 3):
    """Aynı anda iki turun çalışmasını engeller (saatlik görev + elle çalıştırma).

    Kilit dosyasında turu çalıştıran işlemin numarası durur. O işlem artık yoksa (bilgisayar
    uykuya geçerken ya da pencere kapanınca yarıda kalan tur) kilit hemen kaldırılır."""
    from fn.config import ROOT
    path = ROOT / "data" / "calisiyor.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            pid = int(path.read_text().strip() or 0)
        except (OSError, ValueError):
            pid = 0
        stale = time.time() - path.stat().st_mtime > max_age_hours * 3600
        if stale or not _pid_alive(pid):
            path.unlink(missing_ok=True)   # yarıda kalmış eski kilit
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        yield False
        return
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    try:
        yield True
    finally:
        path.unlink(missing_ok=True)


def status() -> None:
    from fn import db
    from fn.pipeline.fetch import requests_used_today
    with db.session() as s:
        jobs = dict(s.execute(select(db.FetchJob.status, func.count()).group_by(db.FetchJob.status)).all())
        print(f"Sıradaki işler: bekleyen {jobs.get('pending', 0)}, biten {jobs.get('done', 0)}, "
              f"hatalı {jobs.get('failed', 0)}")
        print(f"Bugün harcanan istek: {requests_used_today(s)}")
        print(f"Oyuncu: {s.scalar(select(func.count()).select_from(db.Player))}, "
              f"oyuncu-sezon: {s.scalar(select(func.count()).select_from(db.PlayerSeason))}, "
              f"istatistik değeri: {s.scalar(select(func.count()).select_from(db.PlayerStat))}")
        rows = s.execute(
            select(db.League.code, db.League.name, db.Season.label, func.count(db.PlayerSeason.id))
            .join(db.Season, db.Season.league_id == db.League.id)
            .join(db.PlayerSeason, db.PlayerSeason.season_id == db.Season.id)
            .group_by(db.League.code, db.League.name, db.Season.label)
            .order_by(db.League.code)
        ).all()
        for code, name, label, n in rows:
            print(f"  {code:5} {name:22} {label:8} {n} oyuncu")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m fn", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db")
    sub.add_parser("verify-leagues")
    p = sub.add_parser("plan")
    p.add_argument("season", type=int)
    p.add_argument("leagues", nargs="*")
    p = sub.add_parser("unplan")
    p.add_argument("season", type=int)
    p = sub.add_parser("fetch")
    p.add_argument("--max", type=int)
    p = sub.add_parser("load")
    p.add_argument("--all", action="store_true")
    sub.add_parser("build")
    p = sub.add_parser("daily")
    p.add_argument("--max", type=int)
    sub.add_parser("status")
    p = sub.add_parser("site")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)

    from fn import db
    if args.cmd == "site":
        from fn.web import app
        app.run(port=args.port, open_browser=not args.no_browser)
        return 0
    if args.cmd == "init-db":
        db.init_db()
        print("Veritabanı hazır.")
        return 0
    db.init_db()  # her komutta tabloların var olduğundan emin ol (zararsız)

    from fn.pipeline import derive, fetch, load
    if args.cmd == "verify-leagues":
        return 1 if fetch.verify_leagues() else 0
    if args.cmd == "plan":
        n = fetch.plan(args.season, args.leagues or None)
        print(f"{n} lig sıraya eklendi.")
    elif args.cmd == "unplan":
        with db.session() as s:
            n = s.query(db.FetchJob).filter_by(season_year=args.season, status="pending").delete()
            s.commit()
        print(f"{n} bekleyen iş silindi.")
    elif args.cmd == "fetch":
        print(f"{fetch.run(args.max)} istek harcandı.")
    elif args.cmd == "load":
        load.run(reprocess=args.all)
    elif args.cmd == "build":
        derive.run()
    elif args.cmd == "daily":
        with run_lock() as ok:
            if not ok:
                print("Başka bir tur zaten çalışıyor, bu tur atlandı.")
                return 0
            from datetime import datetime
            print(f"--- {datetime.now():%Y-%m-%d %H:%M} ---")
            fetch.plan_seasons()
            print(f"{fetch.run(args.max)} istek harcandı.")
            load.run()
            derive.run()
    elif args.cmd == "status":
        status()
    return 0


if __name__ == "__main__":
    sys.exit(main())
