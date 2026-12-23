"""Hakkında sayfası: sitenin arka planda neyi nasıl hesapladığı.

Sayılar elle yazılmaz, doğrudan koddan okunur (katalog, fn/overall.py, fn/ranking.py).
Böylece katsayı ya da ağırlık değişince Hakkında sayfası da kendiliğinden güncellenir.
"""
from sqlalchemy import text

from fn import approx, config
from fn import overall as OV
from fn import roles as RL
from fn import similar as SIM
from fn import uyum
from fn.features import FEATURES
from fn.leagues import LEAGUES
from fn.pipeline import fetch
from fn.positions import DETAILS, GROUPS, MIN_LINEUPS, MIN_STARTS
from fn.ranking import MIN_MINUTES, MINUTE_BANDS, TIE_WARN_PCT
from fn.stats_catalog import BY_KEY, SOURCE_NAMES, STATS
from fn.web import search as S
from fn.web import squad


def _name(key: str) -> str:
    st = BY_KEY.get(key)
    return st.name_tr if st else key


def formula_text(st) -> str:
    """Türetilen statın formülü, stat adlarıyla: "(İsabetli şut) / (Şut) × 100"."""
    f = st.formula
    parts = []
    for i, (k, c) in enumerate(f.num):
        sign = ("− " if c < 0 else "+ ") if i else ("−" if c < 0 else "")
        parts.append(f"{sign}{_name(k)}")
    text = " ".join(parts)
    if f.den:
        text = f"({text}) / ({' + '.join(_name(k) for k in f.den)})"
        if f.scale == 100:
            text += " × 100"
    return text


def seasons(conn) -> list[str]:
    """Sistemde verisi olan sezonlar, eskiden yeniye: ["2024/25"] (takvim yılı ligleri aynı sezona sayılır)."""
    if not S.table_ready(conn):
        return []
    return [f"{y}/{str(y + 1)[-2:]}" for (y,) in conn.execute(
        text("SELECT DISTINCT season_year FROM player_search ORDER BY season_year"))]


def about(conn=None) -> dict:
    derived = []
    for st in STATS:
        if st.source != "derived":
            continue
        derived.append(dict(
            key=st.key, name=st.name_tr, category=st.category,
            formula=formula_text(st) if st.formula else None,
            min_den=st.formula.min_den if st.formula and st.formula.den else None,
            note=st.note,
        ))
    sources: dict[str, int] = {}
    for st in STATS:
        label = SOURCE_NAMES.get(st.source, st.source)
        sources[label] = sources.get(label, 0) + 1

    def weights(table, positions=DETAILS):
        return {pos: [dict(stat=k, name=_name(k), weight=w) for k, w in sorted(ws.items(), key=lambda x: -x[1])]
                for pos in positions for ws in [table[pos]]}

    leagues = sorted(
        (dict(code=lg.code, name=lg.name, country=lg.country, tier=lg.tier,
              coef=OV.LEAGUE_COEF[lg.code], mult=OV.league_multiplier(lg.code)) for lg in LEAGUES),
        key=lambda x: -x["coef"])
    return dict(
        stats=dict(total=len(STATS), derived=derived, sources=sources),
        positions=dict(names=DETAILS, min_starts=MIN_STARTS, min_lineups=MIN_LINEUPS),
        fetch=dict(seasons=seasons(conn) if conn is not None else [], plan=list(fetch.SEASONS), budget=config.daily_request_budget(),
                   max_players=fetch.MAX_PAGE * 20, fill_fixtures=fetch.FILL_FIXTURES, fill_min=fetch.FILL_MIN_SQUADS),
        percentile=dict(min_minutes=MIN_MINUTES, bands=[b[2] for b in MINUTE_BANDS], tie_warn=TIE_WARN_PCT),
        similar=dict(min_coverage=SIM.MIN_COVERAGE, weights=weights(SIM.PROFILE_STATS)),
        home=[title for title, _, _ in S.HOME_LISTS],
        squad=dict(limit=squad.LIST_LIMIT),
        overall=dict(
            league_effect=OV.LEAGUE_EFFECT, bonus_top=OV.BONUS_TOP, bonus_max=OV.BONUS_MAX,
            full_coverage=OV.FULL_COVERAGE, min_weight_share=OV.MIN_WEIGHT_SHARE,
            season_weights=list(OV.SEASON_WEIGHTS),
            basic=weights(OV.WEIGHTS_BASIC), full=weights(OV.WEIGHTS_FULL),
            groups=weights(OV.WEIGHTS_BASIC, [g for g in GROUPS if g not in DETAILS]),
        ),
        leagues=leagues,
        roles=roles_about(),
        fit=dict(uyum.about(), enabled=FEATURES["fit"]["enabled"]),
    )


def _items(items) -> list[dict]:
    return [dict(name=_name(i.stat), weight=i.weight, ref=i.ref, unit=BY_KEY[i.stat].unit,
                 per90=BY_KEY[i.stat].per90 and not i.total, total=i.total, inverse=i.inverse,
                 source=SOURCE_NAMES.get(BY_KEY[i.stat].source, BY_KEY[i.stat].source))
            for i in items]


def roles_about() -> dict:
    """Rol ve rozetlerin tanımları (fn/roles.py): mevki mevki roller, stat ağırlıkları, referanslar."""
    groups = RL.by_detail()
    return dict(
        method=RL.method(),
        approx=approx.about(),
        positions=[dict(detail=d, group=RL.DETAIL_TO_GROUP[d],
                        roles=[dict(key=r.key, name=r.name, description=r.description, items=_items(r.items))
                               for r in groups.get(d, [])])
                   for d in RL.DETAILS],
        badges=[dict(key=b.key, name=b.name, description=b.description, warning=b.warning,
                     details=list(b.details or RL.DETAILS),
                     exclude_roles=[RL.BY_ROLE[k].name for k in b.exclude_roles],
                     requires=[dict(name=_name(s), min=n) for s, n in b.requires],
                     by_position=bool(b.refs), items=_items(b.items))
                for b in RL.BADGES],
    )
