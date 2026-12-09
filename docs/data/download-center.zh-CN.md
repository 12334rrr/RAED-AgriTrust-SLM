# 数据下载中心

本机只读看板的下载中心：`http://127.0.0.1:8767/download`。首页顶栏“全部数据与审计”进入后，点击侧栏“数据下载中心”，或从 `http://127.0.0.1:8767/` 顶栏直接进入。

第一次使用请先看[快速上手与仓库文件地图](../guides/quickstart-data-download.zh-CN.md)；本文保留完整接口和安全边界。

## 启动（要求已安装 Anaconda）

在一台安装了 Anaconda 的机器上，从项目根目录执行：

```bash
# 推荐：启动后直接打开下载中心
bash scripts/start_frontend_anaconda.sh --download

# 或者启动后打开看板首页，再点顶栏“数据下载中心”
bash scripts/start_frontend_anaconda.sh
```

脚本会依次：检测 Anaconda 与项目 conda 环境 `raed-agritrust-migration` → 停止本脚本在该端口启动的旧服务 → 启动只读看板 → 等待端口就绪 → 打开浏览器。默认端口 `8767`，只监听 `127.0.0.1`，不上传任何数据。

可选参数：

```bash
bash scripts/start_frontend_anaconda.sh --port 8790      # 指定端口
bash scripts/start_frontend_anaconda.sh --download       # 启动后直接打开下载中心
bash scripts/start_frontend_anaconda.sh --no-open        # 不自动打开浏览器
bash scripts/start_frontend_anaconda.sh --foreground     # 前台运行，Ctrl+C 停止
bash scripts/start_frontend_anaconda.sh --stop           # 只停止 8767 上的本项目服务
```

也可以不依赖脚本直接运行：

```bash
RAED_PYTHON=/opt/anaconda3/envs/raed-agritrust-migration/bin/python \
  bash scripts/start_data_dashboard.sh --port 8767
```

## 页面功能

1. **先看大小，再下载**：每张数据集卡片先显示名称、真实字节数、记录数、用途说明和发布版本限制；大小来自冻结文件的实际字节数，不估算。
2. **浏览样例（每页 10 条）**：点“浏览样例”打开弹窗，按每条 JSON 展示，上一页/下一页分页，每页固定 10 条。样例是浏览用途，不代表独立评测命中。
3. **下载全部**：对单个数据集点“下载全部”，流式写出该数据集的完整冻结导出文件。
4. **下载指定数量**：在卡片内输入 1 到该数据集记录数之间的数量，点“下载所选数量”，得到该文件的前 N 行 NDJSON；上限 200 万行。
5. **一键下载全部数据集**：顶部按钮会先汇总总量并请求确认，再依次触发每个数据集的全量下载；浏览器可能连续弹出多个下载。

## 可下载数据集（以页面实时清单为准）

| 数据集 ID | 内容 | 用途 |
|---|---|---|
| `library` | 本地农业资料库正文 | 本机阅读、引用、检索 |
| `text_training` | 完整农业正文训练段落 | 本机继续预训练 |
| `evidence_qa` | 定义证据问答 SFT | 本机证据使用 SFT |
| `r1_qualification` | R1 任务书口径资格原文 | 机器规则资格（非正式合格） |
| `data_foundation` | 逐用途数据交付成员 | 逐用途本机交付 |
| `expert_review` | 农业专家送审包 | 专家送审（未评审） |

各项用途不同、数量不相加。正式 R1–R4 验收与专家审核仍为 0；`human_review_performed=false`。下载“可用数据”不等同于课题达标。

## 只读与安全边界

- 服务只监听 `127.0.0.1`，校验 Host 与 Origin，CSP 限制脚本/样式来源；只提供 `GET`，`POST` 一律拒绝。
- 每个数据集都经活动指针 + 全部输出文件的 SHA-256/字节/mtime 绑定校验；任一视图不可用只降级该数据集为 `unavailable`，不返回未核验候选。
- 文件下载按 NDJSON 行流式写出，不整文件读入内存；非法分页/数量参数被拒绝。
- 访问日志不记录数据集正文或查询/记录 ID。

## 复现与验证

- 单元测试：`PYTHONPATH=src python -m unittest tests.test_download_center -v`
- 接口核对：`curl -H 'Host: 127.0.0.1:8767' http://127.0.0.1:8767/api/download-catalog`
- 后端模块：`src/raed_agritrust/dashboard/download_center.py`
- 路由：`src/raed_agritrust/dashboard/server.py`（`/api/download-catalog`、`/api/download-sample`、`/api/download-file`、`/api/download-limited`）
- 前端：`src/raed_agritrust/dashboard/static/download.{html,js,css}`
- 启动脚本：`scripts/start_frontend_anaconda.sh`
