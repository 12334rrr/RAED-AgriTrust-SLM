# 模型权重获取合规说明（BAAI/bge-m3）

状态：**未锁定 revision，未下载权重**。截至 2026-10-05，本仓库没有任何 bge-m3 权重文件，
`configs/models/bge-m3.lock.json` 中 `revision`、`local_path`、`manifest_sha256` 均为
`null`，`downloaded` 为 `false`。本文描述的是获取流程与合规约束，**不是已完成的下载记录**。

## 为什么 revision 必须是 40 位十六进制 commit

- 项目规则（CLAUDE.md「工程和验证」）要求实装前锁定模型 revision，禁止把 `latest` 等
  可浮动引用作为复现实验依据。权重文件一旦更换而引用不变，评测就不可复现，也无法审计
  某次评测究竟用了哪些参数。
- 40 位小写十六进制是 Hugging Face 上 commit 的固定长度标识，指向不可变的历史快照；
  `main`、`latest`、tag 名都会随上游移动，因此 `scripts/fetch_model.py` 用
  `^[0-9a-f]{40}$` 校验并直接拒绝其它形式。
- 锁定 revision 后必须同步写回 `configs/models/bge-m3.lock.json`（`revision`、
  `revision_status`、`downloaded`、`local_path`、`manifest_sha256`），并在
  `docs/compliance/dependencies.csv` 追加登记行，之后才允许在配置中引用该模型。

## 权重不进 Git，存放于受控外部目录

- 原始用户咨询、密钥、受限资料和**大模型权重不进 Git**。bge-m3 权重为多 GB 二进制文件，
  进入仓库历史后无法干净移除，且仓库是 private 研究仓库，不承担权重分发职能。
- 推荐把权重放在仓库工作树之外的受控目录（例如独立的本地数据盘目录），并将目录地址、
  revision、清单哈希登记在 lock 文件与 dependencies.csv 中；仓库只保存受控对象的地址、
  哈希与获取方法。
- `scripts/fetch_model.py` 会拒绝向仓库工作树内未被 `.gitignore` 覆盖的路径写入，并打印
  明确的拒绝信息；工具不修改 `.gitignore`。若确需放在仓库内（如 `models/`，已被
  `.gitignore` 覆盖），也必须保证 `git status` 不出现权重文件，且不执行 `git add -f`。

## 许可证拆分与许可文件哈希

- 模型卡（model card）声明的权重许可是 **MIT**；加载器代码
  （FlagEmbedding 的 `BGEM3FlagModel` 等加载实现）许可为 **MIT**。二者是不同对象、
  不同来源，必须分别核验、分别登记，不得混为一谈。
- 引入前须核对上游官方源（Hugging Face 模型页与 FlagEmbedding 官方仓库）中的 LICENSE
  原文与版本；仅凭博客或转载页面记录许可不予采信。
- 下载完成时，`scripts/fetch_model.py` 生成的 `MANIFEST.sha256` 会覆盖目标目录内
  每个文件（含 LICENSE 文件）。**必须在 fetch 时记录许可文件（如 `LICENSE`、
  `NOTICE`，若存在）的 SHA-256**，把模型、加载器与许可文件哈希一并登记进
  `docs/compliance/dependencies.csv`，并把 `MANIFEST.sha256` 文件本身的哈希写入
  lock 文件的 `manifest_sha256` 字段。若后续版本更换，须重新登记。

## 网络可达性与镜像策略

- 2026-10-05 在开发机上观测到 **huggingface.co 不可达**（连接 20 秒后超时）。
- 因此 `scripts/fetch_model.py` 的 `--endpoint` 参数可配置，默认仍是官方
  `https://huggingface.co`；下载失败时工具会打印明确的失败信息并以非零码退出，
  **不会静默降级**。
- 截至今日**没有审核过任何第三方镜像**，工具也不内置任何镜像回退。在某个镜像来源
  经过正式核验（来源身份、完整性机制、许可合规）并登记进本文与 dependencies.csv
  之前，不得使用 `--endpoint` 指向任何第三方镜像，**当前下载处于未验证状态**。

## 未来操作者应执行的确切命令

前提：已选定并锁定 revision（40 位 hex），并在批准的运行环境中安装了
`huggingface_hub`。目标目录建议在仓库外，例如（示例路径，需按实际环境确定）：

```bash
cd G:/Code/RAED-AgriTrust-SLM
python scripts/fetch_model.py \
  --model BAAI/bge-m3 \
  --revision <40位commit哈希> \
  --dest "G:/models-controlled/bge-m3" \
  --endpoint https://huggingface.co
```

说明：

- `--dest` 指向仓库内路径时，该路径必须已被 `.gitignore` 覆盖，否则工具拒绝写入。
- 下载完成后工具会打印并写入 `<dest>/MANIFEST.sha256`（`relpath  sha256` 逐文件清单），
  并输出文件数与总字节数。
- 若事先有可信的预期校验清单，可加 `--expected-sha256 <清单文件>`（每行
  `relpath  sha256`），工具在下载后逐项核对，任何缺失或不一致都会以非零码失败。
- 工具使用 `token=False`：不认证、不上传、除模型文件下载外不调用任何其它 API。

## 下载后的登记步骤（尚未执行）

1. 把锁定的 revision、`local_path`、`manifest_sha256`、`downloaded: true` 写入
   `configs/models/bge-m3.lock.json`。
2. 把模型权重、FlagEmbedding 加载器代码、许可文件哈希登记进
   `docs/compliance/dependencies.csv`。
3. 在真实评测中记录同数据、同硬件、同提示模板与检索条件，报告失败、置信区间、
   拒答率与覆盖率。

再次强调：**截至 2026-10-05，未下载任何权重文件，本文与 lock 文件均不代表已完成获取。**
