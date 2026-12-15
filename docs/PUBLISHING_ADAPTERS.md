# Opsiyonel Aşağı Akış (Downstream) Yayın Adaptörleri

`CONTENTY` her zaman **yerel-öncelikli (`07-publish/`)** çalışır: sıfır harici API anahtarıyla tüm videoları, altyazıları, 4:5 carousel'ları, X thread'lerini ve `publish-manifest.json` paketini üretir. API/MCP üzerinden taslak gönderimi yalnızca isteğe bağlı son katmandır.

---

## 1. Değişmez Güvenlik Kapısı (`scripts/publish_adapter.py`)

Hiçbir adaptör şu iki şart aynı anda sağlanmadan çalışmaz (**fail-closed**, `exit 1`):
1. `07-publish/publish-manifest.json` → `qc_summary.all_gates_passed == true`
2. `07-publish/publish-manifest.json` → `qc_summary.director_approved == true`

Varsayılan mod her zaman `--dry-run`dır; ağ çağrısı yapmaz, yalnızca doğrulanmış çağrı planını basar.

```bash
# Dry-run planı doğrula (varsayılan)
python scripts/publish_adapter.py studio/jobs/<job_id> --adapter all --json

# Postiz CLI taslak gönderimini tetikle (yalnızca onaylı manifest ile)
python scripts/publish_adapter.py studio/jobs/<job_id> --adapter postiz --execute --json
```

---

## 2. Desteklenen Adaptörler ve Platform Duvarları

| Adaptör | Araç / MCP Profili | Zorunlu Güvenlik / Taslak Kilidi | Platform Kısıtları & Lisans Notu |
| :--- | :--- | :--- | :--- |
| **YouTube** | `youtube-uploader-mcp` (Go binary) · `profiles/social-publish.json` | `privacy_status: "private"` sabit kilit | Denetimsiz Google Cloud OAuth projeleri API yüklemelerini otomatik `private` yapar ([YOUTUBE_API_GUIDE.md](../YOUTUBE_API_GUIDE.md)). |
| **Postiz / TryPost** | `postiz posts:create -t draft` veya self-host MCP | Daima `-t draft` (otomatik public yasak) | **AGPL-3.0:** Kod kopyalama yasak; yalnızca işlem-dışı harici CLI/servis olarak bağlanır. |
| **X (Twitter)** | `DataWhisker/x-mcp-server` (MIT) | Yalnızca MCP çağrı planı (`create_tweet` / `reply_to_tweet`) | Ücretsiz aylık yazma katmanı kaldırıldı (ön ödemeli kredi); medya yükleme için **OAuth 2.0 API v2** gerekir. Cookie/scraping (`twikit`) yasaktır. |
| **Instagram** | `mcpware/instagram-mcp` (MIT) | Önce `get_content_publishing_limit`, sonra taslak/paylaşım | Meta Business/Creator + Facebook Page ve medya container'ları için **kamuya açık HTTPS URL** gerekir (yerel dosya doğrudan yüklenmez; Postiz bu barındırmayı çözer). |
| **TikTok** | Manuel `07-publish/vertical/` veya Postiz | API doğrudan `SELF_ONLY` kilitlidir | Denetimsiz TikTok uygulamaları sunucu tarafında yalnızca özel (`SELF_ONLY`) yayınlar. |
