# Caliburn

Caliburn 是 AI 職務顧問。員工用日常語言說明工作，顧問代理依回答追問，釐清任務、成果與責任範圍，編成職務說明書（JD）。真人顧問可以從底稿開始審核，在同一頁回查訪談、修訂內容，並匯出 PDF。

## 開始使用

**[下載 Caliburn 完整安裝包（ZIP）](https://github.com/JD-Consultant/Caliburn/releases/latest/download/caliburn-docker-linux-amd64.zip)**。下載免登入 GitHub，ZIP 已包含建好的應用程式。安裝只需要 Docker 與 Compose 2.24.0 以上版本。[安裝 Docker](https://docs.docker.com/compose/install/)

1. 在 x86-64 電腦啟動 Docker。Windows 使用 Docker Desktop 的 Linux 容器模式。
2. 解壓整個 ZIP，用文字編輯器開啟裡面的 `.env`，在 `OPENAI_API_KEY=` 後貼上你的 OpenAI API 金鑰並儲存。若想先試建檔和下載 PDF，可以將金鑰留白。
3. **Windows** 雙擊 `start.cmd`。**Linux** 在解壓後的資料夾執行 `sh start.sh`。首次啟動會連到 Docker Hub 下載 PostgreSQL 與 Qdrant。

啟動完成後，開啟畫面顯示的網址（預設為 [127.0.0.1:8101](http://127.0.0.1:8101)），選「建立工作區」並輸入受訪者姓名。接著就能和顧問交談。訪談進度保存在本機，模型請求會將工作資料傳至 OpenAI，費用依 API 帳戶用量計算。服務供單人在自己的電腦使用，沒有登入功能。

要自行修改程式或在本機建置，可[從原始碼安裝](docs/operations/getting-started.md#從原始碼安裝)。要讓顧問查找公版職能基準，另需準備來源、模型權重及搜尋索引。[公版準備步驟](docs/operations/getting-started.md#4-準備公版檢索)

## 可以做什麼

- **訪談與查證**　每位受訪者有獨立的職務檔案。顧問能接續先前談過的工作，也能依員工的補充與更正修稿。公版僅供追問，實際職責仍須向員工確認。
- **編修與回查**　可直接修改 JD 的職責、任務、知識與技能，查閱引用的訪談或工作記憶，並比較或還原版本。PDF 匯出已儲存的內容。
- **掌握訪談進度**　可以查看顧問的處理紀錄，恢復或取消未完成的訪談輪次。完成後仍可在版本允許時撤銷該輪對 JD 的修改。

## 延伸閱讀

[第一次使用與排錯](docs/operations/getting-started.md) · [啟停、更新與備份](docs/operations/README.md) · [產品介紹](docs/product/README.md) · [架構導覽](ARCHITECTURE.md) · [貢獻指南](CONTRIBUTING.md) · [文件導覽](docs/README.md)

## 授權

Caliburn 自有程式與文件採 [MIT 授權](LICENSE)。第三方元件、字型、模型與外部資料依各自授權使用。[第三方聲明](apps/backend/THIRD_PARTY_NOTICES.md)
