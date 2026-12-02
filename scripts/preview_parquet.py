"""通用的 Parquet 数据预览工具。

功能：
  1. 查看 Schema（列名、数据类型）
  2. 预览前 N 行数据
  3. 支持目录（自动扫描所有子目录的 part.parquet）
  4. 支持带 WHERE 条件过滤预览
  5. 支持 Hive 分区自动解析（如 trade_date=xxx 目录）

用法：
    # 1. 预览单文件（前 5 行）
    python scripts/preview_parquet.py data/quote/trade_date=2026-11-13/part.parquet

    # 2. 预览整个目录（DuckDB 会自动把 trade_date 解析成列）
    python scripts/preview_parquet.py data/quote --limit 3

    # 3. 只查看 Schema 和列名（不看数据，非常快）
    python scripts/preview_parquet.py data_compact/quote/2026-11.parquet --schema

    # 4. 带条件过滤预览
    python scripts/preview_parquet.py data/quote --where "code='000001' AND trade_date='2026-11-13'" -n 10

    # 5. 统计行数（当表特别大时，方便快速看一眼）
    python scripts/preview_parquet.py data/quote --count
"""
import argparse
import sys
from pathlib import Path

import duckdb
import pandas as pd

# 全局设置 pandas 打印宽度，防止列太多被折叠
pd.set_option('display.max_columns', None)
pd.set_option('display.max_colwidth', 40)
pd.set_option('display.width', 1000)


def get_glob_path(path_str: str) -> str:
    """将传入的路径规范化为 DuckDB 能用的 glob 表达式。"""
    p = Path(path_str)
    if p.is_dir():
        # 如果是目录，扫描里面的所有 parquet
        # 使用 **/ 确保能递归扫描到 hive 分区子目录
        return str(p / "**" / "*.parquet").replace("\\", "/")
    else:
        # 如果是单文件或带通配符，直接原样返回
        return str(path_str).replace("\\", "/")


def main():
    ap = argparse.ArgumentParser(description="Parquet 快速预览工具")
    ap.add_argument("path", help="Parquet 文件路径或目录")
    ap.add_argument("-n", "--limit", type=int, default=5, help="预览行数（默认 5）")
    ap.add_argument("--schema", action="store_true", help="只打印 Schema，不读数据")
    ap.add_argument("--count", action="store_true", help="统计总行数（大表可能较慢）")
    ap.add_argument("-w", "--where", default=None, help="过滤条件，如 \"code='000001'\"")
    args = ap.parse_args()

    # 检查路径是否存在（如果是通配符则跳过检查）
    if "*" not in args.path and not Path(args.path).exists():
        print(f"❌ 路径不存在: {args.path}")
        sys.exit(1)

    glob_path = get_glob_path(args.path)
    con = duckdb.connect()

    # 统一使用的读取前缀
    # 加上 hive_partitioning 和 union_by_name 可以兼容各种复杂情况
    base_sql = f"read_parquet('{glob_path}', hive_partitioning=true, union_by_name=true)"

    print(f"📂 扫描路径: {glob_path}")
    print("-" * 60)

    try:
        # 1. 打印 Schema
        if args.schema or not args.count:
            desc_df = con.execute(f"DESCRIBE SELECT * FROM {base_sql}").df()
            print(f"📋 Schema ({len(desc_df)} 列):")
            print(desc_df.to_string(index=False))
            print("-" * 60)

        if args.schema:
            return

        # 2. 统计行数
        if args.count:
            count = con.execute(f"SELECT COUNT(*) FROM {base_sql}").fetchone()[0]
            print(f"🔢 总行数: {count:,}")
            return

        # 3. 预览数据
        where_clause = f"WHERE {args.where}" if args.where else ""
        query = f"SELECT * FROM {base_sql} {where_clause} LIMIT {args.limit}"
        
        if args.where:
            print(f"🔍 过滤条件: {args.where}")
            
        df = con.execute(query).df()
        
        if df.empty:
            print("⚠️ 查询结果为空。")
        else:
            print(f"👀 预览前 {len(df)} 行:")
            print(df.to_string(index=False))

    except Exception as e:
        print(f"❌ 读取失败: {type(e).__name__}: {e}")
    finally:
        con.close()


if __name__ == "__main__":
    main()