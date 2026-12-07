# PhantomShade Skin Pack Guide / 皮膚包製作指南 (#71)

本指南說明如何製作、打包並匯入 PhantomShade 桌面端的自訂角色皮膚包（Skin Pack）。所有欄位規格皆與 `desktop-win/phantomshade/skin_engine.py` 實際解析與驗證邏輯完全一致。

This guide documents how to author, package, and import custom PhantomShade desktop Skin Packs. Every field matches the exact schema validated by `desktop-win/phantomshade/skin_engine.py`.

---

## 1. 目錄結構 / Directory Layout

皮膚包安裝位置（Windows）：`%LOCALAPPDATA%\PhantomShade\skins\<pack_name>\`（非 Windows 回退至 `~/.phantomshade/skins/<pack_name>/`）。

```text
my-neko-skin/
├── skin.json            # 必填：皮膚包描述檔 / Required manifest
├── preview.png          # 選填：工坊預覽縮圖 / Optional studio thumbnail
├── assets/
│   ├── idle.png         # PNG / WebP / SVG / GIF / APNG
│   ├── thinking.gif
│   ├── coding_sheet.png # Sprite Sheet 精靈圖
│   └── sleeping.webp
├── sounds/
│   ├── wake.wav         # WAV / MP3 / OGG
│   ├── done.mp3
│   └── petting.ogg
└── live2d/              # 選填：Live2D 佔位預留 / Optional Live2D placeholder
    └── neko.model3.json
```

> **安全性限制 / Path Safety**: 所有相對路徑不得為絕對路徑，且禁止包含 `..` 跳脫皮膚包根目錄。

---

## 2. `skin.json` 欄位規格表 / Manifest Schema Reference

| 欄位 / Field | 型別 / Type | 必填 / Required | 說明 / Description |
|---|---|---|---|
| `name` | `string` | 是 / Yes | 皮膚顯示名稱（不可為空字串）。 |
| `author` | `string` | 是 / Yes | 作者名稱（不可為空字串）。 |
| `version` | `string` | 是 / Yes | 版本號，例如 `"1.0.0"`。 |
| `preview` | `string` | 否 / No | 預覽縮圖相對路徑（圖片副檔名）或 Emoji 字元。 |
| `states` | `object` | 是 / Yes | 狀態機素材映射表；**至少必須定義 `idle`**。未知或缺少的狀態會自動回退至 `idle`。 |
| `sounds` | `object` | 否 / No | 音效事件映射表（`.wav` / `.mp3` / `.ogg`）。缺檔時靜默跳過不報錯。 |
| `defaults` | `object` | 否 / No | 建議的預設外觀提示（例如 `scale`、`glowColor`）。 |
| `live2d` | `object` | 否 / No | Live2D 模型掛載佔位：`{"model": "live2d/model.model3.json"}`（本輪預留介面與註冊點）。 |

---

## 3. 狀態素材映射表 / State Machine Asset Mapping (`states`)

引擎支援以下 11 種標準狀態，全部未指定者自動回退至 `idle`：

| 狀態鍵 / State Key | 觸發時機 / Trigger |
|---|---|
| `idle` | 預設待機（**必填**） |
| `thinking` | AI 思考中（`PreInvocation`） |
| `coding` | AI 寫碼中（`PreToolUse` edit） |
| `building` | 編譯 / 測試中（`PreToolUse` build） |
| `listening` | 語音喚醒聆聽中 |
| `processing` | 指令處理中 |
| `error` | 錯誤狀態 |
| `done` | 任務完成 |
| `sleeping` | 久置自動打瞌睡（超過 `idleSleepMin`） |
| `dragging` | 使用者拖曳桌寵時 |
| `petting` | 滑鼠快速來回撫摸觸發開心互動 |

### 3.1 單一狀態的四種寫法 / State Entry Formats

1. **Emoji 模式 (`type: "emoji"`)**：
   ```json
   "idle": { "type": "emoji", "emoji": "👻", "glow": "#60a5fa", "animation": "float" }
   ```
2. **靜態 / 動態圖片模式 (`type: "image"`)** — 支援 `.png`、`.webp`、`.svg`、`.gif`、`.apng`、`.jpg`、`.jpeg`：
   ```json
   "thinking": { "type": "image", "src": "assets/thinking.gif", "glow": "#fbbf24" }
   ```
   亦可簡寫為字串：`"thinking": "assets/thinking.gif"`。
3. **Sprite Sheet 精靈圖分幀模式 (`type: "spritesheet"`)**：
   ```json
   "coding": {
     "type": "spritesheet",
     "sheet": "assets/coding_sheet.png",
     "frameW": 96,
     "frameH": 96,
     "fps": 12,
     "loopCount": 0,
     "frames": 6,
     "row": 0
   }
   ```
   - `sheet`（必填）：精靈圖相對路徑。
   - `frameW` / `frameH`（必填）：單格寬高（正整數像素）。
   - `fps`（選填，預設 `12`）：每秒幀數（正數）。
   - `loopCount`（選填，預設 `0`）：循環次數；`0` 代表無限循環，大於 `0` 則播完後停在最後一幀。
   - `frames`（選填，預設 `0`）：總幀數；`0` 時由圖片寬度 `floor(naturalWidth / frameW)` 自動推算。
   - `row`（選填，預設 `0`）：多列精靈圖的列索引（從 0 起算）。
4. **Live2D 佔位 (`type: "live2d"`)**：
   ```json
   "idle": { "type": "live2d", "model": "live2d/neko.model3.json", "motion": "idle" }
   ```

---

## 4. 音效包綁定 / Sound Pack Binding (`sounds`)

支援 `.wav`、`.mp3`、`.ogg`，由 `HTMLAudioElement` 透過 `file://` 載入並受 `soundVolume` 與 `soundMuted` 控制：

| 事件鍵 / Event Key | 播放時機 / Trigger |
|---|---|
| `wake` | 語音喚醒進入 `listening` 狀態 |
| `done` | 任務完成進入 `done` 狀態 |
| `error` | 編譯或執行報錯進入 `error` 狀態 |
| `approval` | 高風險指令審批氣泡彈出 |
| `petting` | 滑鼠撫摸互動觸發 |

---

## 5. 完整 `skin.json` 範例 / Complete Example

```json
{
  "name": "Cyber Neko",
  "author": "PhantomShade Community",
  "version": "1.0.0",
  "preview": "preview.png",
  "defaults": {
    "scale": 1.0,
    "glowColor": "#38bdf8"
  },
  "states": {
    "idle": { "type": "image", "src": "assets/idle.png", "glow": "#60a5fa" },
    "thinking": { "type": "image", "src": "assets/thinking.gif", "glow": "#fbbf24" },
    "coding": {
      "type": "spritesheet",
      "sheet": "assets/coding_sheet.png",
      "frameW": 96,
      "frameH": 96,
      "fps": 12,
      "loopCount": 0,
      "frames": 8,
      "row": 0
    },
    "building": { "type": "image", "src": "assets/building.webp", "glow": "#fb923c" },
    "listening": { "type": "image", "src": "assets/listening.png", "glow": "#22d3ee" },
    "processing": { "type": "image", "src": "assets/processing.apng", "glow": "#f472b6" },
    "error": { "type": "image", "src": "assets/error.png", "glow": "#f87171" },
    "done": { "type": "image", "src": "assets/done.gif", "glow": "#a78bfa" },
    "sleeping": { "type": "image", "src": "assets/sleeping.gif", "glow": "#818cf8" },
    "dragging": { "type": "image", "src": "assets/dragging.png", "glow": "#38bdf8" },
    "petting": { "type": "image", "src": "assets/petting.gif", "glow": "#f472b6" }
  },
  "sounds": {
    "wake": "sounds/wake.wav",
    "done": "sounds/done.mp3",
    "error": "sounds/error.ogg",
    "approval": "sounds/approval.wav",
    "petting": "sounds/petting.ogg"
  },
  "live2d": {
    "model": "live2d/neko.model3.json"
  }
}
```

---

## 6. 打包 `.zip` 與匯入步驟 / Packaging & Importing

1. 將 `skin.json` 與素材整理在單一資料夾（或直接置於 `.zip` 根目錄）。
2. 壓縮成 `.zip`（例如 `cyber-neko.zip`）。
3. 單擊桌寵 → **Tools** → **Pet Skin Studio**。
4. 點擊 **Import .zip**（或 **Import Folder**），選取檔案後引擎會先於暫存區進行完整驗證：
   - 驗證通過：自動複製至 `%LOCALAPPDATA%\PhantomShade\skins\` 並立即出現在清單，點擊 **Apply** 即熱切換生效（免重啟）。
   - 驗證失敗：顯示明確錯誤原因且不會在 `skins/` 留下任何殘留目錄。
