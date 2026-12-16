import duckdb
import pandas as pd
import glob
import os

con = duckdb.connect("video_warehouse.duckdb")

all_df_list = []
file_list = glob.glob("*发稿*.csv")

for fp in file_list:
    filename = os.path.basename(fp)
    df = pd.read_csv(fp, dtype=str)
    df["filename"] = filename

    if "48小时" in filename:
        df["data_type"] = "post_48h"
    elif "发稿后30天" in filename:
        df["data_type"] = "post_30d"
    elif "近30天" in filename:
        df["data_type"] = "recent_30d"
    else:
        df["data_type"] = "other"
    all_df_list.append(df)

df_raw = pd.concat(all_df_list, ignore_index=True)
con.register("raw_all", df_raw)

con.sql("""
CREATE OR REPLACE VIEW ods_video_raw AS
SELECT
    regexp_extract(filename, '(\d+)') AS video_id,
    data_type,
    "时间" AS ts_str,
    "播放量" AS play_str,
    "涨粉" AS fans_inc_str,
    "点赞" AS like_str
FROM raw_all
WHERE "时间" != '累计'
  AND "时间" IS NOT NULL
  AND "时间" <> '';
""")

con.sql("""
CREATE OR REPLACE TABLE dwd_video_detail AS
SELECT
    video_id,
    data_type,
    TRY_CAST(ts_str AS TIMESTAMP) AS ts,
    TRY_CAST(CASE WHEN play_str IN ('-', '') THEN NULL ELSE play_str END AS INT) AS play,
    TRY_CAST(CASE WHEN fans_inc_str IN ('-', '') THEN NULL ELSE fans_inc_str END AS INT) AS fans_inc,
    TRY_CAST(CASE WHEN like_str IN ('-', '') THEN NULL ELSE like_str END AS INT) AS likes
FROM ods_video_raw
WHERE TRY_CAST(ts_str AS TIMESTAMP) IS NOT NULL;
""")

#冷启动汇总
df_cold = con.sql("""
WITH video_start_h AS (
    SELECT video_id, MIN(ts) AS publish_time
    FROM dwd_video_detail
    WHERE data_type = 'post_48h'
    GROUP BY video_id
)
SELECT
    v.video_id,
    s.publish_time,
    SUM(v.play) AS play_48h_total
FROM dwd_video_detail v
JOIN video_start_h s ON v.video_id = s.video_id
WHERE v.data_type = 'post_48h'
GROUP BY v.video_id, s.publish_time
ORDER BY play_48h_total DESC;
""").df()

#发稿后30天生命周期
df_life = con.sql("""
WITH video_start_d AS (
    SELECT video_id, MIN(ts) AS publish_time
    FROM dwd_video_detail
    WHERE data_type = 'post_30d'
    GROUP BY video_id
)
SELECT
    v.video_id,
    s.publish_time,
    SUM(CASE WHEN DATE_DIFF('hour', s.publish_time, v.ts) <= 48 THEN v.play ELSE 0 END) AS play_in_48h_from_day,
    SUM(CASE WHEN DATE_DIFF('hour', s.publish_time, v.ts) > 48 THEN v.play ELSE 0 END) AS play_long_tail,
    SUM(v.play) AS play_total_30d
FROM dwd_video_detail v
JOIN video_start_d s ON v.video_id = s.video_id
WHERE v.data_type = 'post_30d'
GROUP BY v.video_id, s.publish_time
ORDER BY play_long_tail DESC;
""").df()

#近30天回流
df_reflow = con.sql("""
SELECT
    video_id,
    MIN(ts) AS stat_start,
    MAX(ts) AS stat_end,
    SUM(play) AS play_recent_30d,
    SUM(fans_inc) AS fans_recent_30d
FROM dwd_video_detail
WHERE data_type = 'recent_30d'
GROUP BY video_id
ORDER BY play_recent_30d DESC;
""").df()

#汇总表（修复核心：先取出发布时间）
df_summary = con.sql("""
WITH cold_raw AS (
    SELECT video_id, MIN(ts) AS publish_time, SUM(play) AS play_48h_total
    FROM dwd_video_detail
    WHERE data_type = 'post_48h'
    GROUP BY video_id
),
life_raw AS (
    SELECT
        v.video_id,
        SUM(CASE WHEN DATE_DIFF('hour', s.publish_time, v.ts) > 48 THEN v.play ELSE 0 END) AS play_long_tail,
        SUM(v.play) AS play_total_30d
    FROM dwd_video_detail v
    JOIN (SELECT video_id, MIN(ts) AS publish_time FROM dwd_video_detail WHERE data_type='post_30d' GROUP BY video_id) s
      ON v.video_id = s.video_id
    WHERE v.data_type = 'post_30d'
    GROUP BY v.video_id
),
reflow_raw AS (
    SELECT video_id, SUM(play) AS play_recent_30d
    FROM dwd_video_detail
    WHERE data_type = 'recent_30d'
    GROUP BY video_id
)
SELECT
    COALESCE(cold_raw.video_id, life_raw.video_id, reflow_raw.video_id) AS video_id,
    cold_raw.publish_time,
    cold_raw.play_48h_total,
    life_raw.play_long_tail,
    life_raw.play_total_30d,
    reflow_raw.play_recent_30d
FROM cold_raw
FULL OUTER JOIN life_raw ON cold_raw.video_id = life_raw.video_id
FULL OUTER JOIN reflow_raw ON COALESCE(cold_raw.video_id, life_raw.video_id) = reflow_raw.video_id
ORDER BY COALESCE(cold_raw.play_48h_total,0) DESC;
""").df()

print("==== 冷启动指标（48小时小时明细） ====")
print(df_cold)
print("\n==== 生命周期 & 长尾（发稿后30天） ====")
print(df_life)
print("\n==== 存量回流（近30天自然日） ====")
print(df_reflow)
print("\n==== 总汇总表 ====")
print(df_summary)

df_summary.to_csv("video_summary_result.csv", index=False, encoding="utf-8-sig")

#视图1：all_video_trend 时序明细视图
con.sql("""
CREATE OR REPLACE VIEW all_video_trend AS
SELECT * FROM dwd_video_detail;
""")

#视图2：video_summary 单视频汇总指标视图
con.sql("""
CREATE OR REPLACE VIEW video_summary AS
WITH cold_raw AS (
    SELECT video_id, MIN(ts) AS publish_time, SUM(play) AS play_48h_total
    FROM dwd_video_detail
    WHERE data_type = 'post_48h'
    GROUP BY video_id
),
life_raw AS (
    SELECT
        v.video_id,
        SUM(CASE WHEN DATE_DIFF('hour', s.publish_time, v.ts) > 48 THEN v.play ELSE 0 END) AS play_long_tail,
        SUM(v.play) AS play_total_30d
    FROM dwd_video_detail v
    JOIN (SELECT video_id, MIN(ts) AS publish_time FROM dwd_video_detail WHERE data_type='post_30d' GROUP BY video_id) s
      ON v.video_id = s.video_id
    WHERE v.data_type = 'post_30d'
    GROUP BY v.video_id
),
reflow_raw AS (
    SELECT video_id, SUM(play) AS play_recent_30d
    FROM dwd_video_detail
    WHERE data_type = 'recent_30d'
    GROUP BY video_id
)
SELECT
    COALESCE(cold_raw.video_id, life_raw.video_id, reflow_raw.video_id) AS video_id,
    cold_raw.publish_time,
    cold_raw.play_48h_total,
    life_raw.play_long_tail,
    life_raw.play_total_30d,
    reflow_raw.play_recent_30d
FROM cold_raw
FULL OUTER JOIN life_raw ON cold_raw.video_id = life_raw.video_id
FULL OUTER JOIN reflow_raw ON COALESCE(cold_raw.video_id, life_raw.video_id) = reflow_raw.video_id;
""")

#视图3：account_total 账号大盘
con.sql("""
CREATE OR REPLACE VIEW account_total AS
SELECT
    COUNT(DISTINCT video_id) AS video_cnt,
    SUM(play_48h_total) AS sum_48h_play,
    SUM(play_long_tail) AS sum_long_tail_play,
    SUM(play_total_30d) AS sum_30d_play,
    SUM(play_recent_30d) AS sum_reflow_play
FROM video_summary;
""")

#打印三张视图的样例
print("\n==== 校验 all_video_trend 前5条明细 ====")
print(con.sql("SELECT * FROM all_video_trend LIMIT 5").df())
print("\n==== 校验 video_summary ====")
print(con.sql("SELECT * FROM video_summary ORDER BY play_total_30d DESC").df())
print("\n==== 校验 account_total 账号大盘 ====")
print(con.sql("SELECT * FROM account_total").df())

con.sql("""
CREATE OR REPLACE TABLE video_meta (
    video_id INT PRIMARY KEY,
    cp_group VARCHAR,
    content_type VARCHAR,
    duration_tag VARCHAR
);
""")

con.sql("""
INSERT INTO video_meta (video_id, cp_group, content_type, duration_tag)
VALUES
(1, 'cp_main', '酸涩', '中长'),
(2, 'cp_main', '氛围感', '中长'),
(3, 'cp_main', '卡点', '中长'),
(4, 'cp_main', '甜', '长'),
(5, 'cp_main', '卡点', '中长'),
(6, 'cp_main', '拉郎', '中长'),
(7, 'cp_main', '拉郎', '短'),
(8, 'cp_main', '甜', '长'),
(9, 'cp_main', '卡点', '短'),
(10, 'cp_main', '卡点', '中长'),
(11, 'cp_main', '卡点', '中长'),
(12, 'cp_main', '氛围感', '长'),
(13, 'cp_main', '卡点', '短'),
(14, 'cp_main', '甜', '长'),
(15, 'cp_main', '氛围感', '中长'),
(16, 'cp_test', '酸涩', '中长');
""")

con.sql("""
CREATE OR REPLACE VIEW video_summary_with_tag AS
SELECT vs.*, vm.cp_group, vm.content_type, vm.duration_tag
FROM video_summary vs
LEFT JOIN video_meta vm ON vs.video_id = vm.video_id;
""")
con.close()

