"""İstatistik kataloğu: sitenin tanıdığı tüm istatistikler.

Site ve filtre ekranı sadece buradaki kodları bilir. Yeni bir istatistik eklemek için
buraya tek satır eklemek yeterlidir; arama tablosundaki sütunlar ve filtre kalemleri
(değer, 90 dk hali, "en iyi %X", sıralama) kendiliğinden oluşur.

Bir kaynaktaki alanın hangi koda denk geldiği o kaynağın eşleme dosyasındadır
(örnek: fn/sources/api_football/mapping.py). Verisi henüz gelmeyen istatistikler de
katalogda durur; arama tablosunda hücreleri boş kalır.

Alanlar:
  key               kalıcı kod (hiç değiştirilmez)
  name_tr           ekranda görünen ad
  category          filtre ekranındaki grup
  unit              "count" (adet), "pct" (yüzde), "minutes", "rating", "ratio", "meters"
  per90             True ise 90 dakika başına değeri de hesaplanır
  higher_is_better  sıralamada yön (ör. kart için False)
  source            verinin geldiği yer: api_football / sportmonks / sportmonks_xg /
                    opta_statsbomb / tracking (koşu, hız) / derived (bizim hesapladığımız)
  formula           türetilen istatistiklerde hesap (bkz. Formula)
  positions         sadece bu mevkiler için anlamlıysa (ör. kaleci statları)
  zero_fill         oyuncu oynadıysa ve kaynak bu alanı boş bıraktıysa 0 say
  broken            kaynaktan gelen veri hatalı: hücre boş bırakılır, katalogda kalır
"""
from dataclasses import dataclass, field

GK = ("Kaleci",)


@dataclass(frozen=True)
class Formula:
    """Türetilen istatistik: (pay terimlerinin toplamı) / (payda toplamı) × ölçek.

    `num` (kod, katsayı) çiftleridir: gol − penaltı golü = (("goals", 1), ("penalties_scored", -1)).
    `den` boşsa sonuç sadece paydır. Payda `min_den`'den küçükse değer boş kalır
    (ör. 3 şuttan 2 gol gibi yanıltıcı oranları göstermemek için).
    """
    num: tuple[tuple[str, float], ...]
    den: tuple[str, ...] = ()
    min_den: float = 0
    scale: float = 1

    @property
    def inputs(self) -> list[str]:
        return [k for k, _ in self.num] + list(self.den)

    def describe(self) -> str:
        """Formülün okunur hali, ör. "(goals − penalties_scored)"."""
        parts = []
        for i, (k, c) in enumerate(self.num):
            sign = ("− " if c < 0 else "+ ") if i else ("−" if c < 0 else "")
            parts.append(f"{sign}{k}")
        text = " ".join(parts)
        if self.den:
            text = f"({text}) / ({' + '.join(self.den)})"
            if self.scale == 100:
                text += " × 100"
            if self.min_den:
                text += f", payda en az {self.min_den:g}"
        return text

    def evaluate(self, values: dict[str, float | None]) -> float | None:
        total = 0.0
        for key, coef in self.num:
            v = values.get(key)
            if v is None:
                return None
            total += coef * v
        if not self.den:
            return total
        dens = [values.get(k) for k in self.den]
        if any(d is None for d in dens):
            return None
        d = sum(dens)
        if d <= 0 or d < self.min_den:
            return None
        return total / d * self.scale


def ratio(num: str, den: str | tuple[str, ...], min_den: float, pct: bool = True) -> Formula:
    den_t = (den,) if isinstance(den, str) else den
    return Formula(num=((num, 1),), den=den_t, min_den=min_den, scale=100 if pct else 1)


def combo(*terms: tuple[str, float]) -> Formula:
    return Formula(num=tuple(terms))


@dataclass(frozen=True)
class StatDef:
    key: str
    name_tr: str
    category: str
    unit: str = "count"
    per90: bool = True
    higher_is_better: bool = True
    source: str = "api_football"
    formula: Formula | None = None
    positions: tuple[str, ...] | None = None
    zero_fill: bool = False
    broken: bool = False
    note: str = ""

    @property
    def ranked(self) -> bool:
        """Yüzdelik ve sıralama hesaplanır mı? Toplamlar oynanan süreye bağlı olduğu için
        sadece 90 dk değerleri ve oranlar sıralanır."""
        return self.per90 or self.unit in ("pct", "rating", "ratio", "meters")

    @property
    def rank_column(self) -> str | None:
        if not self.ranked:
            return None
        return f"{self.key}_p90" if self.per90 else self.key


def _api(key, name, cat, **kw) -> StatDef:
    """API-Football'dan doğrudan gelen, güvenilir sayım istatistiği."""
    kw.setdefault("zero_fill", kw.get("unit", "count") == "count")
    return StatDef(key, name, cat, source="api_football", **kw)


def _sm(key, name, cat, **kw) -> StatDef:
    return StatDef(key, name, cat, source=kw.pop("source", "sportmonks"), **kw)


def _opta(key, name, cat, **kw) -> StatDef:
    return StatDef(key, name, cat, source="opta_statsbomb", **kw)


def _derived(key, name, cat, formula, **kw) -> StatDef:
    if formula.den:
        kw.setdefault("unit", "pct" if formula.scale == 100 else "ratio")
        kw.setdefault("per90", False)
    return StatDef(key, name, cat, source="derived", formula=formula, **kw)


STATS: list[StatDef] = [
    # ---------------------------------------------------------------- Oyun süresi
    _api("appearances", "Maç", "Oyun süresi", per90=False),
    _api("starts", "İlk 11", "Oyun süresi", per90=False),
    _api("minutes", "Dakika", "Oyun süresi", unit="minutes", per90=False),
    _api("subs_in", "Oyuna sonradan girme", "Oyun süresi", per90=False),
    _api("subs_out", "Oyundan çıkarılma", "Oyun süresi", per90=False),
    _api("bench", "Yedek kulübesinde kalma", "Oyun süresi", per90=False),
    _api("rating", "Ortalama puan", "Oyun süresi", unit="rating", per90=False,
         note="API-Football'un kendi maç puanı"),
    # ---------------------------------------------------------------- Hücum
    _api("goals", "Gol", "Hücum"),
    _api("assists", "Asist", "Hücum"),
    _api("shots", "Şut", "Hücum"),
    _api("shots_on_target", "İsabetli şut", "Hücum"),
    _api("penalties_scored", "Penaltı golü", "Hücum"),
    _api("penalties_missed", "Kaçan penaltı", "Hücum", higher_is_better=False),
    _api("penalties_won", "Kazanılan penaltı", "Hücum", broken=True,
         note="API-Football bu alanı boş gönderiyor"),
    # ---------------------------------------------------------------- Pas
    _api("passes", "Pas", "Pas"),
    _api("key_passes", "Kilit pas", "Pas", note="Şutla biten pas"),
    _api("pass_accuracy", "Pas isabeti %", "Pas", unit="pct", per90=False, broken=True,
         note="API-Football'da tutarsız; Sportmonks gelince dolacak"),
    # ---------------------------------------------------------------- Top taşıma
    _api("dribbles_attempted", "Çalım denemesi", "Top taşıma"),
    _api("dribbles_completed", "Başarılı çalım", "Top taşıma"),
    _api("fouls_drawn", "Kazanılan faul", "Top taşıma"),
    # ---------------------------------------------------------------- Savunma
    _api("tackles", "Top kapma", "Savunma"),
    _api("blocks", "Blok", "Savunma"),
    _api("interceptions", "Pas arası", "Savunma"),
    _api("duels", "İkili mücadele", "Savunma", note="Hava ve yer topu ayrı değil"),
    _api("duels_won", "Kazanılan ikili", "Savunma"),
    _api("dribbled_past", "Çalımlanma", "Savunma", higher_is_better=False, broken=True,
         note="API-Football bu alanı boş gönderiyor"),
    # ---------------------------------------------------------------- Disiplin
    _api("fouls_committed", "Yapılan faul", "Disiplin", higher_is_better=False),
    _api("yellow_cards", "Sarı kart", "Disiplin", higher_is_better=False),
    _api("second_yellows", "İkinci sarıdan kırmızı", "Disiplin", higher_is_better=False),
    _api("red_cards", "Kırmızı kart", "Disiplin", higher_is_better=False),
    # ---------------------------------------------------------------- Kaleci
    _api("saves", "Kurtarış", "Kaleci", positions=GK),
    _api("goals_conceded", "Yenilen gol", "Kaleci", higher_is_better=False, positions=GK),
    _api("penalties_saved", "Kurtarılan penaltı", "Kaleci", positions=GK),

    # ================================================================ Ücretli: Sportmonks
    _sm("xg", "Beklenen gol (xG)", "Hücum", unit="ratio", source="sportmonks_xg"),
    _sm("npxg", "Penaltısız xG", "Hücum", unit="ratio", source="sportmonks_xg"),
    _sm("xa", "Beklenen asist (xA)", "Pas", unit="ratio", source="sportmonks_xg",
        note="Sportmonks xG eklentisinde olup olmadığı kontrol edilecek"),
    _sm("big_chances_created", "Büyük şans yaratma", "Pas"),
    _sm("big_chances_missed", "Kaçırılan büyük şans", "Hücum", higher_is_better=False),
    _sm("accurate_passes", "İsabetli pas", "Pas"),
    _sm("long_balls", "Uzun top", "Pas"),
    _sm("long_balls_won", "İsabetli uzun top", "Pas"),
    _sm("through_balls", "Ara pas", "Pas"),
    _sm("through_balls_won", "İsabetli ara pas", "Pas"),
    _sm("crosses", "Orta", "Pas"),
    _sm("accurate_crosses", "İsabetli orta", "Pas"),
    _sm("aerial_duels", "Hava ikilisi", "Savunma",
        note="Sportmonks toplam hava ikilisini veriyor mu kontrol edilecek"),
    _sm("aerials_won", "Kazanılan hava topu", "Savunma"),
    _sm("clearances", "Uzaklaştırma", "Savunma"),
    _sm("errors_lead_to_goal", "Gole yol açan hata", "Savunma", higher_is_better=False),
    _sm("ball_losses", "Top kaybı", "Top taşıma", higher_is_better=False),
    _sm("saves_inside_box", "Ceza sahası içinde kurtarış", "Kaleci", positions=GK),

    # ================================================================ Ücretli: Opta / StatsBomb / Wyscout
    _opta("progressive_passes", "Progresif pas", "Pas"),
    _opta("progressive_passes_received", "Progresif pas alma", "Top taşıma"),
    _opta("progressive_carries", "Progresif top taşıma", "Top taşıma"),
    _opta("progressive_pass_distance", "Pasla ileri kat edilen mesafe", "Pas", unit="meters"),
    _opta("line_breaking_passes", "Hat kıran pas", "Pas",
          note="Oyuncu konum verisi gerekir (StatsBomb 360, Opta)"),
    _opta("passes_final_third", "Son üçte bire pas", "Pas"),
    _opta("passes_penalty_area", "Ceza sahasına pas", "Pas"),
    _opta("carries_final_third", "Son üçte bire top taşıma", "Top taşıma"),
    _opta("carries_penalty_area", "Ceza sahasına top taşıma", "Top taşıma"),
    _opta("box_entries", "Rakip ceza sahasına giriş (pas veya taşıma)", "Top taşıma"),
    _opta("sca", "Şut yaratan aksiyon", "Pas"),
    _opta("gca", "Gol yaratan aksiyon", "Pas"),
    _opta("set_piece_chances", "Duran toptan yaratılan şans", "Pas"),
    _opta("touches", "Topa dokunma", "Top taşıma"),
    _opta("touches_in_box", "Ceza sahasında topla buluşma", "Hücum"),
    _opta("transition_shots", "Geçiş hücumu katkısı (top kazanımından kısa sürede şut)", "Hücum"),
    _opta("pressures", "Baskı", "Savunma"),
    _opta("successful_pressures", "Başarılı baskı", "Savunma"),
    _opta("high_recoveries", "Önde top kazanma (rakip yarı saha)", "Savunma"),
    _opta("counterpress_recoveries", "Kayıptan sonra topu geri kazanma", "Savunma"),
    _opta("final_third_duels_won", "Rakip son üçte birde kazanılan ikili", "Savunma"),
    _opta("post_recovery_passes", "Top kazanımı sonrası pas", "Savunma"),
    _opta("post_recovery_passes_completed", "Top kazanımı sonrası isabetli pas", "Savunma"),
    _opta("fast_forward_passes", "Top kazanımından sonra 5 sn içinde ileri pas", "Savunma"),
    _opta("passes_under_pressure", "Baskı altında pas", "Pas"),
    _opta("passes_under_pressure_completed", "Baskı altında isabetli pas", "Pas"),
    _opta("psxg", "Şut sonrası beklenen gol (PSxG)", "Kaleci", unit="ratio", positions=GK),
    _opta("sweeper_actions", "Ceza sahası dışı müdahale", "Kaleci", positions=GK),

    # ================================================================ Rol ve rozetler için (fn/roles.py)
    # Olay verisi (Opta / StatsBomb / Wyscout): şut, pas, savunma aksiyonu ve topa dokunma yerleri
    _opta("ground_assists", "Yerden pasla asist", "Pas"),
    _opta("set_piece_assists", "Duran toptan asist", "Pas"),
    _opta("set_piece_cross_accuracy", "Duran top ortası isabeti %", "Pas", unit="pct", per90=False),
    _opta("direct_fk_on_target_pct", "Direkt serbest vuruştan isabetli şut %", "Hücum", unit="pct", per90=False),
    _opta("outbox_shots", "Ceza sahası dışından şut", "Hücum"),
    _opta("outbox_goals", "Ceza sahası dışından gol", "Hücum"),
    _opta("outbox_shot_accuracy", "Ceza sahası dışından şut isabeti %", "Hücum", unit="pct", per90=False),
    _opta("headed_shots", "Kafa şutu", "Hücum"),
    _opta("headed_goals", "Kafa golü", "Hücum"),
    _opta("headed_passes", "Kafayla pas / indirme", "Pas"),
    _opta("offsides", "Ofsayt", "Hücum", note="Arkaya koşu denemesinin dolaylı işareti"),
    _opta("weak_foot_pass_pct", "Zayıf ayakla pas oranı %", "Pas", unit="pct", per90=False),
    _opta("weak_foot_shot_pct", "Zayıf ayakla şut oranı %", "Hücum", unit="pct", per90=False),
    _opta("weak_foot_goal_pct", "Zayıf ayakla gol oranı %", "Hücum", unit="pct", per90=False),
    _opta("recoveries", "Top kazanma (sahipsiz topu alma dahil)", "Savunma"),
    _opta("def_actions_own_half", "Kendi yarı sahasında savunma aksiyonu", "Savunma"),
    _opta("duels_won_own_third", "Kendi üçte birinde kazanılan ikili", "Savunma"),
    _opta("def_action_height", "Savunma aksiyonu ortalama yüksekliği (m)", "Pozisyon", unit="meters",
          per90=False, note="Top kapma, pas arası gibi hareketlerin kendi kalesinden ortalama uzaklığı"),
    _opta("relative_depth", "Göreli derinlik (m)", "Pozisyon", unit="meters", per90=False,
          note="Ortalama pozisyonun takımın stoperlerinden kaç metre önde olduğu"),
    _opta("partner_depth", "Partner stopere göre derinlik (m)", "Pozisyon", unit="meters", per90=False,
          note="Stoperler için: partner stoperden kaç metre önde (eksi = geride)"),
    _opta("width", "Genişlik (m)", "Pozisyon", unit="meters", per90=False,
          note="Ortalama pozisyonun sahanın boyuna orta ekseninden yana uzaklığı"),
    _opta("position_spread", "Pozisyon yayılımı", "Pozisyon", unit="ratio", per90=False,
          note="Sahada kaplanan alan (ısı haritasının genişliği, m²)"),
    _opta("captain_rate", "Kaptan olarak oynanan maç oranı %", "Oyun süresi", unit="pct", per90=False,
          note="Maç bazındaki kaptan bilgisinden hesaplanacak"),
    # Kaleci
    _opta("one_v_one_save_pct", "Bire bir kurtarış %", "Kaleci", unit="pct", per90=False, positions=GK),
    _opta("penalty_save_pct", "Kurtarılan penaltı oranı %", "Kaleci", unit="pct", per90=False, positions=GK),
    _opta("gk_action_distance", "Ortalama müdahale mesafesi (m)", "Kaleci", unit="meters", per90=False,
          positions=GK, note="Ceza sahası dışı müdahalelerin kaleden ortalama uzaklığı"),
    _opta("gk_avg_position", "Ortalama pozisyonun kaleden uzaklığı (m)", "Kaleci", unit="meters",
          per90=False, positions=GK),
    _opta("crosses_stopped", "Kesilen orta", "Kaleci", positions=GK),
    _opta("crosses_stopped_pct", "Kesilen orta %", "Kaleci", unit="pct", per90=False, positions=GK),
    _opta("crosses_caught_pct", "Ortayı yumruklamak yerine yakalama oranı %", "Kaleci", unit="pct",
          per90=False, positions=GK),
    _opta("set_piece_goals_conceded", "Duran toptan yenilen gol", "Kaleci", higher_is_better=False,
          positions=GK),
    _opta("short_goal_kick_pct", "Kısa kale vuruşu oranı %", "Kaleci", unit="pct", per90=False, positions=GK),
    # Takip verisi (SkillCorner vb.): koşu ve hız
    StatDef("hi_sprints", "Yüksek hızlı sprint", "Fiziksel", source="tracking"),
    StatDef("defensive_hi_runs", "Savunma yönünde yüksek hızlı koşu", "Fiziksel", source="tracking"),
    StatDef("distance_km", "Koşu mesafesi (km)", "Fiziksel", unit="ratio", source="tracking"),
    StatDef("hi_distance_km", "Yüksek yoğunluklu koşu mesafesi (km)", "Fiziksel", unit="ratio", source="tracking"),
    StatDef("late_running_ratio", "Son 15 dakikadaki koşunun ilk 15 dakikaya oranı %", "Fiziksel", unit="pct",
            per90=False, source="tracking", note="Maç sonunda tempo düşüyor mu"),
    # ================================================================ Türetilen (bizim hesabımız)
    # Hücum
    _derived("goal_contributions", "Gol + asist", "Hücum", combo(("goals", 1), ("assists", 1))),
    _derived("np_goals", "Penaltısız gol", "Hücum", combo(("goals", 1), ("penalties_scored", -1))),
    _derived("np_goal_contributions", "Penaltısız gol + asist", "Hücum",
             combo(("np_goals", 1), ("assists", 1))),
    _derived("shot_accuracy", "Şut isabeti %", "Hücum", ratio("shots_on_target", "shots", 10)),
    _derived("goals_per_shot", "Şut başına gol %", "Hücum", ratio("np_goals", "shots", 10)),
    _derived("penalty_success", "Penaltı başarısı %", "Hücum",
             ratio("penalties_scored", ("penalties_scored", "penalties_missed"), 3)),
    _derived("goals_minus_xg", "Penaltısız gol − npxG", "Hücum",
             combo(("np_goals", 1), ("npxg", -1)), unit="ratio",
             note="Artıysa beklenenden fazla gol: iyi bitirici ya da şanslı"),
    _derived("xg_per_shot", "Şut başına xG", "Hücum", ratio("npxg", "shots", 10, pct=False)),
    _derived("penalties_taken", "Kullanılan penaltı", "Hücum",
             combo(("penalties_scored", 1), ("penalties_missed", 1))),
    # Pas
    _derived("key_pass_rate", "Kilit pas oranı %", "Pas", ratio("key_passes", "passes", 100)),
    _derived("assists_per_key_pass", "Kilit pastan asist %", "Pas", ratio("assists", "key_passes", 10)),
    _derived("xa_minus_assists", "xA − asist", "Pas", combo(("xa", 1), ("assists", -1)), unit="ratio",
             note="Artıysa arkadaşları kaçırdığı için asisti düşük kalmış yaratıcı"),
    _derived("long_ball_accuracy", "Uzun top isabeti %", "Pas", ratio("long_balls_won", "long_balls", 10)),
    _derived("through_ball_accuracy", "Ara pas isabeti %", "Pas",
             ratio("through_balls_won", "through_balls", 5)),
    _derived("cross_accuracy", "İsabetli orta %", "Pas", ratio("accurate_crosses", "crosses", 10)),
    _derived("pass_accuracy_under_pressure", "Baskı altında pas isabeti %", "Pas",
             ratio("passes_under_pressure_completed", "passes_under_pressure", 20)),
    # Top taşıma
    _derived("dribble_success", "Çalım başarısı %", "Top taşıma",
             ratio("dribbles_completed", "dribbles_attempted", 10)),
    # Pozisyon
    _derived("partner_depth_behind", "Partner stoperden geride durma (m)", "Pozisyon",
             combo(("partner_depth", -1)), unit="meters", per90=False),
    # Savunma
    _derived("duel_success", "İkili kazanma %", "Savunma", ratio("duels_won", "duels", 30)),
    _derived("tackles_interceptions", "Top kapma + pas arası", "Savunma",
             combo(("tackles", 1), ("interceptions", 1))),
    _derived("defensive_actions", "Savunma aksiyonu", "Savunma",
             combo(("tackles", 1), ("interceptions", 1), ("blocks", 1))),
    _derived("aerial_win_pct", "Hava topu kazanma %", "Savunma", ratio("aerials_won", "aerial_duels", 10)),
    _derived("dribbled_past_rate", "Çalımlanma oranı %", "Savunma", ratio("dribbled_past", "duels", 30),
             higher_is_better=False),
    _derived("pressure_success", "Başarılı baskı %", "Savunma",
             ratio("successful_pressures", "pressures", 30)),
    _derived("post_recovery_pass_accuracy", "Top kazanımı sonrası pas başarısı %", "Savunma",
             ratio("post_recovery_passes_completed", "post_recovery_passes", 10)),
    # Kaleci
    _derived("save_pct", "Kurtarış %", "Kaleci", ratio("saves", ("saves", "goals_conceded"), 30),
             positions=GK),
    _derived("psxg_minus_conceded", "PSxG − yenilen gol", "Kaleci",
             combo(("psxg", 1), ("goals_conceded", -1)), unit="ratio", positions=GK,
             note="Artıysa beklenenden fazla gol kurtarmış"),
    # Oyun süresi
    _derived("start_rate", "İlk 11 oranı %", "Oyun süresi", ratio("starts", "appearances", 5)),
    _derived("minutes_per_app", "Maç başına dakika", "Oyun süresi",
             ratio("minutes", "appearances", 1, pct=False), unit="minutes"),
    # Dakika payı formülle değil derive adımında hesaplanır: takımın maç sayısını bilmek gerekir.
    StatDef("minutes_share", "Dakika payı % (yaklaşık)", "Oyun süresi", unit="pct", per90=False,
            source="derived",
            note="dakika / (takımın maç sayısı × 90); takımın maç sayısı kadroda en çok maça "
                 "çıkan oyuncudan tahmin edilir"),
]

BY_KEY = {s.key: s for s in STATS}

# Kaynak adlarının ekrandaki karşılıkları
SOURCE_NAMES = {
    "api_football": "API-Football",
    "sportmonks": "Sportmonks",
    "sportmonks_xg": "Sportmonks (xG eklentisi)",
    "opta_statsbomb": "Opta / StatsBomb / Wyscout",
    "tracking": "Takip verisi (SkillCorner vb.)",
    "derived": "Hesaplanan",
}


@dataclass(frozen=True)
class FilterField:
    """Filtre ekranındaki tek bir kalem: bir sütuna min/max konur."""
    column: str
    label: str
    stat: str
    kind: str                  # "value", "p90", "top" (en iyi %X), "rank" (sıralama)
    smaller_is_better: bool = field(default=False)


def filter_fields() -> list[FilterField]:
    """Katalogdaki her istatistik için filtre kalemlerini üretir.

    "top" ve "rank" sütunlarında küçük sayı iyidir: en iyi %1, sıralamada 1.
    """
    out = []
    for st in STATS:
        out.append(FilterField(st.key, st.name_tr, st.key, "value"))
        if st.per90:
            out.append(FilterField(f"{st.key}_p90", f"{st.name_tr} / 90 dk", st.key, "p90"))
        if st.ranked:
            out.append(FilterField(f"{st.key}_top", f"{st.name_tr}: en iyi %", st.key, "top", True))
            out.append(FilterField(f"{st.key}_rank", f"{st.name_tr}: sıralama", st.key, "rank", True))
    return out


def _check() -> None:
    """Katalog tutarlılığı: kodlar tekil, formüldeki kodlar katalogda ve kendinden önce tanımlı."""
    seen: set[str] = set()
    for st in STATS:
        assert st.key not in seen, f"tekrarlanan kod: {st.key}"
        if st.formula:
            for k in st.formula.inputs:
                assert k in seen, f"{st.key} formülündeki {k} katalogda önce tanımlanmalı"
        seen.add(st.key)


_check()
