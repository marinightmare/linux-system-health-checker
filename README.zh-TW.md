# Linux 系統健康檢測工具

把 Linux 開機後能讀到的資訊整理成狀態與證據，適合伺服器系統驗證展示。

## 重現展示

在專案目錄執行 `python -m pip install .`，再執行下列命令。使用 Python 3.11 以上。

```bash
linux-health --demo examples/server-demo.json --out out/demo
```

用瀏覽器開啟輸出目錄中的 `index.html`。

## 程式如何運作

collect.py 用 psutil 和唯讀 Linux 介面收集快照，cli.py 比對門檻並保留讀取不到的欄位。

## 面試展示

Demo 的磁碟用量達到 WARNING，先核對掛載點和基準，追蹤是否持續上升。無法讀到風扇資訊，需到有感測器且允許讀取的環境再驗證。

可以用以下問題練習說明。UNKNOWN 和 SKIP 有何差異？容器內的資料為什麼有可見性限制？如何把兩次快照做有意義的對照？

此作品由 AI 協助開發。範例展示採用合成或模擬資料，請依個人參與程度說明。
