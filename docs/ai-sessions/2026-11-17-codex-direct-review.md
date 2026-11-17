# Codex直接使用与独立样本复核

用户原话“此外直接使用codex的模型进行大模型使用不可以吗 必须使用deeepseek的api吗”。此消息补充原有完成全部数据准备任务，明确进一步确认Codex优先路线。前一轮用户质疑为何停止，已经说明200篇试运行后停止未满足任务。该轮被用户中断，未新建数据生产脚本或启动DeepSeek扩批。

本轮使用openai-docs技能核对实际产品能力。command -v codex指向已安装ChatGPT内嵌CLI，版本0.169.0-alpha.11.1。codex login status返回Logged in using ChatGPT。codex exec --help支持非交互、stdin、schema、只读sandbox、ephemeral。官方文档确认复用保存登录以及ChatGPT订阅登录方法。依据 https://learn.chatgpt.com/docs/non-interactive-mode 和 https://learn.chatgpt.com/docs/auth 。因此无需把DeepSeek API作为必须条件。当前会话本身可直接作证据核读；独立CLI还需实测连接。

执行两次无项目数据探针，仅请求回复CODEX_READY，禁用工具和文件读取。第一次忽略用户配置的只读ephemeral调用等待后主动终止；第二次指定既有配置模型gpt-6-astra/low、stdin DEVNULL、90秒超时，返回probe_timeout_90s。事件只有turn.started及request timed out重连，无CODEX_READY结果。原日志仅在data/interim/codex-direct-20261117-01/，不归档事件正文。不能把本机已登录等同于CLI跑批已成功。首次用系统Python读tomllib失败，改用项目Python成功，未改环境。没有更改认证、密钥或全局配置。

实际使用当前Codex模型gpt-6.1-sol，读取上轮149问答的位置0、37、74、111、148及对应冻结原文、引文，对其作跨模型证据复核。3条supported_in_scope，2条revise（趋势措辞不应强化为确定陈述；小麦需水比较缺作物/环境/指标条件）。五条引用坐标均逐字复算。诊断样本不用于总体准确率、金标准校准或正式计数。结果落data/processed/codex-evidence-review/codex-review-20261117-01/reviews.jsonl，report和manifest绑定实际输入与输出。未新增DeepSeek请求或费用，50元授权余额继续沿用。

回复明确可以直接使用Codex，后续优先Codex；区分当前会话可用和CLI连接尚未成功。不声称全部数据或全自动后台已完成。全部数据准备目标延续，尚需解决真实扩量、语义质量、检索及农药评测证据。按每轮协议创建独立manifest、verify-all后归档到配置私有SSH远端，推送结果以实际工具为准。本记录只保存可见需求与执行摘要，未取得正式会话导出。
