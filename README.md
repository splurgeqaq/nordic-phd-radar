# Nordic PhD Radar · 北欧四国理工科博士岗位雷达

面向北欧四国（**瑞典、芬兰、丹麦、挪威**）理工科带薪博士岗位的自动化采集、**Gemini 语义分类**与筛选网页工具。

在线访问：**https://splurgeqaq.github.io/nordic-phd-radar/**

本项目采用 **零服务器（Zero-Server）架构**：
- **GitHub Actions** 每天定时免费运行采集脚本，自动抓取 12 所北欧高校最新岗位，并通过 **Gemini API 增量语义分类**更新 `docs/data/positions.json` 与 `data/ai_cache.json`。
- **GitHub Pages**（`build` → `deploy` 两段式流水线）免费托管 `docs/` 静态网页，无需租用云服务器即可 24 小时在手机/电脑上访问。
- 同时也支持在**本地一键运行**，纯 Python 标准库实现，零外部依赖。

---

## 核心功能

### 1. 北欧四国 12 所核心理工高校实时采集（通用 ATS 适配器架构）
按北欧高校主流招聘系统抽象为可复用的适配器（[scripts/collect.py](scripts/collect.py)），新增同类高校只需在注册表中加一行配置：

| 国家 | 已接入高校 | 底层招聘系统适配器 |
| :--- | :--- | :--- |
| 🇸🇪 瑞典（5 所） | **KTH**、**Uppsala**、**Lund** | Varbi 适配器 |
| 🇸🇪 瑞典 | **Chalmers**、**Linköping (LiU)** | ReachMee 适配器 |
| 🇫🇮 芬兰（3 所） | **Aalto**、**University of Helsinki**、**University of Oulu** | Drupal 分页 / SuccessFactors / Varbi |
| 🇩🇰 丹麦（2 所） | **DTU**、**Aarhus University (AU)** | Oracle Recruiting Cloud API / 内嵌 JSON |
| 🇳🇴 挪威（2 所） | **NTNU**、**University of Oslo (UiO)** | Jobbnorge 适配器 |

### 2. 四大目标研究赛道 × Gemini 增量语义分类
通过 [scripts/classify_gemini.py](scripts/classify_gemini.py) 与持久化缓存 `data/ai_cache.json` 实现高精度、极低额度消耗的语义分类：
- **⚡ 方向一：AI Systems / AI Infra / 边缘智能**（AI 系统、推理加速、编译器、GPU/FPGA/RISC-V、边缘数据中心、HPC/分布式系统）
- **🩺 方向二：AI / LLM × 医疗健康与医疗机器人**（严格要求医疗/临床与 AI/机器人/影像/计算方法交叉）
- **📡 方向三：AI-Native 6G / 智能通信 / 嵌入式 CPS**（6G/5G、无线与光通信、边缘云、自动驾驶/控制、智能电网、传感器融合）
- **🧩 方向四：LLM4SE / 人机交互 / 技术与创新管理**（AI 赋能软件工程、HCI/Human-AI、可信/负责任 AI、技术管理与产品架构）

**增量缓存机制**：
- 已分类岗位按 `id` 永久保存在 `data/ai_cache.json`，每日运行只把**当天新增的未分类岗位**按每批 25 条打包发给 `gemini-3.5-flash-lite`（备选 `gemini-3.5-flash`），日常每天仅需 1 次 API 调用。
- 为每个岗位生成**中文一句话摘要**、**四大赛道语义评分**、**个人背景切入点**与**风险提示**；无 API Key 时自动回退到规则评分（剥离院系/福利模板噪声 + 交叉学科双重校验）。

### 3. 个人硬门槛自动预警 & 网页追踪
- **多维筛选**：顶部 6 组赛道切换标签（带实时计数）+ 四国切换 + **具体院校下拉筛选** + 关键词搜索 + 带薪雇员/收藏过滤 + 按匹配度/DDL/院校排序。
- **详情抽屉自检**：自动展示四大赛道匹配分布条、Gemini 深度评估、合同性质（带薪雇员 vs Grant）、北欧各国标准薪资参考、**120 ECTS / 1 年制授课硕风险预警**、英语要求与是否提及 Research Proposal。
- **本地申请追踪与导出**：支持收藏（★）、申请状态流转（待评估 / 准备材料中 / 已套磁 / 已投递）与个人备注（存储在浏览器 `localStorage`），支持一键导出 CSV。

---

## 目录结构

```text
nordic-phd-radar/
├── .github/workflows/
│   ├── update-jobs.yml       # 每日定时抓取 + Gemini 增量语义分类 + 自动提交
│   └── pages.yml             # build → deploy 两段式自动部署 GitHub Pages
├── data/
│   └── ai_cache.json         # Gemini 语义分类持久化缓存（按岗位 ID 去重，省额度）
├── scripts/
│   ├── config.py             # 个人画像、四大赛道规则与北欧薪资参考
│   ├── collect.py            # 12 所北欧高校多适配器实时采集脚本（纯 Python 标准库）
│   ├── classify_gemini.py    # Gemini 批量语义分类与增量缓存合并脚本
│   └── enrich_llm.py         # 兼容 OpenAI 协议的可选扩展分析脚本
└── docs/
    ├── index.html            # 网页入口
    ├── styles.css            # 北欧极简风格样式
    ├── app.js                # 4 赛道筛选、院校筛选、详情抽屉、本地追踪与 CSV 导出
    └── data/positions.json   # 实时生成的结构化岗位数据
```

---

## 本地运行与云端配置

### 本地运行（仅需 Python 3.10+，零依赖）
```bash
# 1. 采集 12 所高校最新岗位
python3 scripts/collect.py

# 2. （可选）运行 Gemini 增量语义分类
GEMINI_API_KEY="你的Key" python3 scripts/classify_gemini.py

# 3. 本地预览网页
python3 -m http.server 8000 --directory docs
# 浏览器打开 http://localhost:8000
```

### GitHub 云端全自动配置
1. **Settings → Pages** → Source 选择 **GitHub Actions**。
2. **Settings → Secrets and variables → Actions** → 新建 Secret `GEMINI_API_KEY`。
3. 之后每天 UTC 06:00（北京时间 14:00）自动采集、增量语义分类并刷新线上网页；也可在 **Actions** 页手动触发 `Daily Nordic PhD Collector`。
