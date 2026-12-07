# 🎒 大學生課後揪團

基於 Streamlit、OpenStreetMap（Folium）與 Google Apps Script (GAS) 的校園揪團平台，以**台中靜宜大學**周邊為預設中心，支援定位測距、地圖選點開團、Google Maps 導航，以及關鍵字搜尋、額滿隱藏、名單檢視與地標自動反查功能。

---

## 專案檔案結構

| 檔案路徑 | 說明 |
| :--- | :--- |
| [app.py](app.py) | Streamlit 主程式（含定位、Haversine 測距、OSM 選點、GAS 串接與進階功能） |
| [requirements.txt](requirements.txt) | Python 相依套件清單（含 `streamlit-geolocation`、`folium`、`streamlit-folium`） |
| [.gitignore](.gitignore) | Git 忽略清單（已排除 `.venv/`、`.streamlit/secrets.toml` 等機密檔案） |
| [Code.gs](Code.gs) | Google Apps Script 後端腳本（請自行填入並部署至 GAS Web App） |

---

## 功能亮點

1. **專屬校園主題與分類**
   - 平台標題：**大學生課後揪團 🎒**
   - 四大專屬分類：`球類運動`、`專題／讀書會`、`桌遊／電影娛樂`、`共乘／面交`
   - 地圖初始中心點（`MAP_START`）：`(24.2260, 120.5770)`（靜宜大學）
2. **出發位置與距離篩選**
   - 支援 **瀏覽器目前位置**（`streamlit-geolocation`）授權取得經緯度，並保留 **手動／預設座標** 輸入作為備援。
   - 使用 **Haversine 公式** 計算使用者與各活動的直線距離（公里），依距離由近到遠排序，並提供 **距離滑桿** 與 **Google Maps 外部導航連結**。
3. **地圖選點防呆開團**
   - 主揪必須先點擊 OpenStreetMap 地圖取得聚會經緯度，才允許建立活動。
4. **進階加分功能（全實作）**
   - **功能 A（關鍵字搜尋與額滿隱藏）**：支援搜尋活動名稱／地標／主揪，並可勾選「隱藏已額滿活動」。
   - **功能 B（名單檢視功能）**：透過 `st.expander` 顯示每場活動已報名成員名單（雲端模式串接 GAS `listJoins`）。
   - **功能 C（OSM Nominatim 地標反查）**：點擊地圖座標後自動呼叫 Nominatim 反向地理編碼帶入建議地標與地址（遵守每秒最多 1 次請求與署名規範）。

---

## 本機執行與雲端部署

### 1. 安裝相依套件

```bash
pip install -r requirements.txt
```

### 2. 設定本機 Secrets（勿上傳至 GitHub）

在專案根目錄建立 `.streamlit/secrets.toml`（已被 `.gitignore` 排除）：

```toml
GAS_WEB_APP_URL = "https://script.google.com/macros/s/你的部署ID/exec"
GAS_API_TOKEN = "使用 secrets.token_urlsafe(32) 產生的隨機字串"
```

> 若未設定 `GAS_WEB_APP_URL`，程式會自動進入「本機示範模式」，使用靜宜大學周邊 3 筆預建活動資料供介面測試。

### 3. 啟動應用程式

```bash
streamlit run app.py
```

---

## GAS 後端（`Code.gs`）API 規格需求

請確認自行部署的 `Code.gs` 支援以下端點與欄位：

- **`doGet(e)`**：`?action=ping` 回傳 `{"status": "ok"}`
- **`doPost(e)`**（驗證請求 JSON 中的 `token` 與指令碼屬性 `API_TOKEN`）：
  1. `listEvents`：回傳 `{"status": "ok", "events": [...]}`，每筆活動需包含 `id`, `title`, `category`, `date`, `time`, `place`, `address`, `lat`, `lng`, `capacity`, `joined`, `host`
  2. `createEvent`：寫入新活動（含 `lat`、`lng`）與主揪初始報名紀錄
  3. `joinEvent`：以 `LockService` 鎖定並檢查「非空暱稱、未重複報名、未達名額上限」後寫入 `Joins` 與更新 `joined`
  4. `listJoins`（加分題 B）：回傳 `{"status": "ok", "joins": [{"eventId": "...", "name": "..."}, ...]}`
