# Contenty Studio Plugin

Video kurgu, hikâye/retention planlama, HyperFrames motion grafik, yüksek CTR thumbnail ve OBS/YouTube operasyonlarını tek pakette toplayan jenerik eklenti paketi.

## Kurulum

### Antigravity
```bash
python scripts/install_plugin.py antigravity
```
Kurulum sonrası Antigravity Customization panelinden `contenty-studio` eklentisini etkinleştir.

### Claude Code / Codex
```bash
python scripts/install_plugin.py claude
```
(Veya `skills/` klasöründeki istediğiniz alt dizinleri doğrudan `~/.claude/skills/` altına kopyalayın.)

### MCP Sunucuları (Opsiyonel Profiller)
Varsayılan kurulum **CLI-first** (`profiles/core.json`, 0 MCP aracı) çalışır. Yalnızca gerektiğinde `plugins/contenty-studio/profiles/` (`core.json`, `video-edit.json`, `obs-live.json`, `social-publish.json`) veya `mcp_config.template.json` içindeki blokları kendi yollarınla kullanıcı MCP konfigürasyonuna ekle.
