# 数据可用性答复核查

用户可见请求（原话）：“现在又任何一条可以直接使用的数据吗”。记录范围为可见消息与本轮工具结果，未取得客户端完整会话导出。

结论：有可直接用于本地检索研发的实际数据。激活工程索引887,714片段/24冻结批次；不能等同正式R1验收、独立Hit@5或可直接训练样本。此前完成批次仍待提交，本轮保留原有全部暂存内容并核对显式审核路径。

实测：通过标准库urllib对127.0.0.1:8767/api/global-index?q=wheat%20irrigation%20soil%20yield发起只读请求，HTTP200、ready、返回5条；第一条为PMC12549285论文正文片段，题为Optimizing irrigation scheduling for winter wheat using the AquaCrop model in Xinjiang, China。读取对应本地原XML、SHA256与片段文本SHA256相符；原XML许可元素指向CC BY4.0，与逐篇来源台账index=yes一致。train/distill/external_teacher仍unknown；split=train是冻结分组标签，不是训练授权。该例为研究证据，未做独立事实/农技适用性验收，不能直接用作生产施药或灌溉处方。

来源为本地已持有原件与台账：https://pmc.ncbi.nlm.nih.gov/articles/PMC12549285/ ，本轮未重新请求外站。原始返回与核查中间件仅本地data/interim/usability-check-20261028-01/_query.json、_verification.json；Git仅保存结论摘要。没有新增依赖、教师调用、训练或公开上传。

实际核查命令：读取项目政策/要求/架构、当前active pointer及独立审计；Python hashlib/ElementTree核对原XML和许可、检查sources.researched.json；git diff --cached路径对照上一轮_reviewed-stage-paths.json，无额外未审路径，4个预期快照已在HEAD未产生差异。随后执行CLI record/verify-all及根目录/暂存JSON/凭据模式/diff检查，再正常私有SSH提交推送，结果以实际终端为准。上一轮完整回归583通过，本轮只读核查没有新增生产代码修改，未重复回归。

尚未完成：百万合格唯一知识、独立检索评测、真实接地蒸馏与训练/课题验收。持续数据目标保持active；未停止后台获取或改写旧manifest。
