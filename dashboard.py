import streamlit as st
import duckdb
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['SimHei']
plt.rcParams['axes.unicode_minus'] = False

con = duckdb.connect("video_warehouse.duckdb")

st.set_page_config(page_title="短视频AIGC数仓分析看板", layout="wide")
st.title("短视频内容流量分析看板｜AIGC数据项目")

# 关联拿到标签+指标+score
sql = """
SELECT vst.*, vs.score
FROM video_summary_with_tag vst
LEFT JOIN video_score vs ON vst.video_id = vs.video_id
"""
df_tag = con.sql(sql).df()

st.sidebar.header("筛选条件")
ctype_list = ["全部"] + sorted(df_tag["content_type"].dropna().unique().tolist())
selected_type = st.sidebar.selectbox("内容类型", ctype_list)

if selected_type != "全部":
    df_filter = df_tag[df_tag["content_type"] == selected_type]
else:
    df_filter = df_tag

col1, col2, col3 = st.columns(3)
col1.metric("视频总数", len(df_filter))
col2.metric("平均30天播放", round(df_filter["play_total_30d"].mean(), 2))
col3.metric("平均48h冷启动播放", round(df_filter["play_48h_total"].mean(), 2))

st.subheader("视频综合打分表")
st.dataframe(df_filter.sort_values("score", ascending=False), use_container_width=True)

st.subheader("流量分布箱线图")
fig, ax = plt.subplots(figsize=(8, 4))
sns.boxplot(data=df_filter, x="content_type", y="play_total_30d", hue="content_type", legend=False)
ax.set_title("各类型30天播放分布")
st.pyplot(fig)

st.subheader("综合得分排行")
fig2, ax2 = plt.subplots(figsize=(10, 4))
# 过滤掉没有得分的，防止绘图报错
df_rank = df_filter.dropna(subset=["score"]).sort_values("score", ascending=False)
sns.barplot(data=df_rank, x="video_id", y="score", hue="content_type", legend=False)
ax2.set_title("视频得分排名")
st.pyplot(fig2)

con.close()
