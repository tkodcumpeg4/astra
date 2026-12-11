# Astra Community — Discord Kurulum (Provisioning) & Serve Botu Araştırma Raporu

Bu rapor, kurucu üye onayı ve parametrik ayarlarla sıfırdan Discord sunucusu kurabilen (*Server Provisioning*), ardından yazılım geliştiricileri, yapay zekâ üreticileri, pixel artist'ler ve tasarımcılar için 7/24 topluluk hizmeti veren (*Serve*) profesyonel Discord botlarının mimari standartlarını ve **Astra Bot v2** özellik setini özetler.

---

## 1. İki Aşamalı Bot Paradigması: "Provision (Kurulum)" + "Serve (Hizmet)"

Standart moderasyon veya genel sohbet botlarından farklı olarak **Kurulum + Yönetim** botları iki ayrı yaşam döngüsüne sahiptir:

1. **Aşama 1 — Infrastructure Provisioning (Kurucu Onaylı Kurulum):**
   - Bot sunucuya davet edildikten sonra otomatik olarak hiçbir şeyi değiştirmez; **Kurucu Üye (`guild.owner_id` veya yetkili `ASTRA_FOUNDER_IDS`)** izni olmadan kanal/rol oluşturmaz.
   - Kurucu (veya kurucunun canlı butonla onayladığı bir yönetici) parametreleri belirler: topluluk tipi (`community`, `tech_dev`, `creative_gaming`, `minimal`), dil (`tr`/`en`), güvenlik seviyesi (`low`/`medium`/`high`), kanal isimlendirme estetiği (`aesthetic`/`clean`/`plain`), Astra `Monolith Ink` görsel teması ve aktif edilecek modüller.
   - Bot önce **Dry-Run / Önizleme** sunar, onay geldiğinde **idempotent** şekilde rolleri, izin matrisini (`PermissionOverwrite`), kategorileri, kanalları, sunucu logosunu ve kalıcı etkileşim panellerini kurar.

2. **Aşama 2 — Steady-State Serving (Kurulum Sonrası Sürekli Hizmet):**
   - Kurulum tamamlandığında konfigürasyon veritabanına (`SQLite WAL`) kaydedilir ve aynı bot kesintisiz şekilde giriş kapısı, destek sistemi, üretici etkileşim döngüleri ve moderasyon kalkanlarını yürütür.

---

## 2. Kritik Tasarım İlkeleri ve Güvenlik Standartları

### A. Kurucu İzni ve İki Adımlı Onay (*Founder Guard*)
- Sunucuyu toplu olarak yeniden yapılandıran komutlar yanlışlıkla tetiklenmemelidir.
- Komutu çağıran kullanıcının `guild.owner_id`, `.env` içindeki `ASTRA_FOUNDER_IDS` ya da veritabanında yetkilendirilmiş yardımcı kurucu olup olmadığı doğrulanır; yönetici bir kullanıcı `/kurulum` başlatmak isterse kurucuyu etiketleyen **"Kurucu Onayı Ver"** kartı açılır.

### B. İdempotent Kurulum ve Geri Alma (*Idempotency & Rollback*)
- Oluşturulan her rol, kategori, kanal ve panel mesajı `(guild_id, entity_type, slug) -> discord_id` eşlemesiyle kalıcı veritabanına (`provisioned_entities`) kaydedilir.
- Tekrar çalıştırmada kopya kanal açmak yerine mevcut nesneler güncellenir; `/kurulum-geri-al` yalnızca botun oluşturduğu varlıkları temizler.

### C. Rol Hiyerarşisi ve En Az Ayrıcalık İzin Matrisi
- Katmanlı yapı: `Kurucu` / `Yönetici` / `Moderatör` / `Destek Ekibi` → `Astra VIP` & İlgi Alanı Rolleri → `Astra Üyesi` → `Kayıtsız` → `@everyone`.

### D. `discord.py 2.x` Persistent Views (Kalıcı Arayüzler)
- Tüm uzun ömürlü paneller (`VerificationView`, `RoleSelectionView`, `TicketLauncherView`, `TicketControlView`, `PollView`, `SuggestionVoteView`, `TempVoiceControlView`) `timeout=None` ve deterministik `custom_id` (`astra:...`) ile çalışır; bot veya Docker konteyneri yeniden başlasa bile eski mesajlardaki butonlar SQLite üzerinden kesintisiz çalışmaya devam eder.

---

## 3. Geliştirici, Tasarımcı & Üretici Toplulukları İçin v2 Özellik Araştırması

Yazılım ve tasarım topluluklarında rastgele mesaj sayısına dayalı "chat XP" sistemleri gürültü ve spam üretirken, **akran doğrulaması (peer recognition)**, **içerik kürasyonu**, **yapılandırılmış problem çözme** ve **co-work ses kontrolü** gerçek etkileşimi artırır. Araştırma sonucunda Astra Bot v2'ye eklenen 7 temel modül:

### 1. ⭐ Starboard / Öne Çıkanlar Vitrini (`starboard_entries`)
- **Problem:** `#yazilim-ve-ai` veya `#pixel-ve-tasarim` içinde paylaşılan değerli kod parçaları, mimari diyagramlar ve tasarımlar sohbet akışında kaybolur.
- **Çözüm:** Bir mesaj belirlenen eşik kadar (`starboard_threshold`, varsayılan `3`) `⭐` veya `🌻` tepkisi aldığında bot mesajı, görsel ekini ve doğrudan bağlantı linkini otomatik olarak sunucunun `#proje-vitrini` / `#vitrin` (`showcase`) kanalına taşır.
- **Anti-Suistimal & İdempotensi:** Kendi mesajına yıldız verme (`self-star`) sayılmaz; aynı mesaj ikinci kez paylaşılmaz, yıldız sayısı arttıkça vitrin kartındaki sayaç canlı güncellenir.

### 2. 🤝 Akran İtibarı (Reputation / Kudos) & Otomatik VIP Terfisi (`reputation_logs`)
- **Problem:** `#kod-yardim` ve tasarım eleştirisi kanallarında başkalarına vakit ayıran üyelerin katkısı görünmez kalır.
- **Çözüm:** `/tesekkur @uye sebep` komutuyla üyeler birbirine teşekkür ederek `+1 İtibar` kazandırır (spam önlemek için aynı kişiye teşekkürde bekleme süresi uygulanır ve kendine teşekkür engellenir). `/cozuldu` ile çözülen teknik konularda yardımcı üyeye otomatik `+2 İtibar` verilir.
- **Kilometre Taşı Ödülü & Liderlik:** İtibar puanı `10` seviyesine ulaşan üyelere sunucudaki `★ Astra VIP` rolü otomatik tanımlanır. `/liderlik` komutu en çok katkı sağlayan üyeleri sıralar; `/profil` kartı itibar, çözülen konu ve vitrin istatistiklerini gösterir.

### 3. 💡 Oylamalı & Otomatik Başlıklı Öneri Sistemi (`suggestions` + `SuggestionVoteView`)
- **Problem:** Tek satırlık öneriler sohbette kaybolur veya ana kanalı tartışmayla doldurur.
- **Çözüm:** `/oneri` komutu öneriyi `#fikir-ve-oneri` (`ideas`) kanalına kalıcı `👍 Destekle` / `👎 Katılmıyorum` butonlarıyla gönderir ve hemen altında özel bir tartışma alt başlığı (`Thread`) açar. Yetkililer `/oneri-durum` ile öneriyi `İnceleniyor`, `Onaylandı`, `Uygulandı` veya `Reddedildi` durumuna geçirip resmi not ekleyebilir.

### 4. ✅ Teknik Soru & Thread Çözücü (`/cozuldu`)
- **Problem:** `#kod-yardim` alt başlıklarında hangi sorunun çözüldüğü, hangisinin hâlâ cevap beklediği anlaşılmaz.
- **Çözüm:** Konu sahibi veya moderatör alt başlık içinde `/cozuldu yardimci:@uye ozet:...` çalıştırdığında başlık `[ÇÖZÜLDÜ]` olarak işaretlenir, çözüm özeti sabitlenir, yardımcıya `+2 İtibar` eklenir ve başlık arşivlenir.

### 5. 🎛️ VoiceMaster Tarzı Geçici Ses Odası Kontrolü (`TempVoiceControlView` + `/ses`)
- **Problem:** `➕ Özel Oda Oluştur` ile açılan co-work odalarında oda sahibinin odayı kilitlemesi, kişi limiti koyması veya başlığını çalışma konusuna göre değiştirmesi gerekir.
- **Çözüm:** Oda açıldığı anda ses kanalının metin sohbetine kalıcı kontrol paneli (`🔒 Kilitle`, `🔓 Aç`, `✏️ Oda Adı`, `👥 Limit`) bırakılır ve `/ses kilitle|ac|ad|limit|devret` komutlarıyla tam kontrol sağlanır.

### 6. 📚 Bilgi Bankası Etiketleri (`/etiket`) & ⏰ Kalıcı Hatırlatıcılar (`/hatirlat`)
- **Bilgi Bankası (`tags`):** Sık sorulan kurulum adımları, tasarım paletleri ve repo linkleri `/etiket ekle` ile kaydedilir, `/etiket goster` (otomatik tamamlamalı) ile tek komutla çağrılır.
- **Kalıcı Hatırlatıcı (`reminders`):** `/hatirlat sure:45m mesaj:...` (`10s`, `30m`/`30dk`, `2h`/`2sa`, `1d`/`1g`) SQLite üzerinde saklanır; bot yeniden başlasa bile arka plan döngüsü zamanı gelen hatırlatmaları kaçırmaz.

### 7. 📌 Sağ Tık Yer İmi (Context Menu) & 🚨 Anti-Raid Kalkanı
- **Mesaj Yer İmi (`📌 Yer İmine Ekle`):** Herhangi bir mesaja sağ tıklayıp `Apps -> 📌 Yer İmine Ekle` seçildiğinde bot mesaj içeriğini, eklerini ve orijinal mesaj bağlantısını kullanıcının DM kutusuna özel arşiv kartı olarak gönderir.
- **Anti-Raid Kalkanı (`/mod raid-kalkan` + Otomatik Join-Spike Tespiti):** Kısa pencerede (`12 sn` içinde `6+` katılma) ani bot baskını algılandığında sunucu doğrulama seviyesini otomatik yükseltir ve `#denetim-log` kanalına alarm gönderir.

---

## 4. Parametrik Şablon Özeti

| Parametre | Seçenekler | Etkisi |
| :--- | :--- | :--- |
| **`preset` (Şablon)** | `community`, `tech_dev`, `creative_gaming`, `minimal` | Rol seti, proje/uzmanlık kanalları ve ses odası mimarisini belirler |
| **`language` (Dil)** | `tr`, `en` | Tüm kategori, kanal, rol, kural ve sistem embed metinlerini üretir |
| **`security_level` (Güvenlik)** | `low`, `medium`, `high` | Doğrulama zorunluluğu, `@everyone` kilidi, slowmode, Auto-Mod ve Anti-Raid hassasiyeti |
| **`channel_style` (Kanal Stili)** | `aesthetic` (`⌈📜⌉・kurallar`), `clean` (`📜-kurallar`), `plain` (`kurallar`) | Tüm kanal adlarının görsel biçimini belirler |
| **`brand_theme` (Monolith Ink)** | `monolith_dark`, `pure_black`, `monolith_white`, `paper_light`, `monolith_transparent` | Sunucu ikonu (`1x1_botanical_bust.png`), banner (`16x9_cinematic_banner.png`) ve Embed rengi |
| **`starboard_threshold`** | `1..25` (varsayılan `3`) | Bir mesajın `#proje-vitrini` / `#vitrin` kanalına çıkması için gereken `⭐`/`🌻` sayısı |
