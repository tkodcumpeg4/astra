# Astra Community (`astra.zorven.app`)

Yazılım mühendisliği, yapay zekâ, pixel art ve dijital tasarım üreticilerinin topluluk web sitesi, marka kiti ve `discord.py` Discord sunucu kurulum/yönetim botu.

- **Resmi Web Sitesi:** https://astra.zorven.app
- **GitHub Deposu:** https://github.com/tkodcumpeg4/astra

---

## Web Sayfaları & Discord Doğrulama Linkleri

| Sayfa | Canlı URL (`astra.zorven.app`) | Görevi |
| :--- | :--- | :--- |
| `index.html` | https://astra.zorven.app/ | Topluluk ana sayfası, interaktif Discord sunucu önizlemesi |
| `bot.html` | https://astra.zorven.app/bot.html | Astra Bot tanıtımı, `/kurulum` simülatörü ve Discord Developer Portal doldurma merkezi |
| `brand.html` | https://astra.zorven.app/brand.html | Monolith Ink piksel ayçiçeği marka kiti, `5` palet × `4` SIL OFL 1.1 font × `6` oran PNG/SVG üreticisi |
| `terms.html` | https://astra.zorven.app/terms.html | Discord App Verification için çift dilli (TR/EN) Hizmet Koşulları |
| `privacy.html` | https://astra.zorven.app/privacy.html | Discord App Verification için çift dilli (TR/EN) Gizlilik Politikası |

## Dizin Yapısı

- `web/` — **Doğrudan statik hosta atılmaya hazır bağımsız web sitesi paketi** (`index.html`, `bot.html`, `brand.html`, `terms.html`, `privacy.html` ve `web/assets/`)
- `bot/` — Kurucu onaylı & idempotent Discord sunucu kurulum ve 7/24 yönetim botu (`bot/README.md`)
- `Dockerfile` & `zorven.yaml` — `astra-bot` konteyner imajı ve Zorven Apps (`strategy: recreate`, kalıcı `/data` SQLite birimi) dağıtım tanımı
- `generate_logos.py` — Pixel-art + vektörel hibrit logo üretim hattı (`assets/` altına yazar, bkz. `RESEARCH.md`)

## Hızlı Doğrulama & Docker

```bash
# Bot birim testleri ve modül kontrolü:
python -m unittest discover -s bot/tests -v
python -m bot.main --check

# Docker imajını derle ve çalıştır:
docker build -t astra-bot:latest .
docker run -d --name astra-bot --restart unless-stopped --env-file bot/.env -v astra-bot-data:/data astra-bot:latest
```
