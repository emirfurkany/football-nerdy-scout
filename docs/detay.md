# Football Nerdy: ayrıntılı belge

Kısa tanıtım: [English](../README.md) · [Türkçe](../README.tr.md)

## Nasıl çalışır

Veri beş adımda akar; `python -m fn daily` hepsini sırayla yapar:

1. **Çek:** Sıradaki işleri API-Football'dan çeker (günde en fazla ~95 istek). Ücretsiz plan bir sorguda en fazla 3 sayfa (60 oyuncu) verdiği için oyuncular takım takım çekilir: önce ligin takım listesi, sonra her takımın oyuncuları. 28 ligin bir sezonu yaklaşık 1.100 istek, yani 12 gün sürer. Kaynakta 3 sayfadan uzun kadrolarda (ör. Man City) son sayfalar gelmediği için, sayfalar bitince bu takımların 6 maçının kadrosu çekilir ve en az 2 maçta kadroda olup eksik kalan oyuncular tek tek eklenir ("kadro tamamlama", takım başına ~20 istek).
2. **Arşivle:** Her cevabı ham haliyle `raw_responses` tablosuna kaydeder.
3. **Çevir:** `fn/sources/api_football/mapping.py` kaynak alanlarını bizim istatistik kodlarımıza çevirir.
4. **Yükle:** Oyuncu, takım ve istatistikleri tablolara yazar (kopya oluşturmadan).
5. **Hesapla:** `player_search` tablosunu üretir: her istatistiğin sezon değeri, 90 dakika başına değeri, lig-mevki havuzundaki "en iyi %X" dilimi ve sıralaması.

## İstatistikler ve sıralama

- Tüm istatistikler `fn/stats_catalog.py` içinde. Yeni istatistik eklemek için oraya tek satır eklenir; arama tablosundaki sütunlar ve filtre kalemleri (`filter_fields()`) kendiliğinden oluşur. Türetilen istatistikler formülüyle tanımlanır (ör. penaltısız gol = gol − penaltı golü).
- Verisi henüz gelmeyen (Sportmonks, Opta/StatsBomb) ya da kaynakta hatalı gelen istatistikler katalogda durur, hücreleri boş kalır.
- Her istatistik için sütunlar: `<kod>` (sezon değeri), `<kod>_p90` (90 dk başına), `<kod>_top` (en iyi %X), `<kod>_rank` (sıra), `<kod>_pool` (havuzdaki oyuncu sayısı). Örnek gösterim: "en iyi %3 · 40 oyuncu içinde 1.". Sıralama sadece 90 dk değerleri ve oranlar için yapılır.
- **7 mevki** (`fn/positions.py`): Kaleci, Stoper, Bek, Defansif OS, Merkez OS, Kanat, Santrafor. API-Football sadece 4 grup verdiği için ayrıntı sırayla şuradan bulunur: (1) açık [transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) veri setinde o sezon ilk 11'de en çok başladığı mevki (en az 5 maç), (2) API-Football maç kadrolarındaki dizilişi (en az 2 maç), (3) veri setindeki genel mevkisi. Hiçbiri yoksa oyuncu 4'lü grubunda kalır (ör. "Defans") ve grubunun tamamıyla kıyaslanır. Eşleştirme (doğum tarihi + isim) tablo her yenilendiğinde yapılır, yeni oyuncular kendiliğinden eşleşir. Veri seti özetini (`fn/data/positions.csv.gz`, depoda yok) `tools/mevki_dosyasi.py` üretir (veri Temmuz 2026'ya kadar). Mevkisi bilinmeyen oyuncusu çok olan liglerin maç kadroları, sıradaki bütün işler bitince kendiliğinden çekilir.
- Havuz: aynı lig + sezon + mevki, en az 900 dakika oynayanlar. Daha az oynayanlar da bu havuza göre sıralanır ama `minutes_band` sütununda süre sınıfı (0-300, 300-600, 600-900) yazar.
- Birden çok ligin ortak havuzu için `fn/ranking.py` içindeki `cross_league()` kullanılır (lig gücü katsayısı ileride eklenecek).
- Aynı ligde sezon içinde takım değiştiren oyuncunun satırları toplanır. Kaynak aynı istatistikleri iki takıma kopyaladıysa biri sayılmaz ve `data_note` sütununa not düşülür.
- Oyuncu oynadıysa kaynağın boş bıraktığı sayım istatistikleri 0 sayılır.

## Site

Windows'ta `site.bat` dosyasına çift tıkla; tarayıcıda http://127.0.0.1:8000 açılır. Kapatmak için siyah pencereyi kapat.

- **Ana sayfa:** site her açılışta burada başlar. Oyuncu adı araması, veri durumu (lig, oyuncu sayısı, son güncelleme), Oyuncular / Filtrele / Kayıtlı aramalar kısayolları; son sezonun "23 yaş altı" (23 ve altı), "34 yaş üstü" (34 ve üstü) ve "19 yaş altı" (19 ve altı) en iyi 10 listeleri (en az 900 dk, overall puana göre, tüm ligler; 5 oyuncu görünür, gerisi kaydırılır). Yanında "Günün sorusu": futbol tarihinden 3 şıklı soru, şık seçilince doğru/yanlış ve kısa açıklama. Sorular `fn/web/quiz.py` listesinde, her gün sıradaki gelir.
- **Oyuncu adı araması:** aksan, büyük/küçük harf ve Türkçe harf farkı yok sayılır ("mbappe" → Mbappé, "sukru gunes" → Şükrü Güneş). Ad, ad-soyad ve kısa ad birlikte aranır. Yazım hatası da tolere edilir ("mbape", "lewandoski" → doğru ad; 5+ harfli kelimede 1, 6+ harfte 2 harf farkı, ilk harf doğru olmalı). Yazarken kutunun altında en fazla 8 oyuncu önerisi çıkar, benzer adlar "Bunu mu demek istedin?" başlığıyla gelir; tıklayınca (ya da ok tuşları + Enter) profil açılır.
- **Yan menü:** sol üstteki ☰ düğmesiyle soldan açılır (Esc ya da dışına tıklayınca kapanır). Bölümler: **Veri havuzu** (Oyuncular, İzleme listesi, Karşılaştırma, Arama geçmişi), **Taktik** (Taktik tahtası, Takım profilleri: çok yakında), **Oyunlar** (Kadro kurucu, Günün sorusu; yeni oyunlar çok yakında). En altta **Hakkında** (stat formülleri, yüzdelik kuralları, overall hesabı, lig katsayıları; sayılar `/api/about` ile doğrudan koddan okunur, `fn/web/about.py`) ve **Ayarlar** (hesap bilgileri, şifre değiştirme, hesabı silme; tema; bu bilgisayarda kayıtlı olanlar). Kod: `fn/web/static/sidenav.js`, `sidenav.css`.
  Alt bölümü olan başlıkların yanında küçük bir ok var; oka basınca alt menü aşağı açılır: Oyuncular (Tüm oyuncular, Filtrele, Benzer oyuncu; Roller, Hazır şablonlar, Yükselen yıldızlar çok yakında), İzleme listesi (üyenin listeleri), Taktik tahtası (Serbest mod / Gerçek takımlar, saha türleri), Hakkında ve Ayarlar (sayfa bölümlerine gider). Bulunulan ekranın alt menüsü açık gelir.
- **Açılış hali:** sekme, filtre ve sütun seçimleri sadece sayfa yenilenince korunur; site kapatılıp açılınca varsayılan hale döner. "Aramayı kaydet" ile adlandırılan aramalar kalıcıdır. Açık paneller dışına tıklayınca ya da Esc ile kapanır.
- **Oyuncular › Tüm oyuncular:** düz liste. Lig, mevki, sezon seçilir; sütun başlığına tıklayınca sıralanır.
- **Oyuncular › Filtrele:** (1) lig, sezon, mevki, yaş, dakika; (2) yüzdeliğin havuzu: oyuncunun kendi ligi, seçili liglerin hepsi birlikte ya da başka bir lig grubu. Mevki seçiminin altındaki "Mutlak en iyi" (herkesle kıyas) ya da "Mevkisinde sıra dışı" (aynı mevkiyle kıyas) seçeneklerinden biri her zaman seçilidir; (3) istatistik filtreleri. Her stat için "Değer / 90 dk / En iyi % / Sıralama" seçilip sınır konur. Verisi olmayan stat filtresi kimseyi elemez, sütunda "—" görünür.
- **+ Stat ekle:** tabloya istediğin kadar sütun eklenir; sütunlar gruplara göre yan yana durur (Kişisel bilgi, Oyun süresi, Hücum, Orta saha, Savunma, Kaleci). Tablo sağa sola kayar, oyuncu adı solda sabit kalır. Kullandığı ayak API-Football'da yok, kaynak gelene kadar boş.
- **Hücreler:** her statta sezon değeri (ör. kaç gol) görünür. Yanındaki üç küçük kutucuk (90 / % / #) sadece o oyuncunun hücresinde 90 dk değerini, yüzdelik dilimi ve havuzdaki sırayı açıp kapatır; sütun başlığına basınca sezon değerine göre sıralanır.
- **Birleşik sıralama:** "Grup olarak sırala" düğmesiyle tablodaki statlardan birkaçı seçilir; oyuncular "Birleşik puan"a göre sıralanır. Puan = 100 − seçilen statlardaki "en iyi %" değerlerinin ortalaması (birimler farklı olduğu için ham değerler toplanmaz, her stat eşit ağırlıklı).
- **Overall puan (0-100):** her oyuncuya `fn/overall.py`'deki kurala göre tek puan. Mevki tablosundaki statlarda kendi ligi + mevkisindeki yüzdelik puanlarının (100 × (havuz − sıra + 0,5) / havuz) ağırlıklı ortalaması, en iyi %10'da olunan her stat için +1 (en fazla +5), 900 dk altında 50'ye doğru çekme, lig çarpanı (0,6 + 0,4 × lig katsayısı, Premier Lig = 1,00) ve varsa önceki sezonla 2/3 - 1/3 birleştirme. Ücretli statlar bir ligde dolunca o ligde "tam veri" tablosu kendiliğinden devreye girer. Lig katsayıları ve ağırlıklar aynı dosyada elle değiştirilebilir. Profilde "puan nereden geldi" dökümü görünür.
- **Tema seçici:** sağ üstteki düğmeyle açılan ızgaradan sitenin renk teması seçilir (koyu ve açık temalar). Seçim tarayıcıda saklanır, site kapanıp açılınca da kalır. Temalar `fn/web/static/app.js` (`THEME_GROUPS`) ve `style.css` içinde.
- **Taktik tahtası:** yan menüde Taktik > Taktik tahtası. Tam saha iki takım, yarı saha tek takım ya da yarı saha iki takım; 11 as + 11 yedek, sahanın altında yedek kulübesi. Yan menüde çizim araçları (çizgi, kavisli kesik ok, alan), tek tuşla bölge çizgileri (18 bölge, Zone 14, golden zone). "Serbest mod"da oyuncular elle dizilir; "Gerçek takımlar" modunda iki takımın kadrosu veritabanından gelir, ilk 11 dizilişe göre en çok ilk 11'de başlayanlardan otomatik seçilir, fazlası "Rezervler"de durur. Tahta tarayıcıda saklanır. Maç verisi katmanları (ortalama pozisyon, ısı haritası) için menü hazır, veri sonra bağlanacak. Kod: `fn/web/static/taktik.js`, `taktik.css`, `fn/web/tactics.py`.
- **Oyuncular › Benzer oyuncu:** bir oyuncu seçilir, stat profili ona en çok benzeyenler listelenir (lig / lig grubu, yaş, en az dakika, "sadece daha düşük katsayılı ligler", "kendi ligi hariç"). Her stat aynı sezon + aynı mevkide tüm liglerin havuzunda (en az 900 dk) yüzdeliğe çevrilir; benzerlik = 100 − yüzdelik farklarının ağırlıklı ortalaması. Her sonuçta en çok benzediği ve en çok ayrıştığı statlar yazar. Profildeki "Benzer oyuncuları bul" düğmesi de buraya getirir. Statlar ve ağırlıklar: `fn/similar.py`.
- **Karşılaştır:** 2-3 oyuncu yan yana. Üstte her oyuncunun overall, dakika, lig katsayısı ve kaç statta önde olduğu; ortada mevkinin ana statlarıyla radar; altta kategori kategori tüm statlar (90 dk değeri, sezon toplamı, yüzdelik çubuğu). Yüzdelik havuzu "Kendi ligi" (profil ekranıyla aynı) ya da "Tüm ligler" (aynı sezon + mevki, tek havuz) seçilir. "Önde": yüzdeliği diğerlerinden en az 3 puan yüksek olan; ham değerler aynıysa kimse önde sayılmaz. Profildeki "Karşılaştır" düğmesi ve benzer oyuncu listesindeki ⇄ düğmesi buraya ekler; oyuncunun başka sezonu kutudan seçilebilir. Hesap: `fn/compare.py`.
- **Üyelik:** yan menünün en altındaki (Hakkında ve Ayarlar'ın altında) "Giriş yap" düğmesiyle üye olunur / giriş yapılır. Üyelik **e-posta + en az 8 karakterlik şifreyle** açılır (görünen ad isteğe bağlı); hemen ardından istenirse benzersiz bir **kullanıcı adı** seçilir (sonra Ayarlar > Hesap'tan eklenip değiştirilebilir ya da kaldırılabilir). Girişte e-posta ya da kullanıcı adı + şifre yeterli. Aynı e-postayla ikinci üyelik açılmaz. Eski hesaplar (kullanıcı adıyla açılmış) aynen çalışır. İzleme listesi, scout notları, kayıtlı aramalar ve arama geçmişi her üyenin kendisine aittir; girişsiz de oyuncu aranır ama bunlar kullanılamaz. Şifre veritabanına yazılmaz, tuzlu PBKDF2-SHA256 özeti saklanır; giriş, 30 gün geçerli ve JavaScript'in okuyamadığı bir çerezle (HttpOnly, SameSite=Lax) tutulur. Üst üste 5 hatalı şifrede kullanıcı adı 10 dakika kilitlenir. Şifre değişince diğer cihazlardaki oturumlar kapanır. Üyelikten önce eklenmiş izleme listesi ilk açılan hesaba geçer; tarayıcıda kayıtlı aramalar giriş yapınca hesaba taşınır. Kod: `fn/web/accounts.py`, `fn/web/static/account.js`, tablolar `fn/db.py` (users, auth_sessions, search_history, saved_searches).
- **Şifremi unuttum ve e-posta doğrulama:** giriş penceresindeki "Şifremi unuttum" bağlantısı, kullanıcı adı ya da e-posta alır ve hesabın **doğrulanmış** e-posta adresine 1 saat geçerli, tek kullanımlık bir şifre sıfırlama bağlantısı gönderir. Cevap her zaman aynıdır (böyle bir hesabın olup olmadığı belli olmaz). Yeni şifre belirlenince tüm oturumlar kapanır ve o tarayıcıda giriş yapılır. E-posta eklenince ya da değişince adrese 48 saat geçerli bir doğrulama bağlantısı gider; Ayarlar > Hesap'ta durum ve "Doğrulama e-postası gönder" düğmesi var. Aynı hesaba en sık dakikada bir, saatte en fazla 5 e-posta gider. Kod: `fn/web/mailer.py`, tablo `email_tokens`.
  - **E-posta gönderimi (ücretsiz):** Gmail hesabında 2 adımlı doğrulamayı aç, Google Hesabı > Güvenlik > "Uygulama şifreleri"nden 16 haneli bir şifre al ve `.env` dosyasına `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER=adresin@gmail.com`, `SMTP_PASSWORD=uygulama şifresi` yaz (bkz. `.env.example`). Bu ayarlar yoksa site **deneme modunda** çalışır: e-posta gönderilmez, bağlantı siteyi açan pencerede yazılır ve `data/giden-epostalar/` klasörüne `.eml` dosyası olarak kaydedilir.
- **Arama geçmişi:** yan menüde Veri havuzu altında (girişli üyeler). Oyuncular ekranında yapılan aramalar (sonuç ekranda 2 sn kalınca) zaman, özet ve sonuç sayısıyla kaydedilir; tıklayınca arama aynı seçimlerle açılır. Hiç seçim yapılmamış düz liste kaydedilmez; sadece sıralama ya da sütun değiştiyse yeni satır açılmaz. Son 200 arama tutulur, satır satır ya da toptan silinebilir.
- **İzleme listeleri:** yan menüde Veri havuzu altında. Her üye istediği kadar adlı liste açar ("+ Yeni liste"; ör. Sol bek adayları, Yaz transferi), adını değiştirir ya da siler; ilk liste "İzleme listem" kendiliğinden açılır, son liste silinemez. Üstteki sekmelerle "Tümü" ya da tek liste görülür. Bir oyuncu birden çok listede olabilir; profildeki "Listeler" düğmeleriyle eklenip çıkarılır. Not, puan ve etiketler oyuncu başınadır, her listede aynı görünür; oyuncu hiçbir listede kalmazsa notu da silinir. Profildeki "İzleme listesine ekle" ile oyuncu eklenir (İzleme listesi ekranında seçili listeye, yoksa ilk listeye); scout notu, 1-5 yıldız puan ve etiket (hazır: kiralık aday, yaz takibi...) yazılır. Liste etikete göre süzülür. Her üyenin kendi listesi; veriler veritabanında (`watchlist` tablosu, üye + oyuncu) saklanır, veri güncellemesi silmez. Kod: `fn/web/watchlist.py`.
- **Oyuncu kartı:** profilde "Oyuncu kartını indir (PNG)". Ad, takım, overall ve öne çıkan 8 statın yüzdeliği tek görselde; o anki temanın renkleriyle çizilir. Kod: `fn/web/static/scout.js`.
- **Kadro kurucu** (Oyunlar): diziliş seçilip sistemdeki oyunculardan 11 kişi dizilir (ada göre arama ya da lig, takım ve mevkiye göre süzülen, overall'a göre sıralı liste); kadro tarayıcıda hatırlanır. Her oyuncunun iki etiketi vardır (rol + rozetler; `roles.labels`): son sezon ve tüm kariyer (en az 2 sezon, 1.800 dk); "Etiketler" kutusu uyum puanının hangisiyle hesaplanacağını seçer, ikisi profilde de görünür. Dizilişler taktik tahtasıyla ortaktır (`taktik.js`). **Uyum puanı** hesabı hazır (`fn/uyum.py`; toplu 30, topsuz 30, mevki 25, takım rozetleri 15; ham toplam 65-95 aralığı 0-100'e yayılır; tablolar Hakkında sayfasında) ve ekranda açıktır (`fn/features.py`, `fit`). 11 oyuncunun da rolü gerekir; rolü olmayan varsa adı yazılır, puan verilmez. Kod: `fn/web/squad.py` (`/api/squad`), `static/kadro.js`, `kadro.css`.
- **Yaklaşık roller** (`fn/approx.py`): rolleri ayıran statların çoğu elimizde olmadığı için eldeki statlardan tahmin edilir ve ekranda "yaklaşık" yazar. **Etiketler tam doğru değildir, ileride düzeltilmeli.** Formüller `fn/data/approx_roles.json` (StatsBomb Open Data 2015/16), oyuncuların ilk 11'de oynadığı yerler `fn/data/spots.csv.gz` (depoda yok, `tools/mevki_dosyasi.py` üretir). Formüller, güvenilirlikleri ve bilinen hatalar Hakkında sayfasında. Oyuncular tablosunda "Rol etiketi" ve "Rozetler" sütunları ve etikete göre süzme vardır (`fn/web/labels.py`; etiketler bellekte tutulur, tablo yenilenince yeniden hesaplanır). Gerçek statlar gelince `fn/roles.py` onları kullanır.
- **Kaleci rolleri** (`fn/keepers.py`): eldeki statlardan tahmin edilemediği için 5 büyük ligin ölçülmüş kaleci statlarından hesaplanır (`fn/data/keepers.csv.gz`, depoda yok, `tools/kaleci_dosyasi.py` üretir; 2017/18'den 2024/25'in ilk haftalarına kadar, Premier Lig'de 2024/25'in tamamı; önceki 2 sezon da katılır). Diğer liglerdeki kalecilere rol verilmez. **Veri FBref/Opta kaynaklı olduğu için paylaşılmaz; site yayına açılmadan lisanslı kaynakla değişecek.**
- **Çok yakında (altyapı hazır, sekme kapalı):** Hazır şablonlar (`fn/scout_templates.py`), Takımlar (takım profili) ve Gelişim / Yükselen yıldızlar (`fn/web/insights.py`). Veri gelince `fn/features.py` içinde `enabled=True` yapılır.
- Satıra tıklayınca oyuncunun tüm statları açılır. Arama kaydedilebilir (girişliyken hesapta, girişsizken tarayıcıda saklanır) ve CSV olarak Excel'e aktarılabilir.
- Kod: `fn/web/search.py` (arama ve anlık yüzdelik), `fn/web/app.py` (FastAPI), `fn/web/static/` (ekran; derleme adımı yok).

## Klasörler

| Yol | İçerik |
| --- | --- |
| `fn/leagues.py` | 28 lig ve API-Football numaraları |
| `fn/stats_catalog.py` | İstatistik kataloğu (Türkçe adlar, gruplar, kaynaklar, formüller) |
| `fn/ranking.py` | Yüzdelik dilim, sıralama ve süre sınıfı kuralları |
| `fn/db.py` | Veritabanı tabloları |
| `fn/sources/api_football/` | API-Football istemcisi ve eşleme dosyası |
| `fn/pipeline/` | Çek (`fetch`), yükle (`load`), hesapla (`derive`) |
| `fn/positions.py` | 7 mevki: oyuncu eşleştirme, diziliş çözümü, mevki grupları |
| `fn/overall.py` | Overall puan kuralı, lig katsayıları ve mevki ağırlıkları |
| `fn/similar.py` | Benzer oyuncu hesabı |
| `fn/compare.py`, `static/compare.js`, `static/compare.css` | Oyuncu karşılaştırma ekranı |
| `fn/roles.py`, `fn/scout_templates.py`, `fn/features.py` | Rol etiketleri, hazır şablonlar, "çok yakında" anahtarları |
| `fn/uyum.py` | Uyum puanı: görev tabloları, şemalar, kesintiler, uyarılar |
| `fn/web/` | Site: `app.py` (FastAPI), `search.py` (arama), `tactics.py` (taktik kadroları), `quiz.py` (günün sorusu), `static/` (ekran) |
| `tools/demo.py` | Uydurma verilerle demo |
| `fn/data/README.md` | Depoda olmayan veri dosyaları ve nasıl üretildikleri |
| `tests/` | Otomatik testler |
| `*.bat` | Windows'ta çift tıklanan dosyalar (aşağıda) |
| `data/` | SQLite veritabanı dosyası (GitHub'a yüklenmez) |
| `.env` | API anahtarı ve ayarlar (GitHub'a yüklenmez) |

## Windows'ta kurulum

1. Python 3.12 veya üstünü kur (kurulumda "Add python.exe to PATH" işaretli olsun).
2. Bu klasörde `kurulum.bat` dosyasına çift tıkla.
3. Oluşan `.env` dosyasını Not Defteri ile aç, `API_FOOTBALL_KEY=` satırına anahtarını yaz, kaydet.

## Çift tıklanan dosyalar (.bat)

| Dosya | Ne zaman |
| --- | --- |
| `kurulum.bat` | İlk kurulumda bir kez: sanal ortam, kütüphaneler, `.env`, veritabanı |
| `baslat.bat` | Bir kez: 28 ligin 2024 sezonunu sıraya koyar, otomatik görevi kurar, ilk turu başlatır |
| `site.bat` | Siteyi açmak istediğinde |
| `gunluk.bat` | Elle açılmaz; otomatik görev bunu çalıştırır |
| `gorev_guncelle.bat` | Otomatik görevin ayarı değişirse görevi yeniden kurar ve bir tur çalıştırır |
| `gorev_kontrol.bat` | Otomatik görev çalışıyor mu diye bakmak için; sonucu `logs\gorev.txt`'ye yazar |

## Otomatik veri çekme

Windows Görev Zamanlayıcı'da "Football Nerdy gunluk veri" adlı görev, bilgisayar açıkken saatte bir `gunluk.bat`'ı (yani `python -m fn daily`) çalıştırır. Günlük istek hakkı bitince tur hiçbir şey yapmadan biter, ertesi gün kaldığı yerden devam eder. Bilgisayar o saatte kapalıysa açılınca ilk fırsatta çalışır. İki tur üst üste binmesin diye çalışırken `data\calisiyor.lock` dosyası durur. Kayıtlar `logs\gunluk.log`, son durum `logs\durum.txt` içinde.

## Komutlar

Klasörde bir terminal açıp `.venv\Scripts\python -m fn <komut>` yaz:

| Komut | Ne yapar |
| --- | --- |
| `verify-leagues` | 28 ligin numarasını API'den kontrol eder (1 istek) |
| `init-db` | Veritabanı tablolarını oluşturur (`kurulum.bat` çalıştırır) |
| `plan 2024` | 2024/25 sezonu için 28 ligi sıraya koyar (`plan 2024 TUR1`: sadece Süper Lig) |
| `unplan 2025` | O sezonun sırada bekleyen işlerini siler |
| `fetch --max 5` | Sıradan en fazla 5 sayfa çeker |
| `load` | Yeni çekilen veriyi veritabanına işler (`load --all`: hepsini baştan) |
| `build` | Arama tablosunu (90 dk, en iyi %X, sıralama) yeniden üretir |
| `daily` | `fetch` + `load` + `build` |
| `status` | Ne kadar veri var, sırada ne bekliyor |
| `site` | Siteyi açar (`site.bat` bunu çalıştırır) |

Takvim yılına göre oynanan liglerde (Brezilya, Arjantin, Uruguay, Ekvador, Kolombiya, Norveç) `plan 2024` 2024 sezonunu sıraya koyar.

API-Football ücretsiz planı sadece 2022-2024 sezonlarını açıyor (Aralık 2026'da denendi).

## Testler

`.venv\Scripts\python -m pytest`
