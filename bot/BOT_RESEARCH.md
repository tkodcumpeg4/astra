# Astra Community — Discord Kurulum (Provisioning) & Serve Botu Araştırma Raporu

Bu rapor, kurucu üye onayı ve parametrik ayarlarla sıfırdan Discord sunucusu kurabilen (*Server Provisioning*), ardından 7/24 sunucu hizmeti veren (*Serve*) profesyonel Discord botlarının (Xenon, Wick, Carl-bot, Ticket Tool ve kurumsal topluluk botları) nasıl çalıştığını, temel özelliklerini ve `discord.py 2.x` ile doğru mimari standartlarını özetler.

---

## 1. İki Aşamalı Bot Paradigması: "Provision (Kurulum)" + "Serve (Hizmet)"

Standart moderasyon veya eğlence botlarından farklı olarak **Kurulum + Yönetim** botları iki ayrı yaşam döngüsüne sahiptir:

1. **Aşama 1 — Infrastructure Provisioning (Kurucu Onaylı Kurulum):**
   - Bot sunucuya davet edildikten sonra otomatik olarak hiçbir şeyi değiştirmez; **Kurucu Üye (`guild.owner_id` veya yetkili `ASTRA_FOUNDER_IDS`)** izni olmadan kanal/rol oluşturmaz.
   - Kurucu (veya kurucunun canlı butonla onayladığı bir yönetici) parametreleri belirler: topluluk tipi (`community`, `tech_dev`, `creative_gaming`, `minimal`), dil (`tr`/`en`), güvenlik seviyesi (`low`/`medium`/`high`), kanal isimlendirme estetiği (`aesthetic`/`clean`/`plain`), Astra `Monolith Ink` görsel teması ve aktif edilecek modüller.
   - Bot önce **Dry-Run / Önizleme** sunar, onay geldiğinde **idempotent** şekilde rolleri, izin matrisini (`PermissionOverwrite`), kategorileri, kanalları, sunucu logosunu ve kalıcı etkileşim panellerini kurar.

2. **Aşama 2 — Steady-State Serving (Kurulum Sonrası Sürekli Hizmet):**
   - Kurulum tamamlandığında konfigürasyon veritabanına (`SQLite`) kaydedilir ve aynı bot kesintisiz şekilde:
     - **Karşılama & Doğrulama Kapısı** (`on_member_join` + butonlu kurallar/üye rolü geçişi),
     - **Self-Service Rol Seçimi** (ilgi alanı ve bildirim rolleri),
     - **Ticket (Destek/Başvuru) Sistemi** (Modal form, özel kanal açma, üstlenme, `.txt` transcript dökümü),
     - **Otomatik Geçici Ses Odaları (Join-to-Create)** (`on_voice_state_update`),
     - **Auto-Mod & Denetim Logları** (güvenlik seviyesine bağlı davet/spam/mention koruması + silinen/düzenlenen mesaj logları),
     - **Duyuru, Butonlu Canlı Anket ve Moderasyon Komutları** (`/duyuru`, `/anket`, `/mod ...`)
     hizmetlerini sunar.

---

## 2. Kritik Tasarım İlkeleri ve Güvenlik Standartları

### A. Kurucu İzni ve İki Adımlı Onay (*Founder Guard*)
- Sunucuyu toplu olarak yeniden yapılandıran komutlar (`Administrator` yetkisine sahip diğer yöneticiler tarafından bile) yanlışlıkla tetiklenebilir.
- **Doğru Yaklaşım:**
  1. Komutu çağıran kullanıcının `guild.owner_id`, `.env` içindeki `ASTRA_FOUNDER_IDS` ya da kurucu tarafından veritabanında yetkilendirilmiş yardımcı kurucu olup olmadığını doğrulamak.
  2. Yönetici bir kullanıcı `/kurulum` başlatmak isterse kurucuyu etiketleyip yalnızca **Kurucu Üye'nin tıklayabileceği** bir **"Kurucu Onayı Ver"** kartı göstermek.
  3. Kurulum öncesi mutlaka hangi rol/kanalların oluşturulacağını gösteren **Önizleme (Dry-Run)** sunmak.

### B. İdempotent Kurulum ve Geri Alma (*Idempotency & Rollback*)
- Kurulum komutunun ikinci kez çalıştırılması sunucuda kopya kanallar (`#kurallar`, `#kurallar`...) oluşturmamalıdır.
- **Doğru Yaklaşım:** Oluşturulan her rol, kategori, kanal ve panel mesajı `(guild_id, entity_type, slug) -> discord_id` eşlemesiyle kalıcı veritabanına (`provisioned_entities`) kaydedilir.
  - Tekrar çalıştırmada bot önce ID ile mevcut nesneyi arar (bulamazsa isim eşleşmesine bakar); varsa güncelleyip renk/izin senkronize eder, yoksa oluşturur.
  - Hatalı kurulumda `/kurulum-geri-al` yalnızca botun oluşturduğu kayıtlı varlıkları temizleyerek sunucuyu eski hâline yaklaştırır.

### C. Rol Hiyerarşisi ve En Az Ayrıcalık İzin Matrisi
- Discord'da bot rolü kendi üstündeki rolleri yönetemez ve `@everyone` varsayılan izinleri kontrol edilmezse özel kanallar sızabilir.
- **Katmanlı Hiyerarşi:**
  1. `Kurucu` / `Yönetici` / `Moderatör` / `Destek Ekibi` (Yönetim katmanı)
  2. `Astra VIP` ve şablona özel ilgi alanı rolleri (Rozet/bildirim katmanı)
  3. `Astra Üyesi` (Doğrulanmış topluluk erişimi)
  4. `Kayıtsız` (Doğrulama bekleyen giriş katmanı)
  5. `@everyone` (Yüksek/Orta güvenlikte yalnızca `#hoş-geldiniz`, `#kurallar` ve `#doğrulama` kanallarını görür)

### D. `discord.py 2.x` Persistent Views (Kalıcı Arayüzler)
- Discord UI butonları ve seçim menüleri normalde bot yeniden başlatıldığında (`Timeout`) çalışmayı durdurur.
- Bunu önlemek için tüm uzun ömürlü paneller (Doğrulama, Rol Seçimi, Ticket Başlatıcı, Ticket Kontrolleri, Canlı Anketler):
  - `timeout=None` ile tanımlanır,
  - Her buton benzersiz ve deterministik `custom_id` taşır (`astra:verify:confirm`, `astra:role:track_dev`, `astra:ticket:open:support` vb.),
  - Dinamik veri gerektiren anket gibi bileşenlerde durum `SQLite`'ta saklanır ve `setup_hook()` sırasında `bot.add_view(...)` ile kaydedilir.

### E. Rate-Limit Yönetimi ve Zarif Hata Yönetimi
- Discord API toplu kanal/rol açma uç noktalarında sıkı rate-limit uygular. `discord.py` dahili 429 bekleyişini yönetse de büyük kurulumlarda adım aralarına kontrollü `asyncio.sleep()` gecikmeleri koymak ve `discord.Forbidden` (bot rolü hiyerarşide aşağıda kalırsa) durumunda kullanıcıya net uyarı vermek gerekir.

---

## 3. Astra Community İçin Parametrik Şablon Tasarımı

Astra kimliğiyle doğrudan bütünleşmesi için bot şu parametreleri destekler:

| Parametre | Seçenekler | Etkisi |
| :--- | :--- | :--- |
| **`preset` (Şablon)** | `community`, `tech_dev`, `creative_gaming`, `minimal` | Rol seti, proje/uzmanlık kanalları ve ses odası mimarisini belirler |
| **`language` (Dil)** | `tr`, `en` | Tüm kategori, kanal, rol, kural ve sistem embed metinlerini üretir |
| **`security_level` (Güvenlik)** | `low`, `medium`, `high` | Doğrulama zorunluluğu, `@everyone` kilidi, slowmode (0s / 5s) ve Auto-Mod sertliği |
| **`channel_style` (Kanal Stili)** | `aesthetic` (`⌈📜⌉・kurallar`), `clean` (`📜-kurallar`), `plain` (`kurallar`) | Tüm kanal adlarının görsel biçimini belirler |
| **`brand_theme` (Monolith Ink)** | `monolith_dark`, `pure_black`, `monolith_white`, `paper_light`, `monolith_transparent` | Sunucu ikonu (`1x1_botanical_bust.png`), banner (`16x9_cinematic_banner.png`) ve Embed rengi |
| **Modül Anahtarları** | `verification`, `tickets`, `reaction_roles`, `welcome`, `voice_generator`, `logging`, `apply_branding` | Hangi kurulum ve *Serve* modüllerinin açılacağını tek tek seçme |
