---
name: content-repurpose
description: >-
  Bidirectional COPE (Create Once, Publish Everywhere) orchestrator for CONTENTY.
  Supports Top-Down (long video / OBS stream -> YouTube master, 9:16 vertical clips,
  4:5 Instagram carousel drafts, X threads/cards) and Bottom-Up (raw notes / validated
  X threads / short hooks -> structured long-form YouTube script + companion site).
  Includes integrated Voice DNA gate, platform-native adaptation, and anti-AI-slop
  humanization (`blader/humanizer` + `brand/anti-slop.json`).
---

# Bidirectional COPE & Copy Polish (`content-repurpose`)

Tek üretim emeğini çift yönlü içerik grafiğine çevirir ve **sıfır harici API anahtarıyla** `07-publish/` altında doğrulanmış yerel yayın paketi hazırlar.

---

## 1. Voice DNA Kapısı (Metin Üretmeden Önce Zorunlu)

Herhangi bir senaryo, X thread, IG caption veya carousel metni yazmadan önce:
1. Kanal klasöründeki (`studio/<id>/channel.json` + `CHANNEL.md`) Voice DNA/kanal kilidini veya proje içindeki `06-metadata/voice-dna.md` dosyasını oku.
2. Dosya boş şablonsa kullanıcıyla **3 soruluk hızlı Voice DNA kilidi** yap:
   - Ses tonu (1–2 cümle)
   - Hedef kitle + tek somut vaat
   - İmza kalıplar + kesinlikle kaçınılacak ifadeler
3. Üretilen her metni `06-metadata/anti-slop.json` yasak listesine karşı denetle.

---

## 2. Çift Yönlü İş Akışları

### Rota A — Top-Down (Uzun Video / Yayın → Çoklu Platform Atomizasyonu)
1. **Kaynak Okuma:** `06-metadata/creative_direction.md` + kelime-zamanlı transkript (`02-cut/*_timed.json`) okunur.
2. **Çapraz Platform Atomizasyon (Kopyala-Yapıştır Yasak):**
   - **YouTube Uzun (`07-publish/youtube/metadata.md`):** İlk 2 satırda ana vaat, `00:00` chapters, `yt_title_lint.py --lang tr` ile başlık + thumbnail çifti kontrolü (aynı kelimeyi tekrarlama).
   - **Dikey Klipler (`07-publish/vertical/`):** `detect_highlights.py` + transkriptten 3–5 bağımsız fikir bloğu (25–58 sn), her klip için `H1/H2/H3` kanca varyantları (`yt_hookscore.py --lang tr`).
   - **Instagram 4:5 Carousel (`07-publish/instagram/`):** 6–10 slaytlık anlatı eğrisi (Slayt 1 merak/gerilim → Slayt 2–5 mekanizma/kanıt → Slayt 6+ somut özet/karşılaştırma) + `caption.md` (ilk 125 krk kanca, ≤ 8 hashtag) + her slayt için `alt_text.json`.
   - **X (Twitter) (`07-publish/x/thread.md`):** 4–9 postluk thread + 1–2 tekil görüş postu. Her post ≤ 280 karakter (`t.co` URL = 23 krk), ilk post ≤ 240 karakter.
3. **Paketleme:** `python scripts/build_publish_pack.py <job_dir>` çalıştırılır (`07-publish/publish-manifest.json` + `PUBLISH-PLAN.md` üretilir).

### Rota B — Bottom-Up (Ham Not / X Thread / Short Hook → Uzun Video & Sunum)
1. **Tohum Okuma (`00-source/source-brief.md`):** Ham notlar, tutmuş bir X thread'i veya yüksek skorlu bir kısa form kancası okunur.
2. **Genişletme Matrisi:**
   - **Tek Cümlelik Vaat & Karşı Tez:** Thread'deki en keskin iddia merkeze alınır; karşı tez eklenerek derinleştirilir.
   - **Bölüm Eğrisi (`06-metadata/creative_direction.md`):** Hook (Kallaway 3-Hook) → Problem → Kanıt 1/2/3 → Karşı Tez → Kapanış.
   - **Görsel Pano (`06-metadata/pano-haritasi.md`):** Her bölüm için *"sadece dinleyen anlar mı?"* testi ve görsel rolü (diyagram, ekran kaydı, HyperFrames kartı, `sunum-sitesi` bölümü) atanır.
3. **Hook Doğrulama:** Giriş kancaları `python scripts/yt_hookscore.py --lang tr` ile en zayıf halka açısından test edilir (`verdict >= 60` hedef).

---

## 3. Entegre Anti-AI-Slop Cilalama (`blader/humanizer` + `brand/anti-slop.json`)

Her metin çıktısı teslimden önce şu **4 adımlı arındırma döngüsünden** geçer:
1. **Yapay Kalıpları Kazı (`banned_phrases_tr` / `banned_phrases_en`):** `"sadece X değil aynı zamanda Y"`, `"oyun değiştirici"`, `"devrim niteliğinde"`, `"günümüz dijital dünyasında"`, `"derinlemesine inceleyelim"`, `"bir düşünün"`, `"sonuç olarak"` ifadelerini sil.
2. **Yapısal AI İzlerini Kır:** Zorlama üçlü listeleri (`forced triads`), her maddenin `**Kalın Başlık:** açıklama` şeklinde başlamasını, yapay tek cümlelik "mic-drop" kapanışları ve laf kalabalığı açılışları düzelt.
3. **Kanıt Koruma Kilidi:** Metni sadeleştirirken **hiçbir sayı, tarih, dosya yolu, komut adı veya kaynak atfı** atılmaz; muğlak sıfatların yerine gözlemlenebilir mekanizma veya ölçüm yazılır.
4. **Doğal Türkçe Ritmi:** Çeviri kokan devrik/edilgen yapıları (`"...yapılması gerekmektedir"`) konuşma diline yakın etken fiillerle değiştir; `06-metadata/voice-dna.md` yasaklı kelimeleri sıfırla.

---

## 4. Yerel Paket & Yönetmen Kapısı
- Tüm taslaklar yazıldıktan sonra çalıştır:
  ```bash
  python scripts/build_publish_pack.py <job_dir>
  ```
- Bu komut insanın düzenlediği `caption.md`, `thread.md`, `metadata.md` ve `PUBLISH-PLAN.md` dosyalarını `--force` verilmedikçe **asla ezmez**.
- Hiçbir harici API/MCP çağrısı (`youtube-uploader`, `postiz`, `x-mcp`, `instagram-mcp`) `publish-manifest.json` içinde `all_gates_passed == true` ve `director_approved == true` olmadan tetiklenmez.

İlgili rehberler: [studio-router](../studio-router/SKILL.md), [youtube-growth](../youtube-growth/SKILL.md), [faceless-and-shorts](../faceless-and-shorts/SKILL.md), [AGENTS.md](../../AGENTS.md).
