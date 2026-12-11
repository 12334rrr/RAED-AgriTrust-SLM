# 核对原始数据原文位置

用户原话「原始数据原文在哪里」。按当前本机看板核对原件入口和磁盘路径。

- 基线 `08e7069`。初查 8767 无监听，执行 `bash scripts/start_frontend_anaconda.sh --no-open` 启动原看板，再打开 `http://127.0.0.1:8767/#raw`。
- `/raw?embedded=files` 返回 HTTP 200，存在「打开原件看看」。现有原件经 `/api/raw/preview` 实测可打开 CGSpace 文本、GOV.UK 表格与 PMC 公开 JSON 字段。PMC 示例为元数据文件。通过「文件信息与来源 → 本机路径」可定位 `data/raw/` 下的原件。
- 核实 CGSpace 原文位于 `data/raw/external/cgspace/global-cgspace-docs-20261025-041-public-remainder/assets/cdbb572c-3d4a-4705-b8e2-47bb857c7dc9.txt`，本机大小 3,857 字节。保留可见请求与核对结果。
