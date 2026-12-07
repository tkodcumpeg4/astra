# Astra Community — Monolith Ink (Siyah / Beyaz / Şeffaf) & Estetik Vektörel Tipografi Araştırma Raporu

## 1. Kavramsal ve Teknik Mimari: Dik Gövde + Adaptif Monolith Ink Sel-Out

Dik duruşlu, geometrik ve gerçekçi/soyutsal pixel art ayçiçeği çizgisi korunarak marka kimliği **`Monolith Ink`** siyah-beyaz-şeffaf monokrom sistemi ve piksel formatında olmayan pürüzsüz, estetik, telifsiz vektörel tipografiyle (`SIL OFL 1.1`) güncellenmiştir:

1. **Dimdik Dikey Gövde (Zero Bend / Totem Duruşu):**
   - Gövde, merkez dikey eksen boyunca dümdüz yükselir; yaprak boğumları (*nodes*) ve çanak yapraklar (*calyx*) eksene simetrik oturur.
   - Tohum merkezi doğrudan tam sayı `(px, py)` piksel ızgarasında doldurularak yarı-tam yuvarlama boşlukları tamamen giderilmiş, 4×4 Bayer dithering ve 137.508° Fibonacci spiral doku korunmuştur.
2. **Siyah, Beyaz ve Şeffaf Zeminler İçin Adaptif `Sel-Out` Konturu:**
   - Koyu zeminlerde (`monolith_dark`, `pure_black`) aydınlık üst-sol kenarlar yumuşak orta-gri (`pt_edge_lit` / `st_edge_lit`) kullanırken, beyaz ve şeffaf zeminlerde (`monolith_white`, `paper_light`, `monolith_transparent`) taç yaprakların, yaprakların ve gövdenin **tüm çevresi** `#0F172A` / `#111827` koyu antrasit-mürekkep konturla sarılır; böylece çiçek `#FFFFFF` beyaz zeminde asla kaybolmaz.
   - `monolith_white` ve `monolith_transparent` temalarında metin gölgesi (`txt_sh = None`) devre dışı bırakılarak zemin/alfa temizliği ve yüksek tipografi okunaklılığı korunur.

---

## 2. Monolith Ink Zemin & Renk Varyasyonları (5 Tema)

| Tema Kodu | Adı & Kullanım Senaryosu | Zemin (`bg0 -> bg2`) | Kontur & Tonlama Karakteri |
| :--- | :--- | :---: | :--- |
| **`monolith_dark`** | **Monolith Ink Dark** *(Varsayılan Koyu)* | `#050608 -> #1D232E` | Obsidyen zemin, gravür gümüş (`#4B5563 -> #F9FAFB`) taç yapraklar, arduvaz yörünge |
| **`pure_black`** | **OLED Pure Black** *(Saf Siyah / OLED)* | `#000000 -> #121318` | Maksimum kontrast `#000000` zemin üzerinde saf platin ve `#FFFFFF` vurgular |
| **`monolith_white`** | **Pure White Ink** *(Saf Beyaz Baskı/Web)* | `#FFFFFF -> #F1F5F9` | `#FFFFFF` dış kenarlı zemin, tüm çevrede `#0F172A` mürekkep `sel-out`, gümüş-grafit Bayer geçiş |
| **`paper_light`** | **Technical Paper** *(Teknik Kâğıt)* | `#E2E8F0 -> #F8FAFC` | Arşitektonik parşömen/teknik çizim kâğıdı hissi, kömür (`#111827`) çizim ve net plan hatları |
| **`monolith_transparent`** | **Transparent Ink** *(Şeffaf PNG/SVG)* | `ALPHA (bg0..bg2 = None)` | Sıfır arka plan pikseli; beyaz, krem veya açık UI zeminlerine doğrudan yapışan mürekkep damga |

---

## 3. Estetik & Telifsiz Vektörel Font Sistemleri (SIL OFL 1.1)

Piksel-matris tipografisi tamamen kaldırılmış; **Astra** web sitesi ve logo sisteminde (`zorven.app` estetik standardı doğrultusunda `Plus Jakarta Sans` + `JetBrains Mono` ikilisi temel alınarak), tümü **SIL Open Font License 1.1 (OFL 1.1)** lisansıyla tamamen telifsiz ve yerel (`assets/fonts/*.woff2`, `*.ttf`) olarak paketlenen **4 rafine vektörel font ailesi** seçilmiştir:

1. **`plus_jakarta` — Plus Jakarta Sans *(PlusJakartaSans.ttf / .woff2 — SIL OFL 1.1)*** *(Varsayılan)*
   - Modern ürün ve web arayüzlerinde yüksek okunaklılık ve dengeli geometrik oranlar sunan değişken sans (`title_weight: 700`, `title_tracking: 0.04`, `sub_weight: 500`, `sub_tracking: 0.24`); hem web başlık/gövde metinlerinde hem de `ASTRA` logo kilidinde varsayılan fonttur.
2. **`outfit` — Outfit Geometric *(Outfit.ttf — SIL OFL 1.1)***
   - Temiz geometrik marka sans karakteri (`title_weight: 650`, `title_tracking: 0.04`, `sub_weight: 450`, `sub_tracking: 0.24`); amblem çizgileriyle yalın görsel denge kurar.
3. **`space_grotesk` — Space Grotesk *(SpaceGrotesk.ttf — SIL OFL 1.1)***
   - Mimari Neo-Grotesk teknik netlik (`title_weight: 650`, `title_tracking: 0.04`, `sub_weight: 450`, `sub_tracking: 0.24`); mühendislik ve yaratıcı topluluk kimliğini birleştirir.
4. **`jetbrains_mono` — JetBrains Mono *(JetBrainsMono.ttf / .woff2 — SIL OFL 1.1)***
   - Geliştirici ve CLI odaklı hassas monospace tipografi (`title_weight: 700`, `title_tracking: 0.02`, `sub_weight: 500`, `sub_tracking: 0.18`); web sayfalarında kod, rozet ve komut etiketlerinde kullanılır.

### Logo & Web Tipografi Araştırması: `zorven.app` Tipografi Disiplini ve `ASTRA` Kerning Analizi
1. **Web Arayüzü Rol Ayrımı (`--font-sans` vs `--font-mono`):**
   - `zorven.app` tasarım sisteminde olduğu gibi tüm sayfa gövdesi, navigasyon ve ana başlıklar self-hosted **`Plus Jakarta Sans`** değişken `.woff2` (`latin` + `latin-ext`, `font-weight: 400..800`, sıkı negatif başlık tracking'i `-0.025em`) ile sunulur.
   - **`JetBrains Mono`** ise yalnızca slash komutları (`/kurulum`), teknik rozetler, kod kopyalama blokları ve simülatör çıktılarında kullanılarak sayfa genelinde monospace yorgunluğu engellenir; CLS önleyici `Fallback` metrik düzeltmeleri tanımlanır.
2. **Logo Kilit Ağırlığı (`650–700`) ve Sıkı İzleme:**
   - Değişken (variable) `.ttf` dosyalarıyla ana `ASTRA` başlığı `650–700` ağırlıkta net varlık kazanırken, alt başlık `COMMUNITY` `450–500` ağırlık ve `0.18–0.24 em` izleme ile hiyerarşik olarak ayrıştırılmıştır.
3. **`"A-S-T-R-A"` Optik Çift Kerning (*Pair Kerning*):**
   - Sıkı temel izleme (`0.02–0.04 em`) üzerinde özel optik kerning tablosu (`A–S: -0.02`, `S–T: -0.01`, `T–R: -0.025`, `R–A: -0.04 em`) hem Python `Pillow` hem de HTML5 `<canvas>` metin motoruna uygulanmıştır.
4. **Kilit Yakınlığı (*Proximity*) ve Hibrit Üretim:**
   - **PNG Çıktıları (`assets/png/`):** Pixel-art gövde `NEAREST`, tipografi ve **`0.38 px`** kalınlığındaki ayırıcı çizgiler + `1.15 px` elmas sembolü **2× supersampled (`LANCZOS`)** olarak işlenir.
   - **SVG Çıktıları (`assets/svg/`):** Amblem `<g shape-rendering="crispEdges">`, tipografi ise `<g shape-rendering="geometricPrecision">` ile ayrı katmanlardadır.
   - **Konumlar:** `4×5` (`center_x: 36.0`, `title_y: 69.8`, `title_size: 8.6`, `divider_y: 75.5`, `divider_hw: 16.5`, `sub_y: 79.8`, `sub_size: 2.6`), `3×1` (`center_x: 83.0`, `title_y: 19.0`, `title_size: 12.0`, `divider_y: 27.2`, `divider_hw: 25.0`, `sub_y: 32.8`, `sub_size: 3.3`) ve `16×9` (`center_x: 102.5`, `title_y: 39.2`, `title_size: 11.4`, `divider_y: 48.2`, `divider_hw: 24.5`, `sub_y: 54.0`, `sub_size: 3.3`, noktalı hale yarıçapı `28 px`).

**Lisans & Telif Notu:** Kullanılan 4 font ailesinin tümü (*Plus Jakarta Sans*, *Outfit*, *Space Grotesk*, *JetBrains Mono* — yerel `assets/fonts/*`) **SIL Open Font License 1.1** altındadır. Ticari ve topluluk projelerinde telif ücreti olmadan serbestçe kullanılabilir.

---

## 4. Oranlar ve Varyasyon Matrisi

| Varyasyon Kodu | Oran | Doğal Piksel Boyutu | Kullanım Alanı |
| :--- | :---: | :---: | :--- |
| **`1x1_botanical_bust`** | `1:1` | `64 × 64 px` | **Ana İkon:** Dik gövdeli, 2 yapraklı, 24 yapraklı (12+12) ayçiçeği & yörünge halkası |
| **`1x1_abstract_monolith`** | `1:1` | `64 × 64 px` | **Soyut Kompozisyon:** 45° piksel elmas, dikey monolit çerçeve & kademeli çözülen kök |
| **`1x1_compact_emblem`** | `1:1` | `48 × 48 px` | **Kompakt Avatar:** Küçük alanlar için her pikseli sayılabilir dik gövdeli ikon |
| **`4x5_botanical_plate`** | `4:5` | `72 × 90 px` | **Tam Boy Tablo / Poster:** Uzun dik gövde, 3 yaprak, elmas geometri & vektörel `ASTRA` |
| **`3x1_editorial_wordmark`** | `3:1` | `144 × 48 px` | **Yatay Logo:** Solda dik gövdeli çiçek, sağda vektörel `ASTRA` & `COMMUNITY` |
| **`16x9_cinematic_banner`** | `16:9` | `160 × 90 px` | **Geniş Kapak:** Discord sunucu banner'ı, X/YouTube başlığı, web hero alanı |
