"""AMO 买卖结构。"""
from __future__ import annotations

import logging

import pandas as pd

from core.db import _q_df, AMO_GLOB

logger = logging.getLogger(__name__)


def get_amo_chart(
    code: str, start: str, end: str,
) -> dict:
    """个股买卖金额结构（超大/大/中/小 单的主买主卖原始金额）。

    返回:
      {"rows": [
        {"trade_date": "2026-10-29",
         "huge_buy": ..., "big_buy": ..., "medium_buy": ..., "small_buy": ...,
         "huge_sell": ..., "big_sell": ..., "medium_sell": ..., "small_sell": ...,
         "total_buy": ..., "total_sell": ...},
        ...
      ]}
    """
    sql = f"""
    SELECT trade_date,
           huge_order_buy, huge_order_sell,
           big_order_buy, big_order_sell,
           medium_order_buy, medium_order_sell,
           small_order_buy, small_order_sell
    FROM read_parquet({AMO_GLOB}, hive_partitioning=true, union_by_name=true)
    WHERE code = ? AND trade_date BETWEEN ? AND ?
    ORDER BY trade_date
    """
    df = _q_df(sql, [code, str(start), str(end)])
    if df.empty:
        return {"rows": []}

    df["trade_date"] = pd.to_datetime(df["trade_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    df = df[df["trade_date"].notna()]

    cols = ["huge_order_buy", "huge_order_sell",
            "big_order_buy", "big_order_sell",
            "medium_order_buy", "medium_order_sell",
            "small_order_buy", "small_order_sell"]
    import numpy as np
    for c in cols:
        # ⭐ 过滤掉 inf 和 -inf，再填 0，防止 JSON 序列化变成 null
        df[c] = (pd.to_numeric(df[c], errors="coerce")
                 .replace([np.inf, -np.inf], np.nan)
                 .fillna(0.0))

    def _fval(x):
        """安全转 float，NaN 和 None 统一转 0。"""
        return float(x) if pd.notna(x) and x is not None else 0.0

    rows = []
    for _, r in df.iterrows():
        # 1. 对每个分类金额进行绝对清洗
        huge_buy = _fval(r["huge_order_buy"])
        big_buy = _fval(r["big_order_buy"])
        medium_buy = _fval(r["medium_order_buy"])
        small_buy = _fval(r["small_order_buy"])
        
        huge_sell = _fval(r["huge_order_sell"])
        big_sell = _fval(r["big_order_sell"])
        medium_sell = _fval(r["medium_order_sell"])
        small_sell = _fval(r["small_order_sell"])

        # 2. 总金额用清洗后的数字求和，保证绝对一致
        tb = huge_buy + big_buy + medium_buy + small_buy
        ts = huge_sell + big_sell + medium_sell + small_sell
        
        if tb + ts <= 0:
            continue   # 停牌 / 无成交
            
        rows.append({
            "trade_date": r["trade_date"],
            "huge_buy": huge_buy,
            "big_buy": big_buy,
            "medium_buy": medium_buy,
            "small_buy": small_buy,
            "huge_sell": huge_sell,
            "big_sell": big_sell,
            "medium_sell": medium_sell,
            "small_sell": small_sell,
            "total_buy": tb,
            "total_sell": ts,
        })

    return {"rows": rows}
