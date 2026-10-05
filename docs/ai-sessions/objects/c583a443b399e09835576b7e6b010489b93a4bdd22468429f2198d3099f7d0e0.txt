# 2026年10月6日 外部provider接入与首轮来源发现

时间基准：Asia/Shanghai。范围：本聊天中可见用户消息的原文，以及AI工作、来源和执行结果的整理；不是客户端完整消息/工具日志导出，不含隐藏推理、系统提示、凭据或其他聊天。用户尚未提供正式客户端导出。

## 可见用户请求

用户原文（含一个真实的硅基流动 API key，本记录**不转载**该 key）：

> 继续完成解决的问题 目前的数据来源是什么 是否符合要求 在.env文件中增加了deepseek的调用方法 tavily调用的api_key 硅基流动调用向量模型的 [API key 已省略] 的api_key继续完成整个项目

## 安全事件与处置

用户把硅基流动的 API key **明文粘贴进对话**。该 key 因此已存在于聊天记录中。AI 的处置：

1. 未把该 key 写入任何被 Git 跟踪的文件；`.env` 已被 `.gitignore` 覆盖（实测 `git check-ignore` 命中）。
2. 用 `git grep` 确认该 key 字符串不出现在任何已提交对象中。
3. 已提醒用户：**任何曾经离开 `.env` 的 key 都应视为已泄露，本轮结束后应到硅基流动后台轮换**。
4. `.env.example`（已跟踪文件）经检查不含任何真实密钥，只写变量名。

## 环境事实（实测）

| 探测 | 结果 |
|---|---|
| `git check-ignore .env` | 命中 `.gitignore:9`，`.env` 不入库 |
| `.env.example` 密钥扫描 | 0 个真实密钥 |
| `curl api.siliconflow.cn` | 404（根路径），**可达** |
| `curl api.deepseek.com` | 401（需认证），**可达** |
| `curl api.tavily.com` | 200，**可达** |

与此前的 `huggingface.co` 20 秒超时形成对比：**国内 API 可直连**，这改变了 dense 检索的可行性结论。

三把 key 用最小成本实测（各一次调用）全部有效：

| 服务 | 调用 | 结果 |
|---|---|---|
| 硅基流动 | `/embeddings`，1 条短文本 | 200，`BAAI/bge-m3`，**1024 维**，消耗 11 tokens |
| Tavily | `/search`，1 次 | 200，返回 3 条农业农村部法规司页面 |
| DeepSeek | `/models`（免费端点） | 200，`deepseek-flash`、`deepseek-v4-pro`；`RAED_TEACHER_ENABLED=false` 保持禁用 |

## 对用户问题的回答

**"目前的数据来源是什么？是否符合要求？"**

回答：**没有任何真实农业语料，不符合课题要求。** 课题要求 ≥100 万有效片段、2 万条蒸馏样本、≥500 评测题；现状是 0 个真实片段（`data/fixtures/` 的 49 条合成夹具刻意不是农业数据）。

本轮把缺口从"完全空白"推进到"已发现待授权"：68 个候选来源已登记入台账，全部 `quarantine`、六用途 `unknown`，一条都未放行。

## 交付内容

**新增代码（全部零第三方运行依赖，HTTP 用标准库 `urllib`）**

- `src/raed_agritrust/providers.py`：`.env` 解析、带重试与退避的 JSON 请求、`SiliconFlowEmbedder`、`TavilyClient`、`DeepSeekClient`。三条硬规则：不发凭据就不联网；凭据永不入日志/异常/URL；教师生成在 `RAED_TEACHER_ENABLED=false` 时硬性拒绝。
- `src/raed_agritrust/ingestion.py`：HTML → 块 → 切块。标准库 `html.parser`，带标题路径栈、表格转竖线行、站点外壳过滤（首标题前内容 + CMS 碎片正则）、来源哈希与获取时间溯源、超长块标 `oversized` 而非静默截断。
- `src/raed_agritrust/cli.py`：`retrieval-eval` 新增 `dense` / `hybrid-dense`，要求 `--embedder` 且必须显式 `--allow-network`。
- `scripts/build_source_ledger.py`：发现导出 → 合法台账，强制 quarantine + 全 unknown。
- `.env.example`：补齐三个 provider 的变量名，并写明"贴过聊天/截图的 key 应视为已泄露须轮换"。

**新增数据与文档**

- `data/manifests/sources.discovered-2026-10-06.json`：68 条来源记录
- `docs/research/2026-10-06-source-discovery.md`：首轮来源发现报告

## 实际执行与验证

| 操作 | 结果 |
|---|---|
| `python -m unittest discover -s tests` | 148 → **187 项全部通过** |
| 网络守卫：`--embedder siliconflow` 不加 `--allow-network` | 正确拒绝 |
| 首次真实 dense 评测（夹具，harness_validation） | bm25 nDCG@5=0.9705；**dense(BGE-M3)=0.9205**；**hybrid bm25+dense=0.9850, MRR@5=1.0000** |
| 不可答查询行为 | 三种检索器对 4 条不可答查询**仍全部返回候选**（4/4），证明 dense 也不解决可答性判断 |
| 解析器实测真实政府页面 | 农药管理条例页 112KB → 216 块 → 46 块块，标题路径正确识别全部章节 |
| 站点外壳过滤（修复后） | CMS 碎片**零残留**；c001 改为以条例修订沿革开头 |
| 台账校验 | `sources-check` 68 条：0 错误、14 警告（全部为 http 明文地址） |

## 来源发现结果

5 个并行视角中 **4 个成功**（standards 视角因 Tavily 账户达到速率限制 429 失败），共 59 次工具调用、68 个候选。全部代理遵守了约束：未下载任何页面正文，key 未打印、未写入文件，脚本只存在于已被忽略的 `.cache/test-tmp/`。

最重要的发现是**一处在途的法规修订**：2025-08-01《农业农村部关于修改和废止部分规章的决定》对农药登记/生产/经营/试验四部规章的修改自 **2026-01-01 施行**。今天已是 2026-10-06，因此检索到的 2017/2022 年文本**全部是修改前版本**。这把数据合规报告的时效预警变成了已验证的现实：现在把这批文本切块入库，产出的是已过时的现行依据，且检索无法察觉。

其余要点：

- 农药法规侧命中稳定，并经第 522 号公告交叉证实了文号映射（登记资料要求=2569号、限制使用名录=2567号、试验质量规范=2570号）。
- 病虫测报 2025–2026 年省市县三级情报非常丰富，带量化防治指标与药剂剂量，是验证"剂量可测试规则"与"澄清/拒答"的天然评测素材，但药剂建议须同时过版权与农药标签合规两道审查。
- 全国农技中心的栽培指导意见只以省级转发或商业转载形式出现，natesc.org.cn 原文未被搜索引擎收录，须站内定向补检。
- 推广平台（njtg.nercita.org.cn、12316）内容主体是第三方贡献，著作权不在平台，均未公示任何 AI 训练授权。
- 主动排除了行业聚合站、疑似镜像（njapi.agsoso.com）、聚合门户（agricoop.cn）与裸 IP 托管的疑似政府文件。

明确缺口：标准类一个候选都没有（本轮 429 失败）；`icama.org.cn` 加入域名过滤后零结果，近期农药登记公告完全未捕获；《农药标签和说明书管理办法》未命中；12316 页脚疑似标注"未经授权不得转载"（从乱码中辨识，需人工复核）。

## 实现过程中的发现

- AI 自己写的 `ingestion.py` 首版有真实缺陷：标题文本同时进入标题栈与正文缓冲，产生重复块；`<nav>`/`<footer>` 未在跳过清单里。两者都已修复并加了回归测试。
- provider 测试首版有一处测试自身写错（误把批内 `index` 当作跨批连续），修正的是测试而非实现。
- `build_source_ledger.py` 首版没兼容工作流导出的 `result` 嵌套，产出 0 条记录；已修复为同时接受两种形状。

## 未完成与限制

- **没有可用的真实农业语料**：68 条候选全部 quarantine，权利审核一条都没做，不能入索引、不能进蒸馏、不能进训练。
- dense 结果仍是**夹具上的 harness_validation**，不是研究结论；49 条片段无法区分检索器优劣。
- 教师生成保持禁用；DeepSeek 本轮只调用了免费的 `/models` 健康检查，未产生任何 completion 费用。
- BGE-M3 权重仍未下载、revision 仍未锁定；本轮改走 provider 路线，[ADR-0003](docs/adr/0003-dense-baseline-status.md) 的解除条件需相应更新。
- 标准类来源、中国农药信息网登记公告、农药标签管理办法均未覆盖。
- 所有外部调用都把文本发到了项目控制环境之外；`SiliconFlowEmbedder` 的文档字符串已写明不得指向未公开或个人材料。
- 未在 Linux/WSL2 容器或任何 GPU 上验证。

## 待确认项（需课题负责人）

1. 硅基流动/Tavily/DeepSeek 三个服务的正式合同条款、数据外发权限与费用上限，是否由负责人审核确认。本轮只在教师保持禁用的前提下做了最小验证调用。
2. 首批要放行（从 quarantine 到 approved）的来源范围，以及由谁联系权利人。
3. `RAED_TEACHER_ENABLED` 何时允许置为 true。
4. 被贴进聊天的硅基流动 key 由谁负责轮换。

## 复现入口

```powershell
$env:PYTHONPATH = 'src'
python -m unittest discover -s tests -v
python -m raed_agritrust.cli verify-all --root .
python -m raed_agritrust.cli sources-check --ledger data/manifests/sources.discovered-2026-10-06.json
python -m raed_agritrust.cli retrieval-eval --corpus data/fixtures/retrieval-corpus.jsonl `
  --queries data/fixtures/retrieval-queries.jsonl --qrels data/fixtures/retrieval-qrels.jsonl `
  --manifest data/fixtures/manifest.json --retrievers bm25,dense,hybrid-dense `
  --embedder siliconflow --allow-network
```

最后一条会向外部服务发送夹具文本，属数据外发，需 `--allow-network` 显式确认。
