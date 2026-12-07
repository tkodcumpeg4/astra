# Astra Community Discord Botu (Kurulum + Serve)

Astra Discord sunucusunu **kurucu üyenin izni ve seçilen parametrelerle** sıfırdan kuran (*Provisioning*), ardından 7/24 topluluk yönetimi ve otomasyon hizmeti sunan (*Serve*) modüler `discord.py 2.x` botu.

## Kurulum & Çalıştırma

### 1. Bağımlılıklar
```bash
pip install -r bot/requirements.txt
```

### 2. Discord Bot İzinleri (Developer Portal)
1. **Discord Developer Portal -> Applications -> Bot** sekmesinden token oluşturun.
2. **Privileged Gateway Intents** bölümünde şu iki seçeneği açın:
   - `SERVER MEMBERS INTENT` (hoş geldiniz rolü & doğrulama için)
   - `MESSAGE CONTENT INTENT` (Auto-Mod & denetim logu için)
3. **OAuth2 -> URL Generator** üzerinden `bot` + `applications.commands` kapsamlarını ve `Administrator` (veya `Manage Roles`, `Manage Channels`, `Manage Guild`, `Moderate Members`, `Move Members`) izinlerini seçerek botu sunucuya davet edin.
4. `bot/.env.example` dosyasını `bot/.env` olarak kopyalayın ve `DISCORD_TOKEN` değerini yapıştırın. (Opsiyonel: `ASTRA_FOUNDER_IDS` ile sunucu sahibi dışındaki ek kurucu ID'lerini virgülle ekleyin.)

### 3. Tokensiz Kontrol & Önizleme
```bash
# Modülleri, 5 Monolith Ink logosunu, SQLite şemasını ve Cog'ları doğrula:
python -m bot.main --check

# Parametrik şablon önizlemesi al (Discord'a bağlanmadan):
python -m bot.main --dry-run --preset tech_dev --security high --style aesthetic --theme monolith_dark --lang tr
```

### 4. Botu Başlatma
```bash
python -m bot.main
```

## Başlıca Slash Komutları

- **`/kurulum`** — İnteraktif parametre sihirbazını açar veya doğrudan şablon/dil/güvenlik/kanal stili/tema parametreleriyle kurulumu başlatır. Kurucu dışında bir yönetici çalıştırırsa sunucu kurucusunu etiketleyip **"Kurucu Onayı Ver"** kartı çıkarır.
- **`/kurulum-onizle`** — Sunucuda değişiklik yapmadan kurulacak tüm rol ve kanalları raporlar.
- **`/kurulum-durum`** — Aktif kurulum ayarlarını ve yönetilen varlık sayılarını gösterir.
- **`/kurulum-geri-al onay:True`** — Kurucu onayıyla botun oluşturduğu yapıları güvenle kaldırır.
- **`/astra-ayar`** — Kurulumdan sonra güvenlik seviyesi, tema, karşılama mesajı ve modülleri canlı günceller.
- **`/duyuru`**, **`/anket`**, **`/sunucu-bilgi`**, **`/profil`**, **`/mod ...`**, **`/yardim`** — Kurulum sonrası topluluk & moderasyon hizmetleri.
