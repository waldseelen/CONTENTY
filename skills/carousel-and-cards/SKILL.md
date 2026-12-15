---
name: carousel-and-cards
description: >-
  Render brand-locked 4:5 Instagram carousels (1080x1350) and 16:9 X visual cards
  (1200x675) via local HTML/CSS + Playwright (`scripts/render_carousel.mjs`) with
  fail-loud DOM overflow/widow/font guards, contact-sheet preview, and `social_qc.py` gate.
---

# Carousel & Visual Cards (`carousel-and-cards`)

Canva veya harici SaaS gerektirmeden, `templates/carousel/` + Playwright Chromium ile piksel-kesin, Türkçe glif garantili `4:5` Instagram carousel ve `16:9` X görsel kartları üretir.

---

## 1. Gate 0 — Marka & Voice DNA Kilidi (Üretimden Önce Zorunlu)

Hiçbir slayt JSON'ı üretmeden önce şunları doğrula:
1. `studio/<id>/channel.json` → `visual_brand` içinde palet (`--bg`, `--ink`, `--accent`) ve tipografi tanımlı olmalı (tek vurgu rengi; neon/aurora/glassmorphism yasak).
2. `06-metadata/voice-dna.md` içinde ses tonu ve yasaklı kalıplar kilitli olmalı (`brand/anti-slop.json` ile birlikte).

---

## 2. 6–10 Slayt Anlatı Eğrisi (`4:5`, `1080×1350`)

1. **Slayt 1 (Hook):** 6–9 kelimelik gerilim/merak başlığı (`==vurgu==` ile en fazla 1–2 kelime renklendirilir).
2. **Slayt 2 (Bağlam / Yanlış Varsayım):** Okuyucunun bildiği ama eksik olan yaklaşım.
3. **Slayt 3–5 (Mekanizma / Kanıt):** Her slaytta **yalnızca tek fikir**, kısa paragraf veya en fazla 3 madde; min gövde fontu `28 px`.
4. **Slayt 6–8 (Karşılaştırma / Özet / Uygulama):** Somut adım veya karar tablosu (`callout` kutusuyla).
5. **Son Slayt (Kapanış / CTA):** Tek somut soru veya kaydetme nedeni.

**X Görsel Kartları (`16:9`, `1200×675`):** Thread'in 1. veya özet tweet'ini görselleştirmek için tek iddia + en fazla 3 madde / tek `callout` kartı üret (`< 5 MB`).

---

## 3. Üretim & Doğrulama Komutları

```bash
# 1) Instagram 4:5 carousel PNG'leri + contact_sheet.png + alt_text.json + render_report.json
node scripts/render_carousel.mjs 03-graphics/carousel_01.json \
  --out 07-publish/instagram/carousel_01 --mode dark --format carousel-4x5 --json

# 2) X 16:9 görsel kartları
node scripts/render_carousel.mjs 03-graphics/x_cards.json \
  --out 07-publish/x/cards --mode dark --format x-card-16x9 --json

# 3) Yayın paketi & fail-closed sosyal QC kapısı
python scripts/build_publish_pack.py <job_dir> --json
python scripts/social_qc.py <job_dir> --out-report 05-exports/qc_social.json --json
```

> [!IMPORTANT] Görsel İnceleme Kapısı
> `contact_sheet.png` görsel olarak incelenmeden ve `render_report.json` (`vertical_overflow`, `horizontal_overflow`, `font_too_small`) + `social_qc.py` `passed: true` dönmeden teslimat yapılmaz.

İlgili rehberler: [content-repurpose](../content-repurpose/SKILL.md), [studio-router](../studio-router/SKILL.md), [sunum-sitesi](../sunum-sitesi/SKILL.md).
