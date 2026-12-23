# Football Nerdy

[English](README.md) · **Türkçe**

Bir futbol scout aracı: 28 ligde onlarca istatistiğe alt ve üst sınır koyup gözden kaçan oyuncuları bulmak için. Football Manager'daki oyuncu aramasının gerçek oyuncularla çalışanı gibi düşünebilirsin.

> **Durum: geliştirme sürüyor.** Site kendi bilgisayarımda (lokalde) çalışıyor, internette yayında değil ve henüz bitmedi. Bazı özellikler kısmen güvenilir; hangileri olduğu [bilinen sınırlar](#bilinen-sınırlar) bölümünde yazıyor.

![Filtre ekranı](docs/img/filter.png)

*Görsellerdeki bütün oyuncular, takımlar ve sayılar uydurmadır; [`tools/demo.py`](tools/demo.py) üretir.*

## Ne yapıyor

- **Arama ve filtre:** lig, mevki, yaş, dakika ve istenen her istatistik; sezon toplamı, 90 dakika başına, yüzdelik ya da sıra olarak.
- **Adil kıyas:** yüzdelik, oyuncuyu aynı lig, sezon ve mevkide en az 900 dakika oynayanlarla karşılaştırır. Daha az oynayanlar uyarıyla gösterilir.
- **Şeffaf puan (0-100):** mevkiye özel ağırlıklar, oynanan süre ve lig gücüne göre düzeltme. Puanın nereden geldiği profilde satır satır görünür.
- **Benzer oyuncu, yan yana karşılaştırma, notlu izleme listeleri, taktik tahtası ve kadro kurucu.**

| Oyuncu profili | Karşılaştırma |
| --- | --- |
| ![Profil](docs/img/profile.png) | ![Karşılaştırma](docs/img/compare.png) |

## Veri nasıl akıyor

```mermaid
flowchart LR
  A[API-Football] -->|günlük istek hakkı, iş kuyruğu| B[Ham cevap arşivi]
  B --> C[Kaynaktan bağımsız stat kodlarına çevirme]
  C --> D[(Oyuncu, takım, sezon, stat)]
  D --> E[Arama tablosu: 90 dk, yüzdelik, sıra, puan]
  E --> F[FastAPI + site]
```

Ham cevaplar arşivlenir; bu sayede sonraki bütün adımlar yeni istek harcamadan baştan üretilebilir. Ücretsiz API planı günde 100 istek verdiği için sırada neyin çekileceğine kuyruk karar verir ve iş ertesi gün kaldığı yerden sürer.

23 Aralık 2026'da bilgisayarımdaki veritabanında 7.535 oyuncu, 8.245 oyuncu-sezon ve 106.585 stat değeri vardı. Veri çekme sürüyor: 28 ligin 27'si başladı, birkaçında henüz ilk birkaç takım var.

## Veri kalitesi

Emeğin çoğu veriyi göstermeye değil, kontrol etmeye gidiyor.

| Bulunan sorun | Sistem ne yapıyor |
| --- | --- |
| Kaynak, transfer olan oyuncunun aynı sezon statlarını bazen iki kulübe de kopyalıyor | On hacim statını karşılaştırıp kopyayı bulur, tek satır bırakır ve not düşer. Gerçekten ayrı iki dönem ise toplanır |
| Boş değer sıfır mı, eksik mi? | Oyuncu oynadıysa ve kaynak o ligde bu statı veriyorsa 0 sayılır, yoksa boş kalır |
| Pas isabeti seyrek ve tutarsız geliyor, iki alan hiç gelmiyor | Yanıltıcı sayı yerine boş gösterilir |
| Kaynak sadece 4 mevki veriyor | İlk 11 kayıtlarından 7 mevkiye ayrılır (doğum tarihi ve isimle eşleştirme). Kanıt yoksa geniş grup kalır, tahmin yapılmaz |
| Ücretsiz planın sayfa sınırı kalabalık kadroları kesiyor | Eksik oyuncular maç kadrolarından bulunup tek tek çekilir |
| İsimlerde aksan, Türkçe harf ve yazım hatası | Harf farkını yok sayan, yazım hatasını hoş gören arama |

## Bilinen sınırlar

- **Rol etiketleri yaklaşıktır.** "Top kesici" gibi etiketler elimde olmayan statlar ister; bu yüzden eldekilerden tahmin edilir. StatsBomb 2015/16 verisiyle yapılan sınamada ana rol oyuncuların %81'inde tuttu. Sonra 1.508 güncel oyuncunun etiketi yapay zekâ destekli bir araştırmayla web kaynaklarıyla karşılaştırıldı. Oyun tarzı anlatılan 1.031 oyuncuda etiketlerin %64'ü uydu, %28'i kısmen uydu, %8'i çelişti. Sitede bu etiketlerin yanında "yaklaşık" yazar.
- **Yaşlar yanlış olabilir,** çünkü kaynağın yaş alanı güvenilir değil. Yaşı doğum tarihinden hesaplamak yapılacaklar listesinde.
- **Şimdilik tek sezon var** (2024/25, takvim yılı liglerinde 2024). Sırada 2023 var.
- Kaleci rolleri sadece 5 büyük ligde hesaplanır ve depoda olmayan bir veri dosyası ister.

## Dene

Python 3.12 veya üstü gerekir. Demo, API anahtarı istemez ve uydurma veriyle çalışır:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # Windows: .venv\Scripts\pip
.venv/bin/python tools/demo.py                 # Windows: .venv\Scripts\python
```

Sonra http://127.0.0.1:8000 adresini aç. Gerçek veri için `.env.example` dosyasını `.env` adıyla kopyala, kendi API-Football anahtarını yaz ve [ayrıntılı belgeyi](docs/detay.md) izle.

Testler: `.venv/bin/python -m pytest`. Birkaçı, depoda olmayan veri dosyalarını istediği için atlanır.

**Teknolojiler:** Python, SQLAlchemy, SQLite, FastAPI, sade HTML/CSS/JavaScript, pytest.

## Veri kaynakları

Bu depoda sadece kod var, toplanan veri yok.

- [API-Football](https://www.api-football.com/): oyuncu ve maç statları, kendi anahtarınla çekilir.
- [StatsBomb Open Data](https://github.com/statsbomb/open-data): rol tahmin formülleri 2015/16 sezonuyla kuruldu. Depoda sadece çıkan katsayılar var.
- [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets): ilk 11'de oynanan mevkiler. Depoda yok, dosyayı üreten betik var.
- FBref / Opta kaleci ölçümleri: sadece yerel denemede kullanıldı. Depoda yok; site yayına açılmadan lisanslı kaynakla değişecek.

Eksik dosyaların nasıl üretildiği: [`fn/data/README.md`](fn/data/README.md).

## Nasıl yapıldı

Ürün hedeflerini, kuralları ve veriyle ilgili kararları ben belirledim; kod, yapay zekâ kodlama asistanı Claude Code ile yazıldı.
