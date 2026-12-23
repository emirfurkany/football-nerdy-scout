"""Rol ve rozet etiketleri (archetype): oyuncunun kendi statlarına göre, şeffaf puanlama.

Yöntem (ayrıntı: Hakkında sayfası):
  * Her rolün statlarına ağırlık verilir (toplam %100). Her statın sabit bir referans değeri var:
    o değere ulaşan oyuncu o statta 100 puan alır, yarısında 50 (üstü 100'de kalır, eksi değer 0).
    Referanslar diğer oyunculara göre değişmez; oyuncu başkalarıyla değil kendi profiliyle etiketlenir.
  * "Ters" statlarda (az olması iyi, ör. çalımlanma) referans ve altı 100 puan, 2 katı ve üstü 0 puan.
  * Rol puanı = stat puanlarının ağırlıklı ortalaması. Oyuncunun rolü = kendi mevkisindeki en yüksek
    puanlı rol. İkinci rol 10 puandan az gerideyse "hibrit" (ör. Sprinter / Oyun kurucu).
  * İki etiket: sezon rolü (seçili sezon) ve kariyer rolü (o mevkideki bütün sezonlar toplanıp 90 dk'ya
    çevrilir; en az 2 sezon ve 1.800 dk). İkisi farklıysa "farklı kullanılıyor".
  * Sezon rolü en az 900 dk ister; 450-900 dk "az süre" uyarısıyla verilir, 450 altına verilmez.
  * Rozetler rolden bağımsızdır: puan 70 ve üstüyse verilir, oyuncu birkaç tane alabilir. Onlar da
    hem sezon hem kariyer için ayrı hesaplanır.

Mevki: roller 7 mevkiye göredir (`detail`, bkz. fn/positions.py). Ayrıntılı mevkisi henüz bilinmeyen
oyuncu (ör. sadece "Defans") grubundaki bütün rollerle puanlanır (stoper + bek) ve en yüksek puanlı
rol kazanır.

Rolleri ayıran statların çoğu ücretli kaynaklardan (olay ve takip verisi) gelecek. Veri gelene kadar
roller eldeki statlardan YAKLAŞIK hesaplanır (fn/approx.py) ve ekranda "yaklaşık" diye işaretlenir. Rozetler
tahmin edilmez, sadece gerçek statı olanlar verilir.
"""
from collections import defaultdict
from dataclasses import dataclass, field

from fn import approx
from fn.positions import DETAIL_TO_GROUP, DETAILS
from fn.stats_catalog import BY_KEY, STATS

OUTFIELD = tuple(d for d in DETAILS if d != "Kaleci")

MIN_MINUTES = 900            # sezon rolü için
LOW_MINUTES = 450            # 450-900 dk: rol verilir ama "az süre" uyarısıyla
CAREER_MIN_SEASONS = 2
CAREER_MIN_MINUTES = 1800
HYBRID_GAP = 10              # ikinci rol bu kadar puandan az gerideyse hibrit
BADGE_MIN = 70               # rozet için en az puan
MIN_COVERAGE = 0.7           # rol ağırlığının en az bu kadarı veriliyse puan hesaplanır


@dataclass(frozen=True)
class I:
    """Bir rol/rozet kalemi: stat, ağırlık (%), 100 puan referansı."""
    stat: str
    weight: int
    ref: float | None            # None: referans henüz veriyle ayarlanacak (kalem hesaba girmez)
    inverse: bool = False        # az olması iyi
    total: bool = False          # 90 dk yerine sezon toplamı (ör. kırmızı kart)


@dataclass(frozen=True)
class Role:
    key: str
    name: str
    detail: str                  # 7 mevkili yapıdaki mevki
    description: str
    items: tuple[I, ...]

    @property
    def group(self) -> str:
        return DETAIL_TO_GROUP[self.detail]

    @property
    def stats(self) -> list[str]:
        return [i.stat for i in self.items]


@dataclass(frozen=True)
class Badge:
    key: str
    name: str
    description: str
    items: tuple[I, ...]
    details: tuple[str, ...] | None = None          # None: her mevki
    exclude_roles: tuple[str, ...] = ()             # bu rolü alan oyuncuya verilmez
    requires: tuple[tuple[str, float], ...] = ()    # sezon toplamı şartı, ör. en az 3 penaltı
    refs: dict = field(default_factory=dict)        # mevkiye göre referans: {mevki: {stat: ref}}
    warning: bool = False                           # uyarı rozeti (ör. kart riski)

    @property
    def stats(self) -> list[str]:
        return [i.stat for i in self.items]


ROLES: list[Role] = [
    Role('gk_line', 'Çizgi kalecisi', 'Kaleci',
         'Kalesinde kalıp şut durdurmada öne çıkan, refleks kalecisi.',
         (I('psxg_minus_conceded', 35, 0.2),
           I('save_pct', 20, 78),
           I('saves_inside_box', 15, 2.5),
           I('one_v_one_save_pct', 10, 40),
           I('gk_action_distance', 10, 10, inverse=True),
           I('penalty_save_pct', 5, 30),
           I('crosses_stopped_pct', 5, 5, inverse=True))),
    Role('gk_sweeper', 'Libero kalecisi', 'Kaleci',
         'Ceza sahası dışına çıkıp savunmanın arkasını süpüren.',
         (I('sweeper_actions', 40, 1.5),
           I('gk_action_distance', 30, 17),
           I('gk_avg_position', 15, 18),
           I('one_v_one_save_pct', 15, 40))),
    Role('gk_box_commander', 'Ceza sahası hakimi', 'Kaleci',
         'Ortalarda ve duran toplarda kalesinden çıkıp topu alan, ceza sahasına hükmeden.',
         (I('crosses_stopped_pct', 40, 12),
           I('crosses_stopped', 25, 1.2),
           I('set_piece_goals_conceded', 20, 0.15, inverse=True),
           I('crosses_caught_pct', 15, 60))),
    Role('gk_playmaker', 'Oyun kurucu kaleci', 'Kaleci',
         'Ayağıyla oyunu kuran, kısa paslarla geriden çıkan.',
         (I('passes', 20, 35),
           I('progressive_passes', 20, 1.5),
           I('long_ball_accuracy', 15, 55),
           I('accurate_passes', 15, 30),
           I('pass_accuracy_under_pressure', 15, 85),
           I('short_goal_kick_pct', 15, 70))),
    Role('cb_playmaker', 'Oyun kurucu stoper', 'Stoper',
         'Geriden pasla ve taşımayla oyunu ileri taşıyan.',
         (I('progressive_passes', 25, 6),
           I('line_breaking_passes', 20, 8),
           I('long_ball_accuracy', 15, 65),
           I('pass_accuracy_under_pressure', 15, 88),
           I('progressive_carries', 15, 2),
           I('passes_final_third', 10, 4))),
    Role('cb_aerial', 'Hava hakimi', 'Stoper',
         'Hava toplarında ve uzaklaştırmada baskın.',
         (I('aerials_won', 35, 5),
           I('aerial_win_pct', 25, 75),
           I('clearances', 20, 7),
           I('blocks', 10, 1.5),
           I('headed_shots', 10, 0.6))),
    Role('cb_aggressive', 'Agresif stoper', 'Stoper',
         'İkiliden baskı için öne kırılan, topu önde kazanan.',
         (I('high_recoveries', 25, 1.5),
           I('tackles', 20, 2.5),
           I('def_action_height', 15, 40),
           I('pressures', 15, 12),
           I('duel_success', 10, 65),
           I('duels_won', 5, 7),
           I('partner_depth', 5, 5),
           I('position_spread', 5, None))),
    Role('cb_cover', 'Denge stoperi', 'Stoper',
         'Partneri öne kırılınca arkada dengede kalan, savunmayı yöneten.',
         (I('interceptions', 25, 1.8),
           I('clearances', 15, 6),
           I('dribbled_past', 15, 0.3, inverse=True),
           I('def_action_height', 10, 25, inverse=True),
           I('blocks', 10, 1.5),
           I('errors_lead_to_goal', 10, 0.02, inverse=True),
           I('partner_depth_behind', 5, 3),
           I('fouls_committed', 5, 0.8, inverse=True),
           I('captain_rate', 5, 50))),
    Role('cb_wide', 'Üçlüde yan stoper', 'Stoper',
         'Üçlü savunmanın sağında ya da solunda oynayan; geniş duran, topu taşıyan, '
         'kanatta öne çıkıp savunan, zaman zaman bindiren.',
         (I('progressive_carries', 20, 3),
           I('width', 15, 18),
           I('progressive_passes', 15, 5),
           I('def_action_height', 10, 35),
           I('duels_won', 10, 6),
           I('tackles', 10, 2),
           I('passes_final_third', 10, 3),
           I('accurate_crosses', 5, 0.5),
           I('passes_penalty_area', 5, 1))),
    Role('fb_overlap', 'Bindiren bek', 'Bek',
         'Kanattan bindirip orta yapan klasik hücumcu bek.',
         (I('accurate_crosses', 20, 1.5),
           I('carries_final_third', 20, 3),
           I('progressive_carries', 10, 4),
           I('hi_sprints', 10, 25),
           I('xa', 10, 0.15),
           I('passes_penalty_area', 10, 2),
           I('relative_depth', 10, 25),
           I('cross_accuracy', 5, 30),
           I('width', 5, 30))),
    Role('fb_wingback', 'Kanat bek', 'Bek',
         'Neredeyse kanat gibi oynayan, ceza sahasına girip şut ve asist arayan bek.',
         (I('touches_in_box', 20, 4),
           I('dribbles_completed', 15, 1.5),
           I('progressive_carries', 15, 4.5),
           I('npxg', 10, 0.12),
           I('shots', 10, 1.2),
           I('xa', 10, 0.2),
           I('relative_depth', 10, 35),
           I('carries_penalty_area', 5, 1.2),
           I('hi_sprints', 5, 25))),
    Role('fb_inverted', 'İçe kat eden bek', 'Bek',
         'Topla oyundayken orta sahaya kayıp pas trafiğine katılan bek.',
         (I('progressive_passes', 20, 6),
           I('passes', 15, 60),
           I('pass_accuracy_under_pressure', 15, 88),
           I('line_breaking_passes', 15, 6),
           I('width', 15, 15, inverse=True),
           I('touches', 10, 80),
           I('pass_accuracy', 5, 88),
           I('ball_losses', 5, 8, inverse=True))),
    Role('fb_defensive', 'Savunmacı bek', 'Bek',
         'Önce savunan, kanadını kapatan, az çalım yiyen bek.',
         (I('tackles_interceptions', 25, 4),
           I('duel_success', 20, 62),
           I('dribbled_past', 15, 0.5, inverse=True),
           I('aerials_won', 10, 2),
           I('blocks', 10, 1.2),
           I('relative_depth', 10, 10, inverse=True),
           I('clearances', 5, 3),
           I('fouls_committed', 5, 1, inverse=True))),
    Role('fb_tucked', 'Stoperleşen bek', 'Bek',
         'Topla oyunda öne çıkmayıp stoperlerin hizasında kalan, üçlü savunmaya dönüşen, '
         'sağlam savunan bek.',
         (I('relative_depth', 20, 5, inverse=True),
           I('aerials_won', 15, 2.5),
           I('duel_success', 15, 62),
           I('tackles_interceptions', 10, 4),
           I('width', 10, 22, inverse=True),
           I('progressive_passes', 10, 4),
           I('passes', 10, 50),
           I('clearances', 5, 4),
           I('blocks', 5, 1.2))),
    Role('dm_destroyer', 'Top kesici', 'Defansif OS',
         'Top kazanıp rakibin oyununu bozan, ikili mücadelede sert, geniş alan tarayan.',
         (I('tackles_interceptions', 25, 5),
           I('recoveries', 20, 9),
           I('duel_success', 15, 60),
           I('pressures', 15, 18),
           I('high_recoveries', 10, 2),
           I('position_spread', 10, None),
           I('blocks', 5, 1.5))),
    Role('dm_deep_playmaker', 'Derin oyun kurucu', 'Defansif OS',
         'Oyunu geriden kuran, topu almak için derine inen 6 numara.',
         (I('progressive_passes', 25, 8),
           I('line_breaking_passes', 20, 10),
           I('passes', 15, 70),
           I('pass_accuracy_under_pressure', 15, 88),
           I('long_ball_accuracy', 10, 65),
           I('relative_depth', 10, 5, inverse=True),
           I('progressive_pass_distance', 5, 350))),
    Role('dm_anchor', 'Çapa', 'Defansif OS',
         'Yerini bozmayan, savunmanın önünde perde olan, sade ve hatasız oynayan.',
         (I('interceptions', 25, 2),
           I('pass_accuracy', 15, 90),
           I('aerials_won', 15, 3),
           I('ball_losses', 15, 5, inverse=True),
           I('position_spread', 10, None, inverse=True),
           I('blocks', 10, 1.5),
           I('relative_depth', 5, 8, inverse=True),
           I('clearances', 5, 3))),
    Role('cm_box_to_box', 'Box-to-box', 'Merkez OS',
         'İki ceza sahası arasında koşan, top taşıyıp top kazanan, geniş alan tarayan.',
         (I('tackles_interceptions', 20, 3.5),
           I('progressive_carries', 15, 3),
           I('hi_sprints', 15, 20),
           I('position_spread', 15, None),
           I('touches_in_box', 10, 3),
           I('high_recoveries', 10, 1.5),
           I('shots', 10, 1.5),
           I('progressive_passes', 5, 5))),
    Role('cm_playmaker', 'Oyun kurucu orta saha', 'Merkez OS',
         'Pas bağlantılarını kuran, oyunun demlenmesini ve temposunu yöneten, ileri pas atan.',
         (I('progressive_passes', 25, 8),
           I('line_breaking_passes', 20, 9),
           I('passes', 15, 65),
           I('key_passes', 15, 2),
           I('pass_accuracy_under_pressure', 10, 88),
           I('touches', 10, 80),
           I('xa', 5, 0.15))),
    Role('cm_attacking8', 'Hücumcu 8', 'Merkez OS',
         'Topu ön bölgede alan, kale odaklı; topsuz oyunda 8 numara yerine dönüp savunmaya katkı veren.',
         (I('progressive_passes_received', 15, 6),
           I('touches_in_box', 15, 4),
           I('npxg', 15, 0.2),
           I('sca', 10, 4),
           I('shots', 10, 2),
           I('pressures', 10, 15),
           I('tackles_interceptions', 10, 2.5),
           I('relative_depth', 10, 30),
           I('carries_penalty_area', 5, 1))),
    Role('cm_ten', '10 numara', 'Merkez OS',
         "4-2-3-1'deki klasik 10: forvetin arkasında topu alıp oyunu son bölgede kuran, "
         "topsuz oyunda geri dönmeyen.",
         (I('sca', 25, 5),
           I('xa', 15, 0.25),
           I('key_passes', 15, 2.5),
           I('passes_penalty_area', 10, 2.5),
           I('dribbles_completed', 10, 1.5),
           I('relative_depth', 10, 35),
           I('defensive_actions', 10, 2.5, inverse=True),
           I('npxg', 5, 0.25))),
    Role('w_sprinter', 'Sprinter kanat', 'Kanat',
         'Hızıyla boşluğa koşan, topu çalımla ileri taşıyan kanat.',
         (I('hi_sprints', 28, 30),
           I('progressive_carries', 22, 6),
           I('dribbles_completed', 18, 3),
           I('carries_penalty_area', 10, 2.5),
           I('progressive_passes_received', 8, 10),
           I('dribble_success', 8, 60),
           I('fouls_drawn', 6, 2.5))),
    Role('w_playmaker', 'Oyun kurucu kanat', 'Kanat',
         'Kanattan oyunu yönlendiren, pozisyon üreten kanat.',
         (I('key_passes', 28, 3),
           I('line_breaking_passes', 20, 6),
           I('ground_assists', 15, 0.35),
           I('accurate_passes', 12, 45),
           I('xa', 10, 0.3),
           I('passes_final_third', 8, 5),
           I('through_balls_won', 7, 0.5))),
    Role('w_inside_forward', 'Forvetleşen kanat', 'Kanat',
         'İçe kat edip ceza sahasında gol arayan kanat.',
         (I('touches_in_box', 30, 9),
           I('np_goals', 25, 0.6),
           I('shots_on_target', 15, 1.5),
           I('npxg', 15, 0.5),
           I('xg_per_shot', 8, 0.15),
           I('shots', 7, 3.5))),
    Role('st_target', 'Hedef forvet', 'Santrafor',
         'Hava toplarında ve sırtı dönük oyunda güçlü, topu tutup arkadaşlarına indiren.',
         (I('aerials_won', 30, 6),
           I('aerial_win_pct', 15, 55),
           I('duels_won', 15, 9),
           I('headed_passes', 10, 1.5),
           I('headed_goals', 10, 0.15),
           I('fouls_drawn', 10, 2),
           I('width', 10, 8, inverse=True))),
    Role('st_poacher', 'Bitirici', 'Santrafor',
         'Ceza sahasında az pozisyonla çok gol atan, oyuna az katılan.',
         (I('npxg', 25, 0.55),
           I('np_goals', 25, 0.6),
           I('touches_in_box', 20, 8),
           I('xg_per_shot', 15, 0.18),
           I('goals_minus_xg', 10, 0.1),
           I('touches', 5, 25, inverse=True))),
    Role('st_false9', 'Düşen forvet (sahte 9)', 'Santrafor',
         'Orta sahaya gelip topu alan, oyuna katılan, pozisyon hazırlayan.',
         (I('touches', 20, 45),
           I('key_passes', 15, 2),
           I('xa', 15, 0.15),
           I('sca', 15, 4),
           I('relative_depth', 15, 35, inverse=True),
           I('line_breaking_passes', 10, 4),
           I('progressive_carries', 10, 3))),
    Role('st_runner', 'Derinlik forveti', 'Santrafor',
         'Savunmanın arkasına koşan, hızıyla boşluğu kullanan.',
         (I('progressive_passes_received', 25, 10),
           I('hi_sprints', 20, 25),
           I('touches_in_box', 15, 7),
           I('npxg', 15, 0.45),
           I('relative_depth', 10, 45),
           I('xg_per_shot', 10, 0.15),
           I('offsides', 5, 0.8))),
]

BADGES: list[Badge] = [
    Badge('presser', 'Presçi',
          'Rakibe önde baskı yapıp topu geri kazanan.',
          (I('pressures', 40, 20),
           I('high_recoveries', 30, 2),
           I('pressure_success', 15, 30),
           I('counterpress_recoveries', 15, 1.5)),
          details=OUTFIELD),
    Badge('tracker', 'Takipçi',
          'Top kaybında kendi yarı sahasına dönüp beki ya da koşucuyu takip eden.',
          (I('def_actions_own_half', 30, 2.5),
           I('defensive_hi_runs', 25, 10),
           I('tackles_interceptions', 20, 2),
           I('duels_won_own_third', 15, 1.5),
           I('dribbled_past', 10, 0.8, inverse=True)),
          details=('Kanat', 'Merkez OS')),
    Badge('set_piece', 'Duran top uzmanı',
          'Korner ve serbest vuruşlardan pozisyon ve gol üreten.',
          (I('set_piece_chances', 45, 1),
           I('set_piece_assists', 25, 0.1),
           I('direct_fk_on_target_pct', 20, 40),
           I('set_piece_cross_accuracy', 10, 35)),
          details=OUTFIELD),
    Badge('long_shot', 'Uzaktan şutör',
          'Ceza sahası dışından tehlikeli şut çeken.',
          (I('outbox_shots', 35, 1.5),
           I('outbox_goals', 35, 0.08),
           I('outbox_shot_accuracy', 30, 40)),
          details=OUTFIELD),
    Badge('penalty_taker', 'Penaltıcı',
          'Penaltı kullanan ve atan. Sezonda en az 3 penaltı şartı.',
          (I('penalty_success', 70, 90),
           I('penalties_taken', 30, 0.15)),
          details=OUTFIELD,
          requires=(('penalties_taken', 3),)),
    Badge('aerial', 'Hava gücü',
          'Mevkisine göre hava toplarında belirgin şekilde güçlü.',
          (I('aerials_won', 50, 3),
           I('aerial_win_pct', 50, 55)),
          details=('Bek', 'Defansif OS', 'Merkez OS', 'Kanat', 'Santrafor'),
          exclude_roles=('st_target',)),
    Badge('two_footed', 'İki ayaklı',
          'Zayıf ayağını da rahatça kullanan.',
          (I('weak_foot_pass_pct', 50, 30),
           I('weak_foot_shot_pct', 30, 30),
           I('weak_foot_goal_pct', 20, 25)),
          details=OUTFIELD),
    Badge('press_resistant', 'Baskıya dayanıklı',
          'Baskı altında topu kaybetmeyen, sakin kalan.',
          (I('pass_accuracy_under_pressure', 50, 85),
           I('ball_losses', 30, None, inverse=True),
           I('fouls_drawn', 20, 2)),
          details=OUTFIELD,
          refs={d: {"ball_losses": n} for d, n in (("Stoper", 4), ("Bek", 6), ("Defansif OS", 6),
                                                    ("Merkez OS", 7), ("Kanat", 10), ("Santrafor", 10))}),
    Badge('iron_man', 'Demir adam',
          'Sezon boyunca neredeyse hiç maç kaçırmayan.',
          (I('minutes_share', 60, 90),
           I('start_rate', 40, 95))),
    Badge('card_risk', 'Kart riski',
          'Sık kart gören, sert oynayan. Diğer rozetlerden farklı olarak bir uyarıdır.',
          (I('yellow_cards', 50, 0.35),
           I('fouls_committed', 30, 2.5),
           I('red_cards', 20, 1, total=True)),
          warning=True),
    Badge('engine', 'Pil',
          '90 dakika boyunca durmadan koşan, maçın sonunda da temposu düşmeyen.',
          (I('distance_km', 35, 12),
           I('hi_distance_km', 25, 1),
           I('late_running_ratio', 20, 95),
           I('position_spread', 10, None),
           I('hi_sprints', 10, 20)),
          details=('Defansif OS', 'Merkez OS')),
]

BY_ROLE = {r.key: r for r in ROLES}
BY_BADGE = {b.key: b for b in BADGES}


def _check() -> None:
    assert len(BY_ROLE) == len(ROLES) and len(BY_BADGE) == len(BADGES)
    for x in [*ROLES, *BADGES]:
        assert sum(i.weight for i in x.items) == 100, f"{x.key}: ağırlıklar %100 değil"
        for i in x.items:
            assert i.stat in BY_KEY, f"{x.key}: {i.stat} katalogda yok"
            assert i.ref is None or i.ref > 0, f"{x.key}: {i.stat} referansı"
    for r in ROLES:
        assert r.detail in DETAIL_TO_GROUP
    for b in BADGES:
        assert all(d in DETAIL_TO_GROUP for d in (b.details or ()))
        assert all(e in BY_ROLE for e in b.exclude_roles)


_check()


# ---------------------------------------------------------------- puanlama

def point(value: float | None, ref: float | None, inverse: bool = False) -> float | None:
    """Tek stat puanı (0-100)."""
    if value is None or ref is None:
        return None
    if inverse:
        if value <= ref:
            return 100.0
        return max(0.0, (2 * ref - value) / ref * 100)
    return min(100.0, max(0.0, value / ref * 100))


def stat_value(row: dict, item: I) -> float | None:
    """Satırdan kalemin değeri: 90 dk hali olan statlarda 90 dk değeri, diğerlerinde sezon değeri."""
    st = BY_KEY[item.stat]
    if st.per90 and not item.total:
        return row.get(f"{item.stat}_p90")
    v = row.get(item.stat)
    # Referansı "sezonda kaç tane" olan kalem (ör. kırmızı kart): kariyerde sezon başına ortalama
    return v / row["seasons"] if item.total and v is not None and row.get("seasons") else v


def score(row: dict, items: tuple[I, ...], refs: dict | None = None) -> dict:
    """Ağırlıklı puan ve dökümü.

    Verisi ya da referansı olmayan kalemin ağırlığı diğerlerine dağıtılır; ağırlığın MIN_COVERAGE'dan
    azı hesaplanabiliyorsa puan verilmez.
    """
    parts, total_w, acc = [], 0, 0.0
    for it in items:
        ref = (refs or {}).get(it.stat, it.ref)
        v = stat_value(row, it)
        pt = point(v, ref, it.inverse)
        parts.append(dict(stat=it.stat, name=BY_KEY[it.stat].name_tr, weight=it.weight, ref=ref,
                          inverse=it.inverse, value=v, point=None if pt is None else round(pt, 1)))
        if pt is not None:
            total_w += it.weight
            acc += it.weight * pt
    coverage = total_w / 100
    value = round(acc / total_w, 1) if total_w and coverage >= MIN_COVERAGE else None
    return dict(score=value, coverage=round(coverage, 2), parts=parts)


def _detail(position: str | None, detail: str | None) -> str | None:
    """7 mevkiden biri biliniyorsa o; sadece 4'lü grup biliniyorsa None."""
    return detail or (position if position in DETAIL_TO_GROUP else None)


def roles_for(position: str | None, detail: str | None = None) -> list[Role]:
    detail = _detail(position, detail)
    if detail:
        return [r for r in ROLES if r.detail == detail]
    return [r for r in ROLES if r.group == position]


def minutes_status(minutes: float | None) -> str:
    m = minutes or 0
    if m >= MIN_MINUTES:
        return "ok"
    if m >= LOW_MINUTES:
        return "az_sure"
    return "yetersiz_sure"


def assign(row: dict, detail: str | None = None) -> dict:
    """Bir sezon satırına rol: en yüksek puanlı rol, varsa hibrit ve bütün rollerin puanı.

    Rolleri ayıran statların gerçeği yoksa sonuç yaklaşıktır (approx=True, bkz. fn/approx.py).
    """
    position = row.get("position")
    status = minutes_status(row.get("minutes"))
    scored = []
    for r in roles_for(position, detail):
        s = score(row, r.items)
        scored.append(dict(key=r.key, name=r.name, detail=r.detail, score=s["score"],
                           coverage=s["coverage"], parts=s["parts"]))
    ranked = sorted([x for x in scored if x["score"] is not None], key=lambda x: -x["score"])
    guessed = False
    if not ranked and (guess := approx.ranked(row, _detail(position, detail))):
        scored = ranked = guess
        guessed = True
    out = dict(status=status, role=None, hybrid=None, scores=scored, approx=guessed, note=None)
    if status == "yetersiz_sure":
        return out
    if not ranked:
        out["status"] = "veri_yok"
        return out
    out["role"] = {k: ranked[0][k] for k in ("key", "name", "detail", "score")}
    if len(ranked) > 1 and ranked[0]["score"] - ranked[1]["score"] < HYBRID_GAP:
        out["hybrid"] = {k: ranked[1][k] for k in ("key", "name", "detail", "score")}
    if guessed:
        out["note"] = approx.wing_note(row, out["role"]["key"])
    return out


def label(result: dict) -> str | None:
    """Ekrandaki etiket: "Sprinter kanat" ya da hibritse "Sprinter kanat / Oyun kurucu kanat"."""
    if not result.get("role"):
        return None
    if result.get("hybrid"):
        return f"{result['role']['name']} / {result['hybrid']['name']}"
    return result["role"]["name"]


def badge_eligible(b: Badge, position: str | None, detail: str | None, role_key: str | None) -> bool:
    if role_key and role_key in b.exclude_roles:
        return False
    if b.details is None:
        return True
    detail = _detail(position, detail)
    if detail:
        return detail in b.details
    return any(DETAIL_TO_GROUP[d] == position for d in b.details)


def badges(row: dict, detail: str | None = None, role_key: str | None = None) -> list[dict]:
    """Oyuncunun aldığı rozetler. Ayrıntılı mevki bilinmiyorsa ana rolün mevkisi kullanılır."""
    if minutes_status(row.get("minutes")) == "yetersiz_sure":
        return []
    detail = _detail(row.get("position"), detail)
    if role_key and not detail:
        detail = BY_ROLE[role_key].detail
    out = []
    for b in BADGES:
        if not badge_eligible(b, row.get("position"), detail, role_key):
            continue
        if any((row.get(s) or 0) < n for s, n in b.requires):
            continue
        s = score(row, b.items, b.refs.get(detail) if detail else None)
        if s["score"] is not None and s["score"] >= BADGE_MIN:
            out.append(dict(key=b.key, name=b.name, score=s["score"], warning=b.warning))
    return sorted(out, key=lambda x: (x["warning"], -x["score"]))


# ---------------------------------------------------------------- kariyer

def career_row(rows: list[dict]) -> dict | None:
    """Bir oyuncunun aynı mevkideki bütün sezon satırlarını tek satıra toplar.

    Sayımlar toplanıp toplam dakikaya göre 90 dk'ya çevrilir (çok oynanan sezon doğal olarak ağır basar).
    Oranlar bileşenlerinden yeniden hesaplanır (ör. şut isabeti = toplam isabetli şut / toplam şut);
    bileşeni olmayan oranlar (ör. pozisyon statları) dakika ağırlıklı ortalamadır.
    En az 2 sezon ve 1.800 dk yoksa None.
    """
    rows = [r for r in rows if (r.get("minutes") or 0) > 0]
    minutes = sum(r["minutes"] for r in rows)
    seasons = {r.get("season_year") for r in rows}
    if len(seasons) < CAREER_MIN_SEASONS or minutes < CAREER_MIN_MINUTES:
        return None
    out: dict = dict(position=rows[0].get("position"), minutes=minutes, seasons=len(seasons), season_rows=rows,
                     **{k: rows[0].get(k) for k in ("player_name", "name_key", "birth_date", "height_cm")})
    for st in STATS:
        if st.key == "minutes":
            continue
        if st.formula is not None:
            v = st.formula.evaluate(out)
        elif st.per90 or st.unit == "count":
            vals = [r.get(st.key) for r in rows if r.get(st.key) is not None]
            v = sum(vals) if vals else None
        else:
            num = den = 0.0
            for r in rows:
                if r.get(st.key) is not None:
                    num += r[st.key] * r["minutes"]
                    den += r["minutes"]
            v = num / den if den else None
        out[st.key] = v
        if st.per90:
            out[f"{st.key}_p90"] = None if v is None else v / minutes * 90
    return out


def career(rows: list[dict], position: str | None, detail: str | None = None) -> dict | None:
    """Kariyer etiketi (rol ve rozetler): oyuncunun bu mevkideki bütün sezonları üzerinden."""
    same = [r for r in rows if r.get("position") == position]
    row = career_row(same)
    if row is None:
        return None
    res = assign(row, detail)
    res["seasons"] = row["seasons"]
    res["minutes"] = row["minutes"]
    res["badges"] = badges(row, detail, res["role"]["key"] if res["role"] else None)
    return res


def career_progress(rows: list[dict], position: str | None) -> dict:
    """Kariyer etiketi için oyuncunun kaç sezonu ve dakikası var, yetiyor mu."""
    rows = [r for r in rows if r.get("position") == position and (r.get("minutes") or 0) > 0]
    seasons, minutes = len({r.get("season_year") for r in rows}), sum(r["minutes"] for r in rows)
    return dict(seasons=seasons, minutes=minutes, ok=seasons >= CAREER_MIN_SEASONS and minutes >= CAREER_MIN_MINUTES)


def player(row: dict, all_rows: list[dict], detail: str | None = None) -> dict:
    """Profil için tam sonuç: sezon rolü, kariyer rolü, "farklı kullanılıyor" işareti ve rozetler."""
    season = assign(row, detail)
    car = career(all_rows, row.get("position"), detail)
    role_key = season["role"]["key"] if season.get("role") else None
    differs = bool(car and car.get("role") and season.get("role") and car["role"]["key"] != role_key)
    return dict(season=season, season_label=label(season),
                career=car, career_label=label(car) if car else None,
                differs=differs, badges=badges(row, detail, role_key))


def labels(row: dict, all_rows: list[dict], enabled: bool) -> dict:
    """Ekrandaki iki etiket: seçili sezon ve tüm kariyer. Roller kapalıyken (enabled=False) etiket boş gelir."""
    out = dict(enabled=enabled, season=None, career=None, differs=False,
               progress=career_progress(all_rows, row.get("position")),
               min_seasons=CAREER_MIN_SEASONS, min_minutes=CAREER_MIN_MINUTES)
    if enabled:
        got = player(row, all_rows)

        def names(items):
            return [dict(name=b["name"], warning=b["warning"]) for b in items]
        if got["season_label"]:
            out["season"] = dict(label=got["season_label"], status=got["season"]["status"], badges=names(got["badges"]),
                                 approx=got["season"]["approx"], note=got["season"]["note"])
        if got["career_label"]:
            out["career"] = dict(label=got["career_label"], badges=names(got["career"]["badges"]),
                                 approx=got["career"]["approx"], note=got["career"]["note"])
        out["differs"] = got["differs"]
    return out


# ---------------------------------------------------------------- ekran ve Hakkında

def _items_public(items: tuple[I, ...], available: set[str] | None = None) -> list[dict]:
    return [dict(stat=i.stat, name=BY_KEY[i.stat].name_tr, weight=i.weight, ref=i.ref, inverse=i.inverse,
                 total=i.total, unit=BY_KEY[i.stat].unit, per90=BY_KEY[i.stat].per90 and not i.total,
                 has_data=None if available is None else i.stat in available)
            for i in items]


def status(available: set[str]) -> list[dict]:
    """Her rolün tanımı ve verisi hazır mı (eksik statlar)."""
    return [dict(key=r.key, name=r.name, detail=r.detail, group=r.group, description=r.description,
                 items=_items_public(r.items, available),
                 missing=[BY_KEY[s].name_tr for s in r.stats if s not in available],
                 ready=all(s in available for s in r.stats))
            for r in ROLES]


def badge_status(available: set[str]) -> list[dict]:
    return [dict(key=b.key, name=b.name, description=b.description, details=list(b.details or DETAILS),
                 warning=b.warning, items=_items_public(b.items, available),
                 requires=[dict(stat=s, name=BY_KEY[s].name_tr, min=n) for s, n in b.requires],
                 exclude_roles=[BY_ROLE[k].name for k in b.exclude_roles],
                 missing=[BY_KEY[s].name_tr for s in b.stats if s not in available],
                 ready=all(s in available for s in b.stats))
            for b in BADGES]


def method() -> dict:
    """Hakkında sayfası için sabitler."""
    return dict(min_minutes=MIN_MINUTES, low_minutes=LOW_MINUTES, career_min_seasons=CAREER_MIN_SEASONS,
                career_min_minutes=CAREER_MIN_MINUTES, hybrid_gap=HYBRID_GAP, badge_min=BADGE_MIN,
                min_coverage=MIN_COVERAGE, details=DETAILS, detail_to_group=DETAIL_TO_GROUP)


def by_detail() -> dict[str, list[Role]]:
    out: dict[str, list[Role]] = defaultdict(list)
    for r in ROLES:
        out[r.detail].append(r)
    return out
