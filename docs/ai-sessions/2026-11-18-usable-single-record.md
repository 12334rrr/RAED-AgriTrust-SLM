# 一条完整可用数据的现场核验

用户原话：“是否已经有完整的一条可用的数据”。本轮为单条实物核验与答复，不代表用户取消持续数据准备；保留现有活写清单和新来源产物。基线2e57a10，配置SSH远端未改。记录为可见交互与实际执行摘要，没有客户端完整导出或隐式思维链。

重新读取共享政策、requirements和证据协议。检查冻结s005的export-manifest全部outputs，字节数/mtime/SHA均通过。选取messages.jsonl第3行，sample_id=0000c3414ecb0ea8eed8de6fd68ed20a6742fe8e79c7682146ce1ecc0f371983，花生土壤干燥反应研究问答。原文出处 https://pmc.ncbi.nlm.nih.gov/articles/PMC6162707/ ，DOI10.3390/cells7090123，所保存的具体原文许可CC-BY-4.0。

实际使用项目解释器/PYTHONPATH=src执行只读加载和断言：JSON可加载、样本hash重算、train拆分、所有claim逐字跨度、原始JATS文件SHA、生成与复核真实回执均通过。两次回执实际模型均gpt-6-astra；生成、复核逐项与工作库中对应结果一致，已保存的成功状态真实存在。没有进行模型新调用，也没有产生新API费用。

将该完整行原样另导出为data/processed/data-examples/usable-sample-20261118-01/sample.json；verification.json含检查结果，manifest.json含来源和真实回执绑定，均留本地，不向Git上传问答/原件/模型回执。研发用途范围为带证据的SFT输入和管线加载验证；不是独立人工金标、正式接地率证明或全部项目数据完成。未运行训练或声称农户直接可执行处方。核验成功不把这条研究观察推广成普遍灌溉阈值。

可复现入口：上述sample.json、本轮manifest和冻结s005/messages.jsonl第3行。用户答复应明确“有，已有完整可加载的研发样本”，给出样例下载与证据/坐标/来源/审核完备性；同时简短标明模型核验与项目验收区别。按本轮新session归档并verify-all，暂存只含本记录与新会话对象；Git结果以实测为准。
