# Tek Seferlik YouTube OAuth Kurulum Kartı (5 Dakika)

Chrome üzerinden parça parça video yükleme devrini tamamen kapatmak için Google Cloud üzerinde **bir kez** ücretsiz API izni tanımlanır. Sonrasında tüm yüklemeler doğrudan `private` taslak olarak otomatik yapılır.

---

## 1. Google Cloud Projesi ve İstemci Anahtarı
1. [Google Cloud Console](https://console.cloud.google.com/) aç ve yeni bir proje oluştur (örn. `contenty-uploader`).
2. **APIs & Services → Library** içinden **YouTube Data API v3** aratıp **Enable** yap.
3. **APIs & Services → OAuth consent screen** aç:
   - User Type: **External** seç, uygulama adını yaz ve kaydet.
   - **KRİTİK UYARI:** Ekranı **"Testing" modunda bırakma!** Testing modunda yenileme anahtarları **7 günde bir** düşer. **Publish App** butonuna basarak Production durumuna geçir (kişisel/kendi kanallarında doğrulama beklemeden yenileme anahtarı kalıcı çalışır).
   - Scopes kısmına `youtube.upload` ve `youtube.force-ssl` ekle.
4. **APIs & Services → Credentials → Create Credentials → OAuth client ID**:
   - Application type: **Desktop app** seç.
   - İndirilen JSON dosyasını `studio/.secrets/client_secret.json` olarak kaydet (**asla Git'e ekleme**).

---

## 2. Kanal Token Oluşturma ve Dry-Run Testi
Her kanalın kendi izole token dosyası vardır (`studio/<kanal>/channel.json` içindeki `youtube.token_path`).

1. Önce kuru test (hiçbir dosya yüklemez, paket yapısını doğrular):
   ```powershell
   python scripts\yt_upload.py --video studio\jobs\<id>\05-exports\final.mp4 --title "Test Baslik" --channel studio\<kanal>\channel.json --dry-run --json
   ```
2. İlk gerçek `private` taslak yüklemede tarayıcı tek seferlik Google giriş/izin penceresi açar; onay verdikten sonra `studio\.secrets\<kanal>_token.json` kaydedilir:
   ```powershell
   python scripts\yt_upload.py --video studio\jobs\<id>\05-exports\final.mp4 --title "Video Basligi" --channel studio\<kanal>\channel.json --publish-at "2026-12-14T18:15:00Z" --json
   ```

---

## 3. 2025–2026 YouTube API Sabit Kuralları
- **Her zaman `private` kilitli:** `yt_upload.py` asla `public` video yüklemez; final yayın onayı (`public`) her zaman insandadır.
- **Zamanlama (`publishAt`):** Zamanlı yüklemede `privacyStatus: "private"` zorunludur (`:15` veya `:45` tercih edilir).
- **Bildirim:** Toplu veya Shorts yüklemelerinde `notifySubscribers: false` tutulur.
- **Zorunlu Alanlar:** `paidProductPlacementDetails.hasPaidProductPlacement: false` ve gerekliyse `containsSyntheticMedia` otomatik eklenir.
