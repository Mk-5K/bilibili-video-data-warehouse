B站视频流量离线数仓分析项目
轻量化单机数仓项目，面向数据工程 / 数据分析实习简历。

技术栈
DuckDB | Python | Pandas | Streamlit | Seaborn | Matplotlib

项目流程
1. 模拟 B 站视频原始业务数据接入
2. 数仓分层加工，统计投稿视频关键流量指标
3. 分析不同视频类型、时长分区的流量表现
4. 构建视频综合打分模型，评估内容质量
5. Streamlit 交互式分析看板

目录结构
├── all_video_trend.py          # 视频趋势数据处理
├── video_summary_with_tag.py   # 视频指标汇总、标签处理、打分计算
├── dashboard.py                # Streamlit 可视化看板
├── video_warehouse.duckdb     # DuckDB 数仓文件
├── *.png                       # 分析图表
├── *.csv                       # 中间结果导出
└── README.md



运行方式
bash
安装依赖
pip install duckdb pandas seaborn matplotlib streamlit scikit-learn

执行数据处理流程
python video_summary_with_tag.py

启动可视化看板
streamlit run dashboard.py

访问地址：`http://localhost:8501`
