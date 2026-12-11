# Astra Community Discord Botu v2 (Kurulum + 7/24 Topluluk & Üretici Servisi)

Astra Discord sunucusunu **kurucu üyenin izni ve seçilen parametrelerle** sıfırdan kuran (*Provisioning*), ardından yazılımcılar, yapay zekâ üreticileri, pixel artist'ler ve tasarımcılar için 7/24 topluluk yönetimi, içerik kürasyonu ve otomasyon hizmeti sunan (*Serve*) modüler `discord.py 2.7+` botu.

## Kurulum & Çalıştırma

### 1. Bağımlılıklar
```bash
pip install -r bot/requirements.txt
```

### 2. Discord Bot İzinleri (Developer Portal)
1. **Discord Developer Portal -> Applications -> Bot** sekmesinden token oluşturun.
2. **Privileged Gateway Intents** bölümünde şu iki seçeneği açın:
   - `SERVER MEMBERS INTENT` (hoş geldiniz rolü, doğrulama & anti-raid kalkanı için)
   - `MESSAGE CONTENT INTENT` (Auto-Mod & denetim logu için)
3. **OAuth2 -> URL Generator** üzerinden `bot` + `applications.commands` kapsamlarını ve `Administrator` iznini seçerek botu sunucuya davet edin.
4. `bot/.env.example` dosyasını `bot/.env` olarak kopyalayın ve `DISCORD_TOKEN` değerini yapıştırın.

### 3. Tokensiz Kontrol, Test & Önizleme
```bash
# Modülleri, 5 Monolith Ink logosunu, SQLite şemasını, 4 Cog'u ve tüm komutları doğrula:
python -m bot.main --check

# Tüm birim ve entegrasyon testlerini çalıştır:
python -m unittest discover -s bot/tests -v

# Parametrik şablon önizlemesi al (Discord'a bağlanmadan):
python -m bot.main --dry-run --preset tech_dev --security high --style aesthetic --theme monolith_dark --lang tr
```

### 4. Botu Başlatma (Yerel veya Docker)
```bash
# Doğrudan Python ile:
python -m bot.main

# Docker / Zorven imajı ile:
docker run -d --name astra-bot --restart always --env-file bot/.env -v astra-bot-data:/data ghcr.io/tkodcumpeg4/astra/bot:latest
```

## Başlıca Özellikler & Komutlar (`21 Slash Komutu + Sağ Tık Yer İmi`)

### ⚙️ Aşama 1: Kurucu Onaylı Sunucu Kurulumu
- **`/kurulum`** — İnteraktif parametre sihirbazını açar veya doğrudan şablon/dil/güvenlik/kanal stili/tema parametreleriyle kurulumu başlatır (`FounderConsentView` korumalı).
- **`/kurulum-onizle`** — Sunucuda değişiklik yapmadan kurulacak tüm rol ve kanalları raporlar.
- **`/kurulum-durum`** — Aktif kurulum ayarlarını ve yönetilen varlık sayılarını gösterir.
- **`/kurulum-geri-al onay:True`** — Kurucu onayıyla botun oluşturduğu yapıları güvenle kaldırır.
- **`/astra-ayar`** — Güvenlik seviyesi, marka teması, karşılama metni, özel ses, loglama ve `⭐` vitrin yıldız eşiğini (`yildiz_esigi`) canlı günceller.
- **`/panelleri-yenile`** — Doğrulama, rol seçimi ve destek panellerini yeniden yerleştirir.

### 🌻 Aşama 2: Geliştirici & Tasarımcı Topluluk Sistemleri (v2)
- **⭐ Otomatik Vitrin Kürasyonu (Starboard):** Eşik kadar (`varsayılan: 3`) `⭐` veya `🌻` alan değerli kod/tasarım mesajlarını görselleriyle birlikte otomatik `#proje-vitrini` / `#vitrin` kanalına taşır ve sayacı canlı günceller.
- **`/tesekkur` & `/liderlik` (Akran İtibarı):** Yardımcı olan üyelere `+1 İtibar` verir (15 dk bekleme korumalı); `10` itibara ulaşan üyelere otomatik **`★ Astra VIP`** rolü tanımlar.
- **`/cozuldu` (Teknik Soru Çözücü):** Yardım alt başlıklarını `[ÇÖZÜLDÜ]` olarak işaretleyip arşivler ve yardımcı üyeye `+2 İtibar` kazandırır.
- **`/oneri` & `/oneri-durum`:** Kalıcı `👍 / 👎` oylama butonlu ve otomatik tartışma alt başlıklı öneri sistemi (`İnceleniyor`, `Onaylandı`, `Uygulandı`, `Reddedildi` iş akışı).
- **`/ses kilitle|ac|ad|limit|devret` + Oda Kontrol Paneli:** `➕ Özel Oda Oluştur` ile açılan geçici co-work ses odalarının içine butonlu kontrol kartı gönderir ve tam yönetim sunar.
- **`/etiket goster|ekle|sil|liste`:** Otomatik tamamlamalı bilgi bankası ve kod/rehber kartları.
- **`/hatirlat` & `/hatirlatmalarim`:** SQLite kalıcı zamanlayıcı (`15dk`, `2sa`, `1g`, `1sa30dk`).
- **Sağ Tık `Apps -> 📌 Yer İmine Ekle`:** Herhangi bir mesajı bağlantısı ve ekleriyle kullanıcının DM kutusuna arşivler.
- **`/duyuru`, `/anket`, `/sunucu-bilgi`, `/profil`, `/yardim`** — Resmi Monolith Ink duyuruları, canlı bar grafikli anketler ve gelişmiş üretici profil kartı.

### 🛡️ Moderasyon, Auto-Mod & Anti-Raid Kalkanı
- **`/mod uyar|uyarilar|temizle|sustur|at|yasakla|yavas-mod|kilitle|kilit-ac|raid-kalkan`**
- **Otomatik Anti-Raid Kalkanı:** `12` saniye içinde ani toplu hesap girişi algılandığında sunucu doğrulama seviyesini otomatik yükseltir ve `#denetim-log` kanalına alarm verir.
