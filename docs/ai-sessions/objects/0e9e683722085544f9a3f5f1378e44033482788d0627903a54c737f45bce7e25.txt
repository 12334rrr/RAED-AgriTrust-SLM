# 蒸馏独立契约与16,920条原文输入审查

2026-11-03；基线365f546，起点工作区干净。总目标R1–R9保持active；本轮新增正式R1/R3/R4均0，R2/R5/R6/R7无新增正式测量。

## 真实数据复核

对上一轮16,920条train/AGRIS候选重新核验物理语料SHA、selected签名、6.94GB父数据库SHA、12,406条父记录版本与子跨度、41个原XML包SHA，均相符。重跑已有abstract_codes索引范围规则：16,919条通过，1条因chunk_has_insufficient_abstract_context标为新输入审核排除。ID：f627c18ce684ea3a07d7da0bc951dcc7e4b70948818c5ea2721205ae29001582。未覆盖或切换活动索引；该发现应进入后续新知识版本隔离清单。

全部声明en，其中8条脚本冲突待语种复核。闭词表作物提及5,899、条件提及5,847；不代表农业适用判定。16,920条逐行审核位于本地data/processed/distillation-input-review/distillation-input-review-20261103-01/input-review.jsonl（约22MB），摘要与SHA见input-audit.json。全部仍待训练摘要权利范围与语义支持审查，formal_inputs=0。此处是实查，不因旧台账train=yes直接放行。

## 官方范围复核

本轮实际打开三份官方页面：

- [ODS介绍](https://www.fao.org/agris/agris-ods)：标注CC BY 4.0，范围为元数据及全文链接；提及机器学习用途。
- [下载页](https://www.fao.org/agris/download)：仍标CC BY 3.0 IGO，内容为可供机器使用的元数据。
- [使用政策](https://agris.fao.org/use_policy/en)：标注CC BY 4.0，同时不保证内容准确性、完整性或不侵害财产权。

推论：页面版本冲突尚在；通用元数据说明不能替代每篇摘要的范围与例外审查，尤其不能把关联全文或农药推荐自动纳入。此次未新建用途grant，旧台账/快照保持不变，没有发送项目数据或联系他人。

## 独立训练契约

新增distillation_contract.py和实际CLI audit_distillation_samples.py，不再使用EvalItem充当训练记录。契约保存sample/family/split/snapshot、问答/决策/确认条件、全部claims及citations、chunk/doc/source/text版本、原始字符坐标、缺条件、安全标记、教师/model/revision（可空但字段必须存在）、prompt/参数/时间、token/cost、验证器与审核状态、row_sha256。

机械检查：逐引用重切原文、复核版本/哈希和原始Unicode坐标，核对train和评测族排除；允许多个独立train来源族共同作为上下文，任一test族进入即失败；拒绝普通QA/派生材料作为独立原文证据。逐用途必须显式eligible且有依据引用。registry中权利依据字段的存在不替代真实许可解析器；这一接入仍待完成。

输出mechanical_candidates/quarantined并保留逐关问题，任何结果formal_r3_eligible=false。不因引用逐字存在推定claim蕴含、全核心主张覆盖、语义一致或农药安全；这些独立字段均not_measured，须后续三关实质检查与专家校准。fixture中的同数字换作物示例证明：即便出处存在，也不能获得正式资格。

样本JSONL流式处理、重复ID或空白归一问题隔离；输入文件开头/结尾SHA复核，漂移时不生成完成报告；坏JSON/非对象隔离。证据registry当前一次读入内存，不能据此宣称百万规模内存验证通过；本命令供蒸馏批次使用，不消费整库。

实际CLI使用合成2样本：1机械候选、1跨度错误隔离，formal_R3=0；没有把fixture作为真实生成。最新输出data/processed/distillation-contract-smoke/distillation-contract-20261103-03/。前两次smoke保留以记录契约开发过程，后续以03为准。

## 验证与复现

11项契约测试覆盖引用/版本/坐标/unknown用途/test族/QA来源/跨源/快照变化/同数字异主体不证明接地/重复/缺字段/JSON错误/输入运行中漂移等。完整737测试通过（见本轮日志）；无新增依赖、付费请求或GPU使用。门禁未改，费用0。

实际运行：

```bash
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python data/interim/distillation-contract-20261103-01/_audit_inputs.py
PYTHONPATH=src /opt/anaconda3/envs/raed-agritrust-migration/bin/python scripts/audit_distillation_samples.py --samples data/interim/distillation-contract-20261103-01/_samples-final.jsonl --evidence data/interim/distillation-contract-20261103-01/_evidence-final.jsonl --output data/processed/distillation-contract-smoke/distillation-contract-20261103-03
PYTHONPATH=data/interim/corpus-wiki-remediation-20261028-01/_runtime:src /opt/anaconda3/envs/raed-agritrust-migration/bin/python -m unittest discover -s tests -v
```

原件审核探针与日志在data/interim/distillation-contract-20261103-01/_*；原文派生审查只留本地。无新原始数据下载，dashboard-raw-extensions不新增。未完成：真实逐用途解析器接入、语义三关/校准、专家审核导入到训练、正式SFT导出与加载器、单次教师计费适配器接预算、知识质量整改及R2–R9其余要求。下一步继续修正语言/上下文问题并将合法来源池接入训练契约；不能宣布全部训练管线完成或因缺专家停止其他工程。
