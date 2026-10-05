# 数据管理

Git 只保存经审查可分享的 schema、清单、数据卡和小型合成测试样例。原文、个人信息、模型权重、向量索引和批量日志不进入 Git 历史；使用受控对象存储，以内容哈希、版本清单和访问说明关联到提交。项目代码及这些索引均保存在指定私有 GitHub 仓库。

目录约定：`raw/` 原始授权文件；`quarantine/` 权限或质量未明确的文件；`interim/` 解析与清洗；`processed/` 已通过闸门的数据；`manifests/` 可提交的来源与版本信息；`fixtures/` 合成工程夹具（`synthetic: true`，不是农业数据）。上述大数据目录由管线按需创建，当前没有真实农业语料。

## 来源台账与权限

来源权限按**用途**分别记录，不使用单一 `open=true`。六项用途为 `download`、`index`、`train`、`distill`、`redistribute`、`external_teacher`，每项取值为 `yes`/`no`/`unknown`。

三条硬规则由 `src/raed_agritrust/sources.py` 实现并在 `tests/test_sources.py` 中测试：

1. **缺失不等于 yes**。台账中缺少某个用途的取值是错误，不会被当作授权。
2. **unknown 一律 quarantine**，不得用于任何用途。
3. **声称 yes 必须留下证据**。任一用途为 `yes` 时，`permission_evidence_ref` 必须非空。

状态机：`discovered → rights_review → approved → ingested → validated`，另有 `quarantine`、`rejected`、`expired`。`rejected` 与 `expired` 必须写明原因，且不会因为移动文件目录而恢复可用。

校验命令：

```powershell
$env:PYTHONPATH = 'src'
python -m raed_agritrust.cli sources-check --ledger data/manifests/sources.example.json
```

退出码 0 表示无错误，1 表示存在错误，2 表示仅有警告且使用了 `--strict`。示例台账见 `manifests/sources.example.json`；它是结构示例，**不是已登记的真实来源，也不代表任何材料已获授权**。

`docs/research/2026-10-05-data-compliance.md` 第 3 节给出的是当日调研阶段的字段清单草案（使用 `allow_*` 命名）。实现时把用途统一为上面的六项并归入 `rights` 对象；以 `sources.py` 的常量为准，草案与实现不一致处按实现执行，并以本文件为准。
