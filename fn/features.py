"""Ekrandaki "Çok yakında" bölümlerinin açık/kapalı anahtarları.

Altyapı (hesap kodu ve /api adresleri) hazır; ekranda sekme görünür ama tıklanamaz.
Veri gelince burada `enabled=True` yapmak sekmeyi açar (ekran kodunda ayrıca değişiklik gerekmez;
sadece ilgili ekranın çizimi eklenecek).
"""

FEATURES: dict[str, dict] = {
    "roles": dict(
        name="Roller", enabled=True,
        why="Rolleri ayırt eden statların çoğu (sprint, progresif pas, ortalama pozisyon...) henüz kaynakta yok; "
            "roller eldeki statlardan yaklaşık hesaplanıyor (fn/approx.py). Ayrıntı Hakkında sayfasında.",
        api="/api/roles"),
    # Uyum puanı (fn/uyum.py) 11 oyuncunun da rolünü ister; ölçümü olmayan kaleciler (fn/keepers.py) rolsüzdür
    "fit": dict(
        name="Uyum puanı", enabled=True,
        why="Puan için 11 oyuncunun da rolü gerekiyor; kaleci rolleri şimdilik sadece 5 büyük ligde var.",
        api="/api/squad"),
    "templates": dict(
        name="Hazır şablonlar", enabled=False,
        why="Şablonların çoğu ücretli kaynaktan gelecek statlara dayanıyor.",
        api="/api/templates"),
    "teams": dict(
        name="Takımlar", enabled=False,
        why="Takımın oyun tarzı için takım istatistikleri (topla oynama, pres yüksekliği...) gerekiyor.",
        api="/api/team"),
    "progression": dict(
        name="Gelişim", enabled=False,
        why="Sezondan sezona gelişim için en az iki sezonluk veri gerekiyor; şu an tek sezon var.",
        api="/api/player/{player_id}/progression"),
}


def public() -> dict:
    return {k: dict(name=v["name"], enabled=v["enabled"], why=v["why"]) for k, v in FEATURES.items()}
