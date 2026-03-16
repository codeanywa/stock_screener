#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
股票筛选 Web 应用 (Stock Screener Web App)
==========================================
Flask 后端：提供文件上传、策略筛选、结果导出等 API。
启动方式:
    python app.py
    然后浏览器访问 http://localhost:5678
"""

import io
import json
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request, send_file

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100MB
UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# 全局缓存：session_id -> { df, mapper, filename, upload_time }
DATA_CACHE: Dict[str, dict] = {}


# =========================================================================
# 列映射器
# =========================================================================

class ColumnMapper:
    FIELD_DEFS: Dict[str, Tuple[List[str], bool]] = {
        "代码":       (["代码", "股票代码", "证券代码", "code", "symbol"], True),
        "名称":       (["名称", "股票名称", "简称", "证券简称", "name"], True),
        "最新价":     (["最新价", "收盘价", "现价", "close", "price"], False),
        "涨跌幅":     (["涨跌幅", "涨幅", "change_pct"], False),
        "行业":       (["行业", "所属行业", "申万行业", "industry"], False),
        "总市值":     (["总市值"], True),
        "总市值(亿)": (["总市值(亿)", "总市值（亿）"], False),
        "流通市值":   (["流通市值"], False),
        "市盈率TTM":  (["市盈率TTM", "市盈率", "PE_TTM", "PE"], False),
        "市盈率TTM扣非": (["市盈率TTM扣非", "扣非市盈率"], False),
        "市净率MRQ":  (["市净率MRQ", "市净率", "PB_MRQ", "PB"], False),
        "市销率TTM":  (["市销率TTM", "市销率", "PS"], False),
        "预测PEG":    (["预测PEG", "PEG"], False),
        "ROE":        (["净资产收益率ROE", "ROE", "净资产收益率"], True),
        "ROA":        (["总资产净利率ROA", "ROA"], False),
        "毛利率":     (["毛利率", "销售毛利率"], False),
        "净利率":     (["净利率", "销售净利率"], False),
        "净利润增长率":     (["净利润增长率", "净利润同比增长"], False),
        "扣非净利润增长率": (["扣非净利润增长率"], False),
        "营收增长率":       (["营收增长率", "营业收入增长率"], False),
        "净利润3年复合增长率": (["净利润3年复合增长率"], False),
        "营收3年复合增长率":  (["营收3年复合增长率"], False),
        "股东户数增长率":      (["股东户数增长率"], True),
        "户均持股数季度增长率": (["户均持股数季度增长率"], False),
        "户均持股数半年增长率": (["户均持股数半年增长率"], False),
        "近3月股东增减比例":   (["近3月股东增减比例"], False),
        "最新股东户数":        (["最新股东户数", "股东户数"], False),
        "十大股东持股比例合计": (["十大股东持股比例合计"], False),
        "十大流通股东比例合计": (["十大流通股东比例合计"], False),
        "资产负债率":   (["资产负债率", "负债率"], False),
        "每股经营现金流": (["每股经营现金流"], False),
        "每股收益":     (["每股收益", "EPS"], False),
        "最新股息率":   (["最新股息率", "股息率"], False),
        "沪深股通持股比例":  (["沪深股通持股比例"], False),
        "沪深股通净买入金额": (["沪深股通净买入金额"], False),
        "QFII持股比例":     (["QFII持股比例"], False),
        "QFII持股家数":     (["QFII持股家数"], False),
        "当日净流入额":     (["当日净流入额"], False),
        "3日主力净流入":    (["3日主力净流入"], False),
        "5日主力净流入":    (["5日主力净流入"], False),
        "当日DDX":          (["当日DDX", "DDX"], False),
        "基金持股家数":     (["基金持股家数"], False),
        "机构持股家数合计": (["机构持股家数合计"], False),
        "机构持股比例合计": (["机构持股比例合计"], False),
        "近期跑赢大盘近20日": (["近期跑赢大盘近20日"], False),
        "近期跑赢大盘近30日": (["近期跑赢大盘近30日"], False),
        "近期创历史新高近30日": (["近期创历史新高近30日"], False),
        "量比":            (["量比"], False),
        "连涨天数":        (["连涨天数"], False),
        "连跌天数":        (["连跌天数"], False),
        "今年以来涨跌幅":  (["今年以来涨跌幅"], False),
        "5日涨跌幅":       (["5日涨跌幅"], False),
        "10日涨跌幅":      (["10日涨跌幅"], False),
        "均线多头排列":    (["均线多头排列"], False),
        "MACD金叉日线":    (["MACD金叉日线"], False),
        "MACD金叉周线":    (["MACD金叉周线"], False),
        "业绩预告":        (["业绩预告"], False),
        "质押比例":        (["质押比例"], False),
        "商誉占净资产比例": (["商誉占净资产比例"], False),
        "全代码":          (["全代码", "完整代码"], False),
        "振幅":            (["振幅"], False),
        "归属净利润":      (["归属净利润"], False),
        "扣非净利润":      (["扣非净利润"], False),
        "营业总收入":      (["营业总收入"], False),
    }

    def __init__(self, columns: List[str]):
        self.actual_columns = list(columns)
        self._mapping: Dict[str, Optional[str]] = {}
        self._build()

    def _build(self):
        used = set()
        for field, (kws, _) in self.FIELD_DEFS.items():
            matched = None
            for kw in kws:
                if kw in self.actual_columns and kw not in used:
                    matched = kw
                    break
            if not matched:
                for kw in kws:
                    for col in self.actual_columns:
                        if col not in used and kw in col:
                            matched = col
                            break
                    if matched:
                        break
            self._mapping[field] = matched
            if matched:
                used.add(matched)

    def get(self, field: str) -> Optional[str]:
        return self._mapping.get(field)

    def has(self, field: str) -> bool:
        return self._mapping.get(field) is not None

    def mapping_report(self) -> List[dict]:
        result = []
        for field, (kws, required) in self.FIELD_DEFS.items():
            actual = self._mapping.get(field)
            result.append({
                "field": field,
                "actual": actual or "",
                "found": actual is not None,
                "required": required,
            })
        return result


def safe_col(df, mapper, field, default=None):
    col = mapper.get(field)
    if col is not None and col in df.columns:
        return pd.to_numeric(df[col], errors="coerce")
    return pd.Series(default, index=df.index, dtype="float64")


def _exclude_st(df, mapper):
    c = mapper.get("名称")
    if c:
        return ~df[c].astype(str).str.contains(r"ST|退市", case=False, na=False)
    return pd.Series(True, index=df.index)


# =========================================================================
# 策略注册表
# =========================================================================

STRATEGY_REGISTRY: List[dict] = [
    {
        "id": "value_growth",
        "name": "💎 价值成长型",
        "desc": "ROE高+持续成长+估值合理，寻找优质白马",
        "category": "基本面",
        "params": [
            {"key": "roe_min",       "label": "ROE 下限 (%)",     "type": "number", "default": 15, "min": 0, "max": 100, "step": 1},
            {"key": "rev_growth_min","label": "营收增速下限 (%)",  "type": "number", "default": 15, "min": -100, "max": 500, "step": 5},
            {"key": "profit_growth_min","label": "净利润增速下限 (%)", "type": "number", "default": 20, "min": -100, "max": 1000, "step": 5},
            {"key": "mv_max",        "label": "市值上限 (亿)",    "type": "number", "default": 200, "min": 10, "max": 10000, "step": 10},
            {"key": "debt_max",      "label": "负债率上限 (%)",   "type": "number", "default": 70, "min": 0, "max": 100, "step": 5},
            {"key": "exclude_st",    "label": "排除ST",           "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","ROE","毛利率","营收增长率","净利润增长率","市盈率TTM","资产负债率"],
        "sort": [("ROE", False)],
    },
    {
        "id": "chip_focus",
        "name": "🔍 筹码集中型",
        "desc": "股东户数持续减少+筹码向主力集中，博弈拉升前信号",
        "category": "筹码",
        "params": [
            {"key": "mv_max",          "label": "市值上限 (亿)",       "type": "number", "default": 100, "min": 10, "max": 5000, "step": 10},
            {"key": "roe_min",         "label": "ROE 下限 (%)",       "type": "number", "default": 15,  "min": 0, "max": 100, "step": 1},
            {"key": "holder_growth_max","label": "股东户数增长率上限 (%)", "type": "number", "default": 0, "min": -50, "max": 50, "step": 1},
            {"key": "exclude_st",      "label": "排除ST",              "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","ROE","股东户数增长率","户均持股数季度增长率","近3月股东增减比例","十大流通股东比例合计"],
        "sort": [("ROE", False)],
    },
    {
        "id": "turnaround",
        "name": "🔄 困境反转型",
        "desc": "净利润爆发式增长+营收回升，赌业绩拐点的高弹性标的",
        "category": "基本面",
        "params": [
            {"key": "profit_growth_min","label": "净利润增速下限 (%)", "type": "number", "default": 100, "min": 50, "max": 5000, "step": 50},
            {"key": "rev_growth_min",   "label": "营收增速下限 (%)",  "type": "number", "default": 20, "min": 0, "max": 500, "step": 5},
            {"key": "debt_max",         "label": "负债率上限 (%)",   "type": "number", "default": 65, "min": 0, "max": 100, "step": 5},
            {"key": "mv_max",           "label": "市值上限 (亿)",   "type": "number", "default": 300, "min": 10, "max": 10000, "step": 50},
            {"key": "exclude_st",       "label": "排除ST",          "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","ROE","净利润增长率","营收增长率","资产负债率","股东户数增长率"],
        "sort": [("净利润增长率", False)],
    },
    {
        "id": "smart_money",
        "name": "🏦 北向资金共振",
        "desc": "外资重仓+机构认可+业绩稳健，跟随聪明钱",
        "category": "资金面",
        "params": [
            {"key": "hk_pct_min",     "label": "北向持股比例下限 (%)", "type": "number", "default": 2, "min": 0, "max": 30, "step": 0.5},
            {"key": "roe_min",        "label": "ROE 下限 (%)",        "type": "number", "default": 10, "min": 0, "max": 100, "step": 1},
            {"key": "rev_growth_min", "label": "营收增速下限 (%)",    "type": "number", "default": 10, "min": -50, "max": 500, "step": 5},
            {"key": "mv_max",         "label": "市值上限 (亿)",      "type": "number", "default": 500, "min": 10, "max": 10000, "step": 50},
            {"key": "exclude_st",     "label": "排除ST",             "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","ROE","沪深股通持股比例","QFII持股比例","营收增长率","机构持股家数合计","基金持股家数"],
        "sort": [("沪深股通持股比例", False)],
    },
    {
        "id": "high_dividend",
        "name": "💰 高股息型",
        "desc": "股息率高+盈利稳定+低负债，适合稳健配置和防御",
        "category": "基本面",
        "params": [
            {"key": "div_min",    "label": "股息率下限 (%)",   "type": "number", "default": 3, "min": 0, "max": 20, "step": 0.5},
            {"key": "roe_min",    "label": "ROE 下限 (%)",     "type": "number", "default": 8, "min": 0, "max": 100, "step": 1},
            {"key": "debt_max",   "label": "负债率上限 (%)",   "type": "number", "default": 60, "min": 0, "max": 100, "step": 5},
            {"key": "pe_max",     "label": "市盈率上限",       "type": "number", "default": 25, "min": 1, "max": 200, "step": 5},
            {"key": "exclude_st", "label": "排除ST",           "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","最新股息率","ROE","市盈率TTM","资产负债率","净利率"],
        "sort": [("最新股息率", False)],
    },
    {
        "id": "momentum",
        "name": "🚀 动量突破型",
        "desc": "近期跑赢大盘+放量上攻+均线多头，捕捉趋势启动",
        "category": "技术面",
        "params": [
            {"key": "mv_max",        "label": "市值上限 (亿)",       "type": "number", "default": 500, "min": 10, "max": 10000, "step": 50},
            {"key": "roe_min",        "label": "ROE 下限 (%)",       "type": "number", "default": 5, "min": -50, "max": 100, "step": 1},
            {"key": "outperform_20d", "label": "要求近20日跑赢大盘",  "type": "bool",   "default": True},
            {"key": "volume_ratio_min","label": "量比下限",           "type": "number", "default": 1.0, "min": 0, "max": 10, "step": 0.1},
            {"key": "exclude_st",     "label": "排除ST",             "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","ROE","5日涨跌幅","10日涨跌幅","量比","均线多头排列","MACD金叉周线"],
        "sort": [("10日涨跌幅", False)],
    },
    {
        "id": "low_valuation",
        "name": "📉 低估值型",
        "desc": "PE/PB处于低位+业绩稳健，寻找被市场错杀的标的",
        "category": "估值",
        "params": [
            {"key": "pe_max",     "label": "市盈率上限",     "type": "number", "default": 15, "min": 1, "max": 100, "step": 1},
            {"key": "pb_max",     "label": "市净率上限",     "type": "number", "default": 2,  "min": 0.1, "max": 20, "step": 0.1},
            {"key": "roe_min",    "label": "ROE 下限 (%)",   "type": "number", "default": 8,  "min": 0, "max": 100, "step": 1},
            {"key": "mv_max",     "label": "市值上限 (亿)",  "type": "number", "default": 500, "min": 10, "max": 10000, "step": 50},
            {"key": "exclude_st", "label": "排除ST",         "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","市盈率TTM","市净率MRQ","ROE","净利率","最新股息率","资产负债率"],
        "sort": [("市盈率TTM", True)],
    },
    {
        "id": "small_cap_growth",
        "name": "🌱 小盘成长型",
        "desc": "市值小+高速成长+筹码稳定，寻找未来黑马",
        "category": "成长",
        "params": [
            {"key": "mv_max",           "label": "市值上限 (亿)",         "type": "number", "default": 80, "min": 5, "max": 500, "step": 5},
            {"key": "rev_growth_min",    "label": "营收增速下限 (%)",      "type": "number", "default": 25, "min": 0, "max": 500, "step": 5},
            {"key": "profit_growth_min", "label": "净利润增速下限 (%)",    "type": "number", "default": 30, "min": 0, "max": 1000, "step": 10},
            {"key": "rev_compound_min",  "label": "营收3年复合增长率下限 (%)", "type": "number", "default": 15, "min": -50, "max": 200, "step": 5},
            {"key": "exclude_st",        "label": "排除ST",               "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","ROE","营收增长率","净利润增长率","营收3年复合增长率","股东户数增长率","市盈率TTM"],
        "sort": [("净利润增长率", False)],
    },
    {
        "id": "institution_fav",
        "name": "🏛️ 机构抱团型",
        "desc": "基金/机构重仓+业绩稳增+QFII加持，跟随主流机构配置",
        "category": "资金面",
        "params": [
            {"key": "fund_count_min",  "label": "基金持股家数下限",       "type": "number", "default": 20, "min": 1, "max": 500, "step": 5},
            {"key": "inst_pct_min",    "label": "机构持股比例下限 (%)",   "type": "number", "default": 10, "min": 0, "max": 90, "step": 5},
            {"key": "roe_min",         "label": "ROE 下限 (%)",          "type": "number", "default": 10, "min": 0, "max": 100, "step": 1},
            {"key": "mv_max",          "label": "市值上限 (亿)",         "type": "number", "default": 500, "min": 10, "max": 10000, "step": 50},
            {"key": "exclude_st",      "label": "排除ST",                "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","ROE","基金持股家数","机构持股比例合计","沪深股通持股比例","净利润增长率","市盈率TTM"],
        "sort": [("基金持股家数", False)],
    },
    {
        "id": "chip_plus_momentum",
        "name": "⚡ 筹码集中+动量确认",
        "desc": "股东减少+近期跑赢大盘+资金净流入，兼顾安全与时机",
        "category": "综合",
        "params": [
            {"key": "mv_max",            "label": "市值上限 (亿)",         "type": "number", "default": 150, "min": 10, "max": 5000, "step": 10},
            {"key": "roe_min",            "label": "ROE 下限 (%)",         "type": "number", "default": 10, "min": 0, "max": 100, "step": 1},
            {"key": "holder_growth_max",  "label": "股东户数增长率上限 (%)", "type": "number", "default": -3, "min": -50, "max": 10, "step": 1},
            {"key": "outperform_20d",     "label": "要求近20日跑赢大盘",    "type": "bool",   "default": True},
            {"key": "net_inflow_positive","label": "要求5日主力净流入>0",   "type": "bool",   "default": False},
            {"key": "exclude_st",         "label": "排除ST",               "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","ROE","股东户数增长率","5日主力净流入","近期跑赢大盘近20日","5日涨跌幅","量比"],
        "sort": [("股东户数增长率", True)],
    },
    {
        "id": "multi_factor",
        "name": "⭐ 综合多因子打分",
        "desc": "五维度加权评分 (盈利25%+成长25%+筹码20%+资金15%+估值15%)",
        "category": "综合",
        "params": [
            {"key": "mv_max",     "label": "市值上限 (亿)",    "type": "number", "default": 300, "min": 10, "max": 10000, "step": 50},
            {"key": "roe_min",    "label": "ROE 下限 (%)",     "type": "number", "default": 10, "min": -10, "max": 100, "step": 1},
            {"key": "w_profit",   "label": "盈利权重 (%)",     "type": "number", "default": 25, "min": 0, "max": 100, "step": 5},
            {"key": "w_growth",   "label": "成长权重 (%)",     "type": "number", "default": 25, "min": 0, "max": 100, "step": 5},
            {"key": "w_chip",     "label": "筹码权重 (%)",     "type": "number", "default": 20, "min": 0, "max": 100, "step": 5},
            {"key": "w_fund",     "label": "资金权重 (%)",     "type": "number", "default": 15, "min": 0, "max": 100, "step": 5},
            {"key": "w_val",      "label": "估值权重 (%)",     "type": "number", "default": 15, "min": 0, "max": 100, "step": 5},
            {"key": "exclude_st", "label": "排除ST",           "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","综合评分","ROE","净利润增长率","股东户数增长率","沪深股通持股比例","市盈率TTM"],
        "sort": [],
    },
    {
        "id": "custom",
        "name": "🔧 自定义组合",
        "desc": "自由调整各项筛选条件，打造专属选股策略",
        "category": "自定义",
        "params": [
            {"key": "mv_min",             "label": "市值下限 (亿)",         "type": "number", "default": 0, "min": 0, "max": 10000, "step": 5},
            {"key": "mv_max",             "label": "市值上限 (亿)",         "type": "number", "default": 10000, "min": 10, "max": 100000, "step": 100},
            {"key": "roe_min",            "label": "ROE 下限 (%)",         "type": "number", "default": 0, "min": -100, "max": 200, "step": 1},
            {"key": "roe_max",            "label": "ROE 上限 (%)",         "type": "number", "default": 200, "min": 0, "max": 500, "step": 5},
            {"key": "pe_min",             "label": "市盈率下限",            "type": "number", "default": 0, "min": -500, "max": 500, "step": 1},
            {"key": "pe_max",             "label": "市盈率上限",            "type": "number", "default": 9999, "min": 0, "max": 9999, "step": 10},
            {"key": "profit_growth_min",  "label": "净利润增速下限 (%)",    "type": "number", "default": -9999, "min": -9999, "max": 9999, "step": 10},
            {"key": "rev_growth_min",     "label": "营收增速下限 (%)",     "type": "number", "default": -9999, "min": -9999, "max": 9999, "step": 10},
            {"key": "holder_growth_max",  "label": "股东户数增长率上限 (%)", "type": "number", "default": 9999, "min": -50, "max": 9999, "step": 1},
            {"key": "debt_max",           "label": "负债率上限 (%)",       "type": "number", "default": 100, "min": 0, "max": 100, "step": 5},
            {"key": "div_min",            "label": "股息率下限 (%)",       "type": "number", "default": 0, "min": 0, "max": 20, "step": 0.5},
            {"key": "hk_pct_min",         "label": "北向持股比例下限 (%)", "type": "number", "default": 0, "min": 0, "max": 30, "step": 0.5},
            {"key": "exclude_st",         "label": "排除ST",              "type": "bool",   "default": True},
        ],
        "display": ["代码","名称","最新价","总市值(亿)","ROE","市盈率TTM","净利润增长率","营收增长率","股东户数增长率","最新股息率","沪深股通持股比例","资产负债率"],
        "sort": [("ROE", False)],
    },
]


# =========================================================================
# 策略执行引擎
# =========================================================================

def _apply_filter(df, mapper, params, strategy_id):
    """根据策略 ID 和参数执行筛选。"""
    cond = pd.Series(True, index=df.index)

    if params.get("exclude_st", True):
        cond &= _exclude_st(df, mapper)

    sid = strategy_id

    if sid == "value_growth":
        cond &= safe_col(df, mapper, "总市值(亿)") < params.get("mv_max", 200)
        cond &= safe_col(df, mapper, "ROE") > params.get("roe_min", 15)
        cond &= safe_col(df, mapper, "营收增长率") > params.get("rev_growth_min", 15)
        cond &= safe_col(df, mapper, "净利润增长率") > params.get("profit_growth_min", 20)
        cond &= safe_col(df, mapper, "资产负债率", default=0) < params.get("debt_max", 70)

    elif sid == "chip_focus":
        cond &= safe_col(df, mapper, "总市值(亿)") < params.get("mv_max", 100)
        cond &= safe_col(df, mapper, "ROE") > params.get("roe_min", 15)
        cond &= safe_col(df, mapper, "股东户数增长率") < params.get("holder_growth_max", 0)

    elif sid == "turnaround":
        cond &= safe_col(df, mapper, "总市值(亿)") < params.get("mv_max", 300)
        cond &= safe_col(df, mapper, "净利润增长率") > params.get("profit_growth_min", 100)
        cond &= safe_col(df, mapper, "营收增长率") > params.get("rev_growth_min", 20)
        cond &= safe_col(df, mapper, "资产负债率", default=0) < params.get("debt_max", 65)

    elif sid == "smart_money":
        cond &= safe_col(df, mapper, "总市值(亿)") < params.get("mv_max", 500)
        cond &= safe_col(df, mapper, "ROE") > params.get("roe_min", 10)
        cond &= safe_col(df, mapper, "沪深股通持股比例") > params.get("hk_pct_min", 2)
        if mapper.has("营收增长率"):
            cond &= safe_col(df, mapper, "营收增长率") > params.get("rev_growth_min", 10)

    elif sid == "high_dividend":
        cond &= safe_col(df, mapper, "最新股息率") > params.get("div_min", 3)
        cond &= safe_col(df, mapper, "ROE") > params.get("roe_min", 8)
        cond &= safe_col(df, mapper, "资产负债率", default=0) < params.get("debt_max", 60)
        pe = safe_col(df, mapper, "市盈率TTM")
        pe_max = params.get("pe_max", 25)
        cond &= (pe > 0) & (pe < pe_max)

    elif sid == "momentum":
        cond &= safe_col(df, mapper, "总市值(亿)") < params.get("mv_max", 500)
        cond &= safe_col(df, mapper, "ROE") > params.get("roe_min", 5)
        if params.get("outperform_20d", True) and mapper.has("近期跑赢大盘近20日"):
            cond &= safe_col(df, mapper, "近期跑赢大盘近20日") == 1
        if mapper.has("量比"):
            cond &= safe_col(df, mapper, "量比") >= params.get("volume_ratio_min", 1.0)

    elif sid == "low_valuation":
        pe = safe_col(df, mapper, "市盈率TTM")
        cond &= (pe > 0) & (pe <= params.get("pe_max", 15))
        if mapper.has("市净率MRQ"):
            pb = safe_col(df, mapper, "市净率MRQ")
            cond &= (pb > 0) & (pb <= params.get("pb_max", 2))
        cond &= safe_col(df, mapper, "ROE") > params.get("roe_min", 8)
        cond &= safe_col(df, mapper, "总市值(亿)") < params.get("mv_max", 500)

    elif sid == "small_cap_growth":
        cond &= safe_col(df, mapper, "总市值(亿)") < params.get("mv_max", 80)
        cond &= safe_col(df, mapper, "营收增长率") > params.get("rev_growth_min", 25)
        cond &= safe_col(df, mapper, "净利润增长率") > params.get("profit_growth_min", 30)
        if mapper.has("营收3年复合增长率"):
            cond &= safe_col(df, mapper, "营收3年复合增长率") > params.get("rev_compound_min", 15)

    elif sid == "institution_fav":
        cond &= safe_col(df, mapper, "总市值(亿)") < params.get("mv_max", 500)
        cond &= safe_col(df, mapper, "ROE") > params.get("roe_min", 10)
        if mapper.has("基金持股家数"):
            cond &= safe_col(df, mapper, "基金持股家数") >= params.get("fund_count_min", 20)
        if mapper.has("机构持股比例合计"):
            cond &= safe_col(df, mapper, "机构持股比例合计") >= params.get("inst_pct_min", 10)

    elif sid == "chip_plus_momentum":
        cond &= safe_col(df, mapper, "总市值(亿)") < params.get("mv_max", 150)
        cond &= safe_col(df, mapper, "ROE") > params.get("roe_min", 10)
        cond &= safe_col(df, mapper, "股东户数增长率") < params.get("holder_growth_max", -3)
        if params.get("outperform_20d", True) and mapper.has("近期跑赢大盘近20日"):
            cond &= safe_col(df, mapper, "近期跑赢大盘近20日") == 1
        if params.get("net_inflow_positive", False) and mapper.has("5日主力净流入"):
            cond &= safe_col(df, mapper, "5日主力净流入") > 0

    elif sid == "multi_factor":
        cond &= safe_col(df, mapper, "总市值(亿)") < params.get("mv_max", 300)
        cond &= safe_col(df, mapper, "ROE") > params.get("roe_min", 10)

    elif sid == "custom":
        cond &= safe_col(df, mapper, "总市值(亿)") >= params.get("mv_min", 0)
        cond &= safe_col(df, mapper, "总市值(亿)") <= params.get("mv_max", 10000)
        roe = safe_col(df, mapper, "ROE")
        cond &= roe >= params.get("roe_min", 0)
        cond &= roe <= params.get("roe_max", 200)
        pe = safe_col(df, mapper, "市盈率TTM")
        pe_min_val = params.get("pe_min", 0)
        pe_max_val = params.get("pe_max", 9999)
        if pe_max_val < 9999:
            cond &= (pe > pe_min_val) & (pe < pe_max_val)
        pg = params.get("profit_growth_min", -9999)
        if pg > -9999 and mapper.has("净利润增长率"):
            cond &= safe_col(df, mapper, "净利润增长率") > pg
        rg = params.get("rev_growth_min", -9999)
        if rg > -9999 and mapper.has("营收增长率"):
            cond &= safe_col(df, mapper, "营收增长率") > rg
        hg = params.get("holder_growth_max", 9999)
        if hg < 9999:
            cond &= safe_col(df, mapper, "股东户数增长率") < hg
        cond &= safe_col(df, mapper, "资产负债率", default=0) <= params.get("debt_max", 100)
        dv = params.get("div_min", 0)
        if dv > 0 and mapper.has("最新股息率"):
            cond &= safe_col(df, mapper, "最新股息率") >= dv
        hk = params.get("hk_pct_min", 0)
        if hk > 0 and mapper.has("沪深股通持股比例"):
            cond &= safe_col(df, mapper, "沪深股通持股比例") >= hk

    return cond


def _normalize(s, higher_is_better=True, clip_low=None, clip_high=None):
    s = s.copy().astype(float)
    if clip_low is not None: s = s.clip(lower=clip_low)
    if clip_high is not None: s = s.clip(upper=clip_high)
    mn, mx = s.min(), s.max()
    if mx == mn:
        return pd.Series(50.0, index=s.index)
    n = (s - mn) / (mx - mn) * 100
    if not higher_is_better:
        n = 100 - n
    return n.fillna(0)


def compute_score(df, mapper, params):
    w_profit = params.get("w_profit", 25) / 100
    w_growth = params.get("w_growth", 25) / 100
    w_chip   = params.get("w_chip", 20) / 100
    w_fund   = params.get("w_fund", 15) / 100
    w_val    = params.get("w_val", 15) / 100
    total_w = w_profit + w_growth + w_chip + w_fund + w_val
    if total_w > 0:
        w_profit /= total_w; w_growth /= total_w; w_chip /= total_w
        w_fund /= total_w; w_val /= total_w

    scores = pd.Series(0.0, index=df.index)

    def _avg(parts):
        if not parts: return pd.Series(0.0, index=df.index)
        return sum(parts) / len(parts)

    # Profit
    ps = []
    if mapper.has("ROE"): ps.append(_normalize(safe_col(df, mapper, "ROE"), clip_low=-50, clip_high=80))
    if mapper.has("毛利率"): ps.append(_normalize(safe_col(df, mapper, "毛利率"), clip_low=0, clip_high=90))
    if mapper.has("净利率"): ps.append(_normalize(safe_col(df, mapper, "净利率"), clip_low=-20, clip_high=50))
    scores += _avg(ps) * w_profit

    # Growth
    gs = []
    if mapper.has("净利润增长率"): gs.append(_normalize(safe_col(df, mapper, "净利润增长率"), clip_low=-100, clip_high=500))
    if mapper.has("营收增长率"): gs.append(_normalize(safe_col(df, mapper, "营收增长率"), clip_low=-50, clip_high=300))
    if mapper.has("净利润3年复合增长率"): gs.append(_normalize(safe_col(df, mapper, "净利润3年复合增长率"), clip_low=-100, clip_high=200))
    scores += _avg(gs) * w_growth

    # Chip
    cs = []
    if mapper.has("股东户数增长率"): cs.append(_normalize(safe_col(df, mapper, "股东户数增长率"), higher_is_better=False, clip_low=-50, clip_high=50))
    if mapper.has("户均持股数季度增长率"): cs.append(_normalize(safe_col(df, mapper, "户均持股数季度增长率"), clip_low=-50, clip_high=100))
    if mapper.has("十大流通股东比例合计"): cs.append(_normalize(safe_col(df, mapper, "十大流通股东比例合计"), clip_low=0, clip_high=100))
    scores += _avg(cs) * w_chip

    # Fund
    fs = []
    if mapper.has("沪深股通持股比例"): fs.append(_normalize(safe_col(df, mapper, "沪深股通持股比例"), clip_low=0, clip_high=30))
    if mapper.has("5日主力净流入"): fs.append(_normalize(safe_col(df, mapper, "5日主力净流入")))
    if mapper.has("机构持股比例合计"): fs.append(_normalize(safe_col(df, mapper, "机构持股比例合计"), clip_low=0, clip_high=90))
    scores += _avg(fs) * w_fund

    # Valuation
    vs = []
    if mapper.has("市盈率TTM"):
        pe = safe_col(df, mapper, "市盈率TTM")
        vs.append(_normalize(pe.where(pe > 0), higher_is_better=False, clip_low=0, clip_high=200))
    if mapper.has("预测PEG"):
        peg = safe_col(df, mapper, "预测PEG")
        vs.append(_normalize(peg.where((peg > 0) & (peg < 10)), higher_is_better=False, clip_low=0, clip_high=5))
    scores += _avg(vs) * w_val

    return scores.round(2)


def run_screen(session_id: str, strategy_id: str, params: dict, top_n: int = 50):
    cache = DATA_CACHE.get(session_id)
    if not cache:
        return {"ok": False, "error": "请先上传数据文件"}

    df = cache["df"]
    mapper = cache["mapper"]

    # find strategy meta
    strat_meta = None
    for s in STRATEGY_REGISTRY:
        if s["id"] == strategy_id:
            strat_meta = s
            break
    if not strat_meta:
        return {"ok": False, "error": f"未知策略: {strategy_id}"}

    # apply filter
    mask = _apply_filter(df, mapper, params, strategy_id)
    filtered = df[mask].copy()

    # multi-factor scoring
    if strategy_id == "multi_factor":
        filtered["综合评分"] = compute_score(filtered, mapper, params)
        filtered = filtered.sort_values("综合评分", ascending=False)
    else:
        for sort_field, ascending in reversed(strat_meta.get("sort", [])):
            col = mapper.get(sort_field)
            if col and col in filtered.columns:
                filtered = filtered.sort_values(col, ascending=ascending, na_position="last")

    # build display columns
    display_fields = strat_meta.get("display", [])
    cols_out = []
    col_labels = []
    for f in display_fields:
        col = mapper.get(f)
        if col and col in filtered.columns:
            cols_out.append(col)
            col_labels.append(f)
        elif f in filtered.columns:
            cols_out.append(f)
            col_labels.append(f)

    result_df = filtered[cols_out].head(top_n) if cols_out else filtered.head(top_n)

    # Convert to JSON-friendly format
    records = []
    code_col = mapper.get("代码")
    full_code_col = mapper.get("全代码")
    for _, row in result_df.iterrows():
        r = {}
        for col, label in zip(cols_out, col_labels):
            val = row[col]
            if pd.isna(val):
                r[label] = None
            elif isinstance(val, (np.integer,)):
                r[label] = int(val)
            elif isinstance(val, (np.floating, float)):
                r[label] = round(float(val), 2)
            else:
                r[label] = str(val)
        # 附加全代码用于构造链接
        if code_col and code_col in row.index:
            code_val = str(row[code_col]).strip()
            fc_val = str(row[full_code_col]).strip() if (full_code_col and full_code_col in row.index and pd.notna(row[full_code_col])) else None
            r["_full_code"] = _infer_full_code(code_val, fc_val)
        records.append(r)

    return {
        "ok": True,
        "total": len(df),
        "filtered": int(mask.sum()),
        "showing": len(records),
        "columns": col_labels,
        "data": records,
        "strategy": strat_meta["name"],
    }


# =========================================================================
# Flask 路由
# =========================================================================

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return jsonify({"ok": False, "error": "未找到文件"}), 400

    f = request.files["file"]
    if not f.filename:
        return jsonify({"ok": False, "error": "文件名为空"}), 400

    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in (".xlsx", ".xls", ".csv"):
        return jsonify({"ok": False, "error": "仅支持 .xlsx / .xls / .csv 文件"}), 400

    session_id = str(uuid.uuid4())[:8]
    filepath = os.path.join(UPLOAD_DIR, f"{session_id}_{f.filename}")
    f.save(filepath)

    try:
        if ext == ".csv":
            cols_df = pd.read_csv(filepath, nrows=0)
            dtypes = {c: str for c in cols_df.columns if "代码" in c or c.lower() in ["code", "symbol"]}
            df = pd.read_csv(filepath, dtype=dtypes)
        else:
            cols_df = pd.read_excel(filepath, nrows=0)
            dtypes = {c: str for c in cols_df.columns if "代码" in c or c.lower() in ["code", "symbol"]}
            df = pd.read_excel(filepath, dtype=dtypes)
    except Exception as e:
        return jsonify({"ok": False, "error": f"文件读取失败: {e}"}), 400

    mapper = ColumnMapper(df.columns.tolist())

    # auto-derive 总市值(亿) if needed
    if not mapper.has("总市值(亿)") and mapper.has("总市值"):
        raw_col = mapper.get("总市值")
        max_val = pd.to_numeric(df[raw_col], errors="coerce").max()
        if max_val and max_val > 10000:
            df["总市值(亿)_calc"] = pd.to_numeric(df[raw_col], errors="coerce") / 1e8
            mapper._mapping["总市值(亿)"] = "总市值(亿)_calc"
        else:
            mapper._mapping["总市值(亿)"] = raw_col

    DATA_CACHE[session_id] = {
        "df": df,
        "mapper": mapper,
        "filename": f.filename,
        "upload_time": datetime.now().isoformat(),
    }

    return jsonify({
        "ok": True,
        "session_id": session_id,
        "filename": f.filename,
        "rows": len(df),
        "cols": len(df.columns),
        "mapping": mapper.mapping_report(),
    })


@app.route("/api/strategies")
def strategies():
    return jsonify({"ok": True, "strategies": STRATEGY_REGISTRY})


@app.route("/api/screen", methods=["POST"])
def screen():
    data = request.get_json()
    if not data:
        return jsonify({"ok": False, "error": "请求体为空"})

    session_id = data.get("session_id", "")
    strategy_id = data.get("strategy_id", "chip_focus")
    params = data.get("params", {})
    top_n = data.get("top_n", 50)

    result = run_screen(session_id, strategy_id, params, top_n=top_n)
    return jsonify(result)


@app.route("/api/export", methods=["POST"])
def export():
    data = request.get_json()
    if not data:
        return jsonify({"ok": False, "error": "请求体为空"})

    session_id = data.get("session_id", "")
    strategy_id = data.get("strategy_id", "")
    params = data.get("params", {})
    top_n = data.get("top_n", 200)

    result = run_screen(session_id, strategy_id, params, top_n=top_n)
    if not result.get("ok"):
        return jsonify(result)

    export_df = pd.DataFrame(result["data"])
    buf = io.BytesIO()
    export_df.to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)

    filename = f"screener_{strategy_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return send_file(buf, download_name=filename, as_attachment=True,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# =========================================================================
# 字段分组定义（用于详情弹窗）
# =========================================================================
FIELD_GROUPS = [
    ("📊 基本信息", ["代码", "名称", "全代码", "最新价", "涨跌幅", "行业", "总市值", "总市值(亿)", "流通市值", "振幅"]),
    ("📈 估值指标", ["市盈率TTM", "市盈率TTM扣非", "市净率MRQ", "市销率TTM", "预测PEG"]),
    ("💰 盈利质量", ["ROE", "ROA", "毛利率", "净利率", "每股收益", "每股经营现金流", "归属净利润", "扣非净利润", "营业总收入"]),
    ("🌱 成长性", ["净利润增长率", "扣非净利润增长率", "营收增长率", "净利润3年复合增长率", "营收3年复合增长率"]),
    ("🔍 筹码/股东", ["股东户数增长率", "户均持股数季度增长率", "户均持股数半年增长率", "近3月股东增减比例",
                    "最新股东户数", "十大股东持股比例合计", "十大流通股东比例合计"]),
    ("🏦 资金面", ["沪深股通持股比例", "沪深股通净买入金额", "QFII持股比例", "QFII持股家数",
                  "当日净流入额", "3日主力净流入", "5日主力净流入", "当日DDX",
                  "基金持股家数", "机构持股家数合计", "机构持股比例合计"]),
    ("📉 技术面", ["量比", "连涨天数", "连跌天数", "今年以来涨跌幅", "5日涨跌幅", "10日涨跌幅",
                  "均线多头排列", "MACD金叉日线", "MACD金叉周线",
                  "近期跑赢大盘近20日", "近期跑赢大盘近30日", "近期创历史新高近30日"]),
    ("📋 其他", ["最新股息率", "资产负债率", "业绩预告", "质押比例", "商誉占净资产比例"]),
]


def _infer_full_code(code_str: str, full_code_str: Optional[str] = None) -> str:
    """根据股票代码推断东方财富全代码。"""
    if full_code_str and isinstance(full_code_str, str) and len(full_code_str) > 2:
        # 已有全代码，直接使用
        fc = full_code_str.strip().upper()
        # 标准化格式：SZ300750 或 300750.SZ => SZ300750
        if "." in fc:
            parts = fc.split(".")
            if parts[1] in ("SZ", "SH", "BJ"):
                return parts[1] + parts[0]
            elif parts[0] in ("SZ", "SH", "BJ"):
                return parts[0] + parts[1]
        if fc[:2] in ("SZ", "SH", "BJ"):
            return fc
        if fc[-2:] in ("SZ", "SH", "BJ"):
            return fc[-2:] + fc[:-2]

    # 从代码推断
    code = str(code_str).strip().lstrip("'").zfill(6)
    if code.startswith("6"):
        return "SH" + code
    elif code.startswith("0") or code.startswith("3"):
        return "SZ" + code
    elif code.startswith("4") or code.startswith("8"):
        return "BJ" + code
    return "SZ" + code  # 默认深圳


@app.route("/api/stock_detail", methods=["POST"])
def stock_detail():
    """返回单只股票的完整信息（用于弹窗展示）。"""
    data = request.get_json()
    if not data:
        return jsonify({"ok": False, "error": "请求体为空"})

    session_id = data.get("session_id", "")
    stock_code = data.get("code", "")

    cache = DATA_CACHE.get(session_id)
    if not cache:
        return jsonify({"ok": False, "error": "会话已过期，请重新上传文件"})

    df = cache["df"]
    mapper = cache["mapper"]

    # 找到代码列
    code_col = mapper.get("代码")
    if not code_col:
        return jsonify({"ok": False, "error": "未找到代码列"})

    # 查找该股票
    mask = df[code_col].astype(str).str.strip() == str(stock_code).strip()
    if mask.sum() == 0:
        # 再尝试去掉前导引号
        clean_code = str(stock_code).strip().lstrip("'")
        mask = df[code_col].astype(str).str.strip().str.lstrip("'") == clean_code
    if mask.sum() == 0:
        return jsonify({"ok": False, "error": f"未找到股票: {stock_code}"})

    row = df[mask].iloc[0]

    # 按分组收集字段
    groups = []
    used_cols = set()
    for group_name, fields in FIELD_GROUPS:
        items = []
        for field in fields:
            col = mapper.get(field)
            if col and col in df.columns:
                val = row[col]
                if pd.isna(val):
                    display = "-"
                elif isinstance(val, (np.integer,)):
                    display = str(int(val))
                elif isinstance(val, (np.floating, float)):
                    display = str(round(float(val), 4))
                else:
                    display = str(val)
                items.append({"field": field, "value": display})
                used_cols.add(col)
        if items:
            groups.append({"name": group_name, "items": items})

    # 收集未分组的字段
    extra_items = []
    for col in df.columns:
        if col not in used_cols:
            val = row[col]
            if pd.isna(val):
                display = "-"
            elif isinstance(val, (np.integer,)):
                display = str(int(val))
            elif isinstance(val, (np.floating, float)):
                display = str(round(float(val), 4))
            else:
                display = str(val)
            extra_items.append({"field": col, "value": display})
    if extra_items:
        groups.append({"name": "📌 其他字段", "items": extra_items})

    # 股票名称
    name_col = mapper.get("名称")
    stock_name = str(row[name_col]) if name_col and name_col in df.columns else stock_code

    return jsonify({
        "ok": True,
        "code": stock_code,
        "name": stock_name,
        "groups": groups,
    })


if __name__ == "__main__":
    print("\n" + "="*55)
    print("  📈 股票筛选工具 Web 版")
    print("  🌐 请在浏览器中打开: http://localhost:5678")
    print("="*55 + "\n")
    app.run(host="0.0.0.0", port=5678, debug=True)
