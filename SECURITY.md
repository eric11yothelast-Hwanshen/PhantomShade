# 安全政策 / Security Policy

## 繁體中文（台灣）

### 支援版本範圍
僅對以下版本提供安全性修復：

| 版本 | 支援狀態 |
| --- | --- |
| `0.7.x`（最新預發行 / 正式版） | ✅ 支援 |
| `0.6.x` | ⚠️ 僅限重大安全性修補（建議升級） |
| `< 0.6.0` | ❌ 不再支援 |

### 漏洞回報機制
若您發現任何安全漏洞（例如跨端通訊認證繞過、遠端指令注入、更新下載驗證缺陷、加密儲存問題等），**請勿直接公開建立 GitHub Issue**。

請透過以下管道私密回報：
1. **GitHub Security Advisory（首選）**：前往本倉庫的 [Security Advisories](https://github.com/eric11yothelast-Hwanshen/PhantomShade/security/advisories/new) 建立私密漏洞報告。
2. 回報內容請盡量包含：
   - 受影響的平台（Windows 桌面端 / Android 端 / 共用協議）與版本號
   - 清楚的重現步驟或概念驗證（PoC）
   - 影響範圍評估與建議修補方向（若有）

### 回應與揭露時程
- **確認收到**：通常於 72 小時內回覆確認。
- **修復與驗證**：依嚴重程度排程修復，並依本專案 `prerelease-first` 原則發布驗證版本。
- **協調揭露**：修復版本發布後再行公開說明，並依回報者意願致謝。

### 安全性設計原則
- Windows 狀態伺服器僅監聽 `127.0.0.1` 迴圈介面，不對外暴露。
- 跨端連線僅設計於可信任之區域網路（LAN）；請勿將埠號 `47826` 暴露於公網。
- 更新下載強制檢查 GitHub 官方網域白名單，並比對隨附的 `.sha256` 校驗檔。
- Android 機密憑證（Bearer Token、TLS 指紋）存放於 Android Keystore 加密儲存層，並停用系統雲端備份（`allowBackup=false`）。

---

## English

### Supported Versions
Security updates are provided for the following releases:

| Version | Supported |
| --- | --- |
| `0.7.x` (latest prerelease / stable) | ✅ Supported |
| `0.6.x` | ⚠️ Critical security fixes only (upgrade recommended) |
| `< 0.6.0` | ❌ Unsupported |

### Reporting a Vulnerability
If you discover a security vulnerability (e.g., cross-device authentication bypass, command injection, update integrity flaw, or keystore storage issue), **please do not open a public GitHub Issue**.

Report privately via:
1. **GitHub Security Advisories (preferred)**: Submit a private report at [Security Advisories](https://github.com/eric11yothelast-Hwanshen/PhantomShade/security/advisories/new).
2. Please include:
   - Affected component (Windows desktop / Android app / shared protocol) and version
   - Steps to reproduce or minimal Proof of Concept (PoC)
   - Estimated impact and any suggested remediation

### Response & Disclosure Timeline
- **Acknowledgment**: Typically within 72 hours.
- **Fix & Verification**: Prioritized by severity and shipped following our `prerelease-first` release policy.
- **Coordinated Disclosure**: Public advisory published after a fix is available, with credit to the reporter if desired.

### Security Design Principles
- The Windows HTTP state server binds strictly to loopback (`127.0.0.1`).
- The WebSocket link is intended for trusted local Wi-Fi networks only; do not expose port `47826` to the public internet.
- In-app self-updates enforce a strict GitHub download host allowlist and verify published `.sha256` sidecars before installation.
- Android pairing secrets (Bearer token, TLS fingerprint) are stored via Android Keystore (`EncryptedSharedPreferences`) with `allowBackup=false`.
