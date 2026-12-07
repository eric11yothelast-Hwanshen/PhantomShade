# 免責聲明 / Disclaimer

## 繁體中文（台灣）

### 1. 遠端指令執行與授權責任
PhantomShade 提供手機與 Windows 桌面端之間的區域網路互動能力，包括但不限於開啟網址（`url.open`）、同步剪貼簿（`clipboard`）、執行桌面巨集／快捷指令與回應 AI 代理人核准請求：
- **授權與環境安全**：使用者應確保僅於受信任的私人區域網路（如家庭 Wi-Fi）中配對與使用本軟體，並妥善保管配對憑證／Token，**切勿將 WebSocket 連接埠（47826）對外暴露於公共網路**。
- **操作風險自負**：所有經由手機端、桌面端或第三方 AI 代理人觸發之指令、網址開啟、剪貼簿覆寫與巨集動作，均視同使用者本人授權執行。開發者不對因誤觸、未授權配對、惡意網址或錯誤巨集所導致之資料遺失、系統異常或任何直接／間接損害負責。

### 2. 離線語音辨識準確率免責
PhantomShade 的離線語音喚醒與語音辨識功能依賴本機開源模型（`sherpa-onnx`）：
- **非 100% 準確**：受環境噪音、麥克風硬體差異、口音與模型規模限制，離線辨識可能出現誤喚醒（False Positive）或漏喚醒（False Negative）。
- **不可用於高風險情境**：請勿將語音指令用於需要高可靠度、安全關鍵或不可逆之系統操作。

### 3. 系統權限與 OEM 裝置相容性
- 懸浮視窗、背景保活、電池最佳化排除與桌面小工具之實際行為可能因各品牌手機系統（如 MIUI/HyperOS、One UI、ColorOS 等）之省電策略而異，本軟體不保證在所有 ROM 上皆可永久不被系統回收。

### 4. 無擔保條款
本軟體以「現狀（AS IS）」提供，不附帶任何明示或默示之擔保（包括但不限於適售性、特定用途適用性及未侵權之擔保）。使用本軟體即表示您同意自行承擔所有相關風險。

---

## English

### 1. Remote Command Execution & Authorization Responsibility
PhantomShade enables local-network interactions between your Android device and Windows desktop, including opening URLs (`url.open`), syncing clipboards (`clipboard`), running desktop macros/shortcuts, and responding to AI agent approval prompts:
- **Trusted Network & Credentials**: Use PhantomShade only on trusted private LANs (e.g., home Wi-Fi), safeguard your pairing tokens, and **never expose WebSocket port `47826` to the public internet**.
- **User Responsibility**: All actions triggered from the phone, desktop, or connected AI agents are executed under your authorization. The authors assume no liability for data loss, unintended actions, malicious URLs, clipboard overwrites, or system damage resulting from misconfiguration, accidental triggers, or unauthorized pairing.

### 2. Offline Speech & Wake-Word Accuracy
Offline wake-word detection and speech recognition rely on local open-source models (`sherpa-onnx`):
- **Best-Effort Accuracy**: Ambient noise, microphone quality, accents, and compact model size may cause false positives (unintended wake) or false negatives (missed commands).
- **Not for Safety-Critical Use**: Do not rely on voice triggers for high-risk, irreversible, or safety-critical operations.

### 3. OS Permissions & OEM Compatibility
- Floating overlays, background keep-alive watchdogs, battery optimization exemptions, and home-screen widgets are subject to OEM ROM policies (such as MIUI/HyperOS, One UI, ColorOS). Continuous background persistence cannot be guaranteed on every device.

### 4. No Warranty
This software is provided **"AS IS"**, without warranty of any kind, express or implied, including but not limited to the warranties of merchantability, fitness for a particular purpose, and non-infringement. You assume all risks associated with using PhantomShade.
