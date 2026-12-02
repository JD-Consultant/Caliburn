# Caliburn

Caliburn 是 AI 職務顧問。員工用日常語言說明工作，顧問代理依回答追問，釐清任務、成果與責任範圍，編成職務說明書（JD）。真人顧問可以從底稿開始審核，在同一頁回查訪談、修訂內容，並匯出 PDF。

## 開始使用

準備 Git 和能執行 Linux 容器的 Docker Compose 2.24.0 以上版本。初次建置需要網路，Docker 會下載套件、Chromium 和中文字型。以下指令適用於 PowerShell、macOS 或 Linux 終端機。[安裝 Docker Compose](https://docs.docker.com/compose/install/)

```sh
git clone https://github.com/JD-Consultant/Caliburn.git
cd Caliburn
cp .env.compose.example .env
mkdir .local
```

用文字編輯器開啟 `.env`，將 `CALIBURN_POSTGRES_PASSWORD` 改成自己的密碼，可用英文字母、數字、連字號和底線。儲存後依序執行以下兩行。

```sh
docker compose run --rm --build app python -m caliburn.migrate upgrade head
docker compose up -d --wait
```

開啟 [Caliburn](http://127.0.0.1:8101)，選「建立工作區」，輸入受訪者姓名。你可以先下載新建 JD 的空白 PDF，確認安裝成功。服務供單人在自己的電腦使用，沒有登入功能。

想試訪談與網頁編修，請接著[啟用 AI 訪談](docs/operations/getting-started.md#3-啟用-ai-訪談)。你需要有模型使用權限的 OpenAI API 金鑰。要讓顧問查找公版職能基準，再準備來源、模型權重及搜尋索引。[公版準備步驟](docs/operations/getting-started.md#4-準備公版檢索)

## 可以做什麼

- **訪談與查證**　每位受訪者有獨立的職務檔案。顧問能接續先前談過的工作，也能依員工的補充與更正修稿。公版僅供追問，實際職責仍須向員工確認。
- **編修與回查**　可直接修改 JD 的職責、任務、知識與技能，查閱引用的訪談或工作記憶，並比較或還原版本。PDF 匯出已儲存的內容。
- **掌握訪談進度**　可以查看顧問的處理紀錄，恢復或取消未完成的訪談輪次。完成後仍可在版本允許時撤銷該輪對 JD 的修改。

## 延伸閱讀

[第一次使用與排錯](docs/operations/getting-started.md) · [啟停、更新與備份](docs/operations/README.md) · [產品介紹](docs/product/README.md) · [架構導覽](ARCHITECTURE.md) · [貢獻指南](CONTRIBUTING.md) · [文件導覽](docs/README.md)

## 授權

Caliburn 自有程式與文件採 [MIT 授權](LICENSE)。第三方元件、字型、模型與外部資料依各自授權使用。[第三方聲明](apps/backend/THIRD_PARTY_NOTICES.md)
