# 中華民國人口與民生儀表板

南開科技大學長照系　大衛林老師　開發

22 縣市的人口、老人人口、出生率、死亡率、房價負擔、每戶年所得，以及全國物價與通膨率。網站每天自動查詢官方資料，有新數字就更新並重新部署。

網站：https://david594david-netizen.github.io/taiwan-dashboard/

## 同一網站的其他網頁

- [中部四縣市國高中職招生生源地圖](https://david594david-netizen.github.io/taiwan-dashboard/enrollment/)：南開科技大學教務處開發，檔案在 `enrollment/`

## 自動更新

每天台灣時間 17:43 執行（`.github/workflows/update.yml`），GitHub 忙碌時可能延後。也可以隨時手動按 **Run workflow**。

| 資料 | 官方來源 | 公布頻率 |
| --- | --- | --- |
| 人口、老人人口、出生、死亡 | 內政部戶政司開放資料 API | 每月 |
| 出生率、死亡率 | 由戶政司全年登記數計算 | 每年 |
| 物價與通膨率 | 主計總處 | 每月 |
| 房價所得比、房貸負擔率 | 內政部不動產資訊平台 | 每季 |
| 每戶年所得 | 主計總處家庭收支調查 | 每年 |

某個來源抓取失敗時，網站沿用舊資料，並在「資料更新紀錄」標示失敗。所有來源都失敗時，該次執行會顯示為失敗。

## 在自己的電腦預覽

直接點開 `index.html` 會讀不到資料，請在資料夾內執行 `python -m http.server`，再開啟 `http://localhost:8000`。

## 檔案

- `index.html`、`dash.js`、`map.js`：網頁
- `data/`：目前的資料，由程式自動改寫
- `scripts/update_data.py`：抓取與檢查官方資料
- `tests/`：每次更新前先執行的測試

第三方元件：D3 v7（ISC 授權）、縣市界線取自 taiwan-atlas（MIT 授權）。
