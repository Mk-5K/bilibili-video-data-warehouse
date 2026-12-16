import duckdb
import pandas as pd
import numpy as np

con = duckdb.connect("video_warehouse.duckdb")


#取出带标签的全部视频指标
df_sum = con.sql("SELECT * FROM video_summary_with_tag").df()

# 基础描述统计
print("\n==== 步骤2：指标描述统计 ====")
print(df_sum[["play_48h_total","play_long_tail","play_total_30d"]].describe())

# 用四分位数划分爆款 / 普通 / 低流量（基于30天总播放）
q1 = df_sum["play_total_30d"].quantile(0.25)
q3 = df_sum["play_total_30d"].quantile(0.75)

def tag_flow_level(val):
    if pd.isna(val):
        return "未知"
    if val >= q3:
        return "爆款"
    elif val >= q1:
        return "普通"
    else:
        return "低流量"

df_sum["flow_level"] = df_sum["play_total_30d"].apply(tag_flow_level)

print("\n==== 流量分级结果 ====")
print(df_sum[["video_id","play_total_30d","flow_level","cp_group","content_type"]])

df_sum.to_csv("video_summary_with_tag_result.csv", index=False, encoding="utf-8-sig")


#按内容类型分组，求均值、数量
group_sql = """
SELECT
    content_type,
    COUNT(video_id) AS video_cnt,
    AVG(play_48h_total) AS avg_48h,
    AVG(play_long_tail) AS avg_longtail,
    AVG(play_total_30d) AS avg_total_30d
FROM video_summary_with_tag
GROUP BY content_type;
"""
df_group = con.sql(group_sql).df()
print("\n==== 步骤3 SQL分组统计结果 ====")
print(df_group)


import seaborn as sns
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False

plt.figure(figsize=(8,5))
sns.boxplot(data=df_sum, x="content_type", y="play_total_30d", hue="content_type", palette="Set2", legend=False)
plt.title("不同内容类型 - 30天总播放分布")
plt.xlabel("内容类型")
plt.ylabel("总播放量")
plt.tight_layout()
plt.savefig("boxplot_content_type.png", dpi=300)
plt.show()

plt.figure(figsize=(8,5))
sns.boxplot(data=df_sum, x="duration_tag", y="play_long_tail", hue="duration_tag", palette="Set3", legend=False)
plt.title("不同时长标签 - 长尾播放分布")
plt.xlabel("时长分组")
plt.ylabel("长尾播放")
plt.tight_layout()
plt.savefig("boxplot_duration_longtail.png", dpi=300)
plt.show()

corr_sql = """
SELECT play_48h_total, play_long_tail, play_total_30d
FROM video_summary_with_tag;
"""
df_corr = con.sql(corr_sql).df()

#计算皮尔逊相关系数
corr_matrix = df_corr.corr()
print("\n==== 相关系数矩阵 ====")
print(corr_matrix)

#绘制热力图
plt.figure(figsize=(6,5))
sns.heatmap(corr_matrix, annot=True, cmap="coolwarm", vmin=-1, vmax=1)
plt.title("指标相关性热力图")
plt.tight_layout()
plt.savefig("corr_heatmap.png", dpi=300)
plt.show()

from sklearn.preprocessing import MinMaxScaler

score_sql = """
SELECT video_id, content_type, play_48h_total, play_long_tail, play_total_30d
FROM video_summary_with_tag
WHERE play_48h_total IS NOT NULL;
"""
df_score = con.sql(score_sql).df()

# 归一化
scaler = MinMaxScaler()
cols = ["play_48h_total", "play_long_tail", "play_total_30d"]
df_score[["norm_48h", "norm_longtail", "norm_total"]] = scaler.fit_transform(df_score[cols])

# 权重：冷启动0.4，长尾0.3，总量0.3
df_score["score"] = (
    df_score["norm_48h"] * 0.4
    + df_score["norm_longtail"] * 0.3
    + df_score["norm_total"] * 0.3
)

# 按分数倒序
df_score = df_score.sort_values("score", ascending=False)
print("\n==== 步骤6 视频综合打分排名 ====")
print(df_score[["video_id","content_type","score"]])

# 柱状图：视频综合得分排名
plt.figure(figsize=(10,5))
sns.barplot(data=df_score, x="video_id", y="score", hue="content_type", legend=False)
plt.title("短视频内容综合得分排名")
plt.xlabel("video_id")
plt.ylabel("综合得分")
plt.tight_layout()
plt.savefig("video_score_rank.png", dpi=300)
plt.show()

con.sql("CREATE OR REPLACE TABLE video_score AS SELECT * FROM df_score")
