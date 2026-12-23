"""Hazır scout şablonları (altyapı; ekranda "Çok yakında").

Her şablon, filtre ekranına tek tıkla yüklenecek bir arama: mevki, yaş ve "en iyi %X"
sınırları. Şablonun sözlüğü filtre ekranının arama gövdesiyle (/api/search) aynı biçimde,
yani açıldığında ekrana doğrudan yüklenebilir.
"""
from fn.stats_catalog import BY_KEY


def _f(stat: str, top_max: int) -> dict:
    return dict(stat=stat, kind="top", min=None, max=top_max)


TEMPLATES: list[dict] = [
    dict(key="u21_box_to_box", name="U21 box-to-box", description="21 yaş altı, top taşıyan ve top kazanan orta saha.",
         query=dict(positions=["Orta saha"], age_max=21,
                    filters=[_f("progressive_carries", 30), _f("tackles_interceptions", 30), _f("touches_in_box", 40)])),
    dict(key="aerial_cb", name="Hava hakimi stoper", description="Hava toplarında havuzun en iyi %15'i.",
         query=dict(positions=["Stoper"], filters=[_f("aerials_won", 15), _f("aerial_win_pct", 25)])),
    dict(key="young_scorer", name="Golcü genç forvet", description="23 yaş altı, beklenen golü ve golü yüksek forvet.",
         query=dict(positions=["Santrafor"], age_max=23, filters=[_f("npxg", 20), _f("np_goals", 20)])),
    dict(key="creative_ten", name="Yaratıcı 10 numara", description="Pozisyon üretiminde en iyi %15-20.",
         query=dict(positions=["Merkez OS"], filters=[_f("sca", 15), _f("xa", 20), _f("key_passes", 20)])),
    dict(key="ball_winner", name="Top kazanan orta saha", description="Önde top kazanan, savunma aksiyonu yüksek.",
         query=dict(positions=["Defansif OS"], filters=[_f("high_recoveries", 20), _f("tackles_interceptions", 20)])),
    dict(key="dribbler_winger", name="Çalımcı kanat", description="Çalım ve topla ilerlemede öne çıkan kanat.",
         query=dict(positions=["Kanat"], filters=[_f("dribbles_completed", 15), _f("progressive_carries", 25)])),
    dict(key="sweeper_gk", name="Libero kaleci", description="Ceza sahası dışı müdahale ve uzun pasta iyi.",
         query=dict(positions=["Kaleci"], filters=[_f("sweeper_actions", 20), _f("long_ball_accuracy", 30)])),
]


def _check() -> None:
    for t in TEMPLATES:
        for f in t["query"]["filters"]:
            assert f["stat"] in BY_KEY and BY_KEY[f["stat"]].ranked, f"{t['key']}: {f['stat']}"


_check()


def status(available: set[str]) -> list[dict]:
    out = []
    for t in TEMPLATES:
        stats = [f["stat"] for f in t["query"]["filters"]]
        missing = [BY_KEY[s].name_tr for s in stats if s not in available]
        out.append(dict(**t, stats=[BY_KEY[s].name_tr for s in stats], missing=missing, ready=not missing))
    return out
