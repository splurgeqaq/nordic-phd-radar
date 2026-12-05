# Nordic PhD Radar · 北欧四国理工科博士岗位雷达

面向北欧四国（**瑞典、芬兰、丹麦、挪威**）理工科带薪博士岗位的自动化采集、结构化解析与筛选网页工具。

本项目采用 **零服务器（Zero-Server）架构**：
- **GitHub Actions** 每天定时免费运行采集脚本，自动抓取各高校最新岗位并更新 `docs/data/positions.json`。
- **GitHub Pages** 免费托管 `docs/` 静态网页，无需租用云服务器即可 24 小时在手机/电脑上访问。
- 同时也支持在**本地一键运行**。

---

## Phase 1 MVP 已实现功能

1. **北欧四国 12 所核心理工高校实时采集（按招聘系统复用适配器，零外部 Python 依赖）**
   - 🇸🇪 **瑞典（5 所）**：KTH、Chalmers（查尔姆斯理工）、Uppsala（乌普萨拉）、Lund（隆德）、Linköping（林雪平 LiU）
   - 🇫🇮 **芬兰（3 所）**：Aalto（阿尔托）、University of Helsinki（赫尔辛基）、University of Oulu（奥卢）
   - 🇩🇰 **丹麦（2 所）**：DTU（丹麦理工）、Aarhus University（奥胡斯）
   - 🇳🇴 **挪威（2 所）**：NTNU（挪威科技）、University of Oslo（奥斯陆 UiO）
2. **聚焦方向一（AI Systems / AI Infra / Edge AI & 软硬件协同）**
   - 自动计算每个岗位的方向一匹配度评分（0–100）并提取命中的技术关键词；
   - 网页默认优先展示方向一匹配岗位，也可一键取消勾选查看全部已采集理工科 PhD。
3. **个人硬门槛自动预警（适配 4+1 港硕 & 带薪雇员诉求）**
   - 自动标注 **带薪雇员合同** vs 需核实合同性质，附北欧四国薪资标准参考；
   - 自动扫描原文是否硬性提及 **120 ECTS / 2-year Master's / 30 ECTS thesis** 并弹出预警；
   - 自动提取英语要求与是否提及 Research Proposal。
4. **轻量申请追踪与导出**
   - 支持收藏（★）、申请状态流转（待评估 / 准备材料中 / 已套磁 / 已投递）与个人备注（保存在浏览器 `localStorage`）；
   - 支持一键导出已收藏/追踪岗位为 CSV 表格。
5. **可选 AI Agent 深度解析（`scripts/enrich_llm.py`）**
   - 在 GitHub Repo Secrets 中配置 `LLM_API_KEY`（兼容 OpenAI / Gemini / DeepSeek 等 OpenAI 协议接口），即可在每次采集后自动生成中文摘要、匹配切入点与风险提示。

---

## 目录结构

```text
nordic-phd-radar/
├── .github/workflows/
│   ├── update-jobs.yml       # 每日定时抓取 + 自动提交数据
│   └── pages.yml             # 自动部署 docs/ 到 GitHub Pages
├── scripts/
│   ├── config.py             # 个人画像、方向一关键词库、北欧薪资参考
│   ├── collect.py            # 四国高校实时采集与结构化提取脚本（纯 Python 标准库）
│   └── enrich_llm.py         # 可选 AI Agent 深度分析脚本
└── docs/
    ├── index.html            # 网页入口
    ├── styles.css            # 北欧极简风格样式
    ├── app.js                # 筛选、排序、详情抽屉、本地收藏与 CSV 导出
    └── data/positions.json   # 自动采集生成的结构化岗位数据
```

---

## 如何在本地运行

```bash
# 1. 拉取最新北欧博士岗位数据（仅需 Python 3.10+，无需 pip install）
python3 scripts/collect.py

# 2. 启动本地静态服务预览网页
python3 -m http.server 8000 --directory docs
# 然后在浏览器打开 http://localhost:8000
```

## 如何在 GitHub 开启免费 24 小时云端部署

1. 打开本仓库的 **Settings → Pages**，将 **Source** 选择为 **GitHub Actions**。
2. 打开 **Actions** 标签页，可手动点击 **Daily Nordic PhD Collector → Run workflow** 立即触发一次采集，之后每天 UTC 06:00 会自动更新。
3. （可选）如需开启 AI Agent 中文深度解析，在 **Settings → Secrets and variables → Actions** 中添加：
   - `LLM_API_KEY`
   - `LLM_BASE_URL`（可选，默认 `https://api.openai.com/v1`）
   - `LLM_MODEL`（可选，默认 `gpt-4o-mini`）

---

## 后续扩展规划（Phase 2 / 3）

- [ ] 扩展方向二（AI × 医疗健康）、方向三（AI-Native 6G / CPS）、方向四（LLM4SE / HCI）多赛道切换
- [ ] 增补更多高校与聚合源（Tampere、Turku、Oulu、Chalmers、Uppsala、KU、UiO、EURAXESS）
- [ ] 定时邮件 / Telegram / 飞书高匹配岗位与 DDL 倒计时推送
- [ ] 导师背景一键调研 Agent（Google Scholar / research.fi 经费与近期论文速查）
