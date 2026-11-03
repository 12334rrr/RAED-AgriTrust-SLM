# 教师前提核查（2026-11-03）

本轮仅访问官方公开条款；没有向服务发送项目数据、密钥或生成请求，费用0。

已有授权：`configs/auto-release.json`记录2026-10-10用户明确同意240条试点、最多320次请求，必须先报告成本/通过率再扩量。保留授权，不将其扩大到2万条或擅改.env。当前本地门禁实查为false。

官方页面：

- https://console.volcengine.com/ark/region:cn-beijing/docs/volcengine-ark-platform-terms ，页面标注2026-10-15更新、2026-08-11生效。第1.2条说明完整协议还包含订单/隐私政策等；3.7.2/3.7.3要求按实际模型核对专有服务条款或开源许可证。单看平台条款不足以证明当前endpoint的留存和学生训练用途可用。
- https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html ，页面标注2026-02-10更新。该隐私政策涉及用户输入和留存，不能据此推定当前API具有零留存保证；实际账户协议/API范围仍需核查。

本轮判断：完成官方平台条款的初查，尚未完成endpoint/model、订单、留存选项、生成数据训练用途和逐来源external_teacher范围的闭环。不以通用安全营销页面替代合同证据。对应依赖登记仍为partial_review，不放行真实语料调用。

工程修正：teacher_pilot内部原先直接teacher_enabled=True；现先检查真实门禁再创建Ark/DeepSeek，同时选材要求train split及train/distill/external_teacher三项有效资格。单元负例证明门禁关闭时两者均未构造。

剩余精确依赖：实际模型/endpoint及账户条款的证据、允许外发来源与最小字段清单、预算上限/费率/失败重试记账、真实专家校准。既有240条试点授权无需重问；开启门禁与扩量费用如无已有明确依据须单独确认。现有试点尚未实现货币预算/幂等费用账本，不能声称已可直接放量。
