<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/branding/opl-expert-eval-logo-dark.webp" />
    <source media="(prefers-color-scheme: light)" srcset="assets/branding/opl-expert-eval-logo.webp" />
    <img src="assets/branding/opl-expert-eval-logo.webp" alt="OPL Expert Eval 标志" width="132" decoding="async" />
  </picture>
</p>

<p align="center"><a href="./README.md">English</a> | <strong>简体中文</strong></p>

<h1 align="center">OPL Expert Eval</h1>

<p align="center"><strong>面向 2C2G 轻量云主机的子路径隔离双轨临床 AI 专家双盲评测引擎与受限 HMAC 部署代理。</strong></p>

**OPL Expert Eval** 帮助临床 AI 课题组在单一域名（`https://eval.example.org/<slug>/`）下同时托管多个账号与数据完全隔离的专家盲评项目——**零重型 PaaS 内存税、零宿主机镜像构建**。受邀医生在手机微信或桌面浏览器点开专属 Magic Link 即可免注册评审，课题负责人可按需选用 **3 文件零代码问卷（轨道 A）** 或 **加固独立定制容器（轨道 B）**。

作为 **One Person Lab** 开源工具家族的一员，本项目与 [`opl-status`](https://github.com/gaofeng21cn/opl-status)、[`opl-ops-portal`](https://github.com/gaofeng21cn/opl-ops-portal)、[`opl-mirror`](https://github.com/gaofeng21cn/opl-mirror) 同源采用 Apache-2.0 协议与**引擎/实例双仓解耦**设计，源码仓内**零实例域名、零私有项目表、零凭据**。

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/branding/opl-expert-eval-overview-dark.webp" />
    <source media="(prefers-color-scheme: light)" srcset="assets/branding/opl-expert-eval-overview.webp" />
    <img src="assets/branding/opl-expert-eval-overview.webp" alt="OPL Expert Eval 双轨临床专家盲评引擎架构总览" width="100%" decoding="async" loading="lazy" />
  </picture>
</p>

## 为什么选择 OPL Expert Eval？

在 2 vCPU / 2 GiB RAM 轻量云主机上跑多课题临床专家盲评，现有常见方案往往两头为难：

- **重型标注与问卷栈（Label Studio / Argilla / Formbricks）**：依赖 PostgreSQL、Redis 或庞大前端构建，尚未建项目就要吃掉 1–2 GiB 常驻内存；并且默认假设“一域名一套全局账号”，很难在同域名子路径下做到多课题 Cookie/名单彻底隔离。
- **通用 PaaS 平台（Coolify / Dokploy / K8s）**：仅控制面就会占用 800 MiB–1.5 GiB 内存，还容易在低配宿主机上触发 `docker build` OOM。

`opl-expert-eval` 用双轨架构补齐这一空白：常见 80% 问卷星式盲评共享一个 `< 45 MiB` RSS 核心引擎（新增项目零额外容器内存开销）；剩下 20% 特殊交互或开源专业工具通过加固容器轨平滑接入。

## 核心能力

- **双仓解耦（开源引擎 vs 私有控制仓）**：全部通用代码、部署模板与单测沉淀在本公开仓；团队真实 `projects/registry.json`、Caddy 站点片段、环境覆盖层与品牌资产全部隔离在私有运维仓中。
- **轨道 A 共享问卷盲评核心（`opl-eval-core`，`127.0.0.1:8800`）**：
  - 仅需 `rubric.yaml`、`cases.jsonl`、`raters.csv` 三个文件极速建项，新增项目零额外容器内存开销。
  - 基于 `HMAC-SHA256` 的确定性 A/B 方案双盲随机化（同一专家刷新/断点续评顺序稳定，跨专家位置均衡），并支持可选 `assignment`（`mode: subset`、`raters_per_case`、`stratify_by_group`、`randomize_case_order`、`sentinel_case_ids`）进行均衡分组交叉派单。
  - 内置 6 类常用题型（`single_choice`、`multi_choice`、`likert`、`pairwise`、`ranking`、`text`），支持声明式模块注册表（`GET /_core/capabilities`）、3 个开箱即用零代码预设（`preset: single_model_option_rubric | ab_blind_multidim | clinical_safety_audit`）、共享选项集合与响应式紧凑矩阵（`option_sets` / `options_ref` / `layout: matrix`）、条件显示与动态必填评语（`show_if` / `required_if`），以及多轮问诊对话（`messages`）、病例元信息筹码（`metadata`）与三态参考标准答案（`reference_md`）。
  - 原生支持 `scope: per_arm` 逐方案多维度打分、`group` 维度分组、紧凑横向 Likert/短选项条、宽屏双栏粘性工作台、键盘快捷键（`1–9`、`Ctrl/⌘+Enter`、`Alt+←/→`、`?`）与前台有效阅读耗时统计（`duration_ms`）。
  - 零依赖安全 Markdown 渲染（支持对齐表格与严格 XSS 转义），可选腾讯云 COS XML v5 预签名图片/视频画廊（严格锁定 `projects/<slug>/` 前缀隔离）及支持轻关闭的 `<dialog>` 放大灯箱。
  - 每项目物理独立 SQLite WAL 数据库（`WAL` + `synchronous=NORMAL` + `busy_timeout=5000` + `foreign_keys=ON`），支持 12 小时哈希化 `admin_sessions` 登出吊销、`<qid>__<arm_id>` 展平 CSV 导出，以及零依赖统计与质控（`opl-eval-analyze` CLI、管理后台实时看板与 `/admin/report.json`，自动计算 Krippendorff's α、过快/连点提醒与高分歧病例）。
- **轨道 B 加固异构容器轨（`opl-eval-app-<slug>`，`127.0.0.1:18100-18199`）**：兼容任意支持 `EVAL_BASE_PATH=/<slug>` 的自研应用（FastAPI、Flask、Next.js、Vite、Gradio、Streamlit）或第三方读片工具，默认以非 root `1000:1000`、`--read-only`、`--cap-drop=ALL`、`--security-opt=no-new-privileges` 与 `0750` 独立 `/data` 卷运行。
- **严格子路径与凭据物理隔离**：
  - 模块化 Caddy v2（`/etc/caddy/sites.d/*.caddy`）完整透传 `/<slug>/*` 不剥离前缀，更新前先暂存 `caddy validate`（Fail-Closed），并统一 `308` 补全尾斜杠。
  - 会话 Cookie 强制命名 `eval_<slug>_sid` 并限定 `Path=/<slug>; HttpOnly; Secure; SameSite=Lax`，浏览器存储统一 `eval:<slug>:*` 前缀，Magic Link 通过 `303 See Other` + `Referrer-Policy: no-referrer` 自动清洗地址栏令牌。
  - 物理分离 `/etc/opl-eval/deploy-tokens/`（`0700 root:root`，仅宿主机代理读取，**严禁**挂入核心容器）与 `/etc/opl-eval/admin-tokens/`（`0710 root:1000`，核心容器只读挂载）。
- **受限 HMAC 部署代理（`opl-eval-agent`，`127.0.0.1:8801`）**：内置有界令牌桶防爆破限流（`429`）、`±60s` 防重放窗口、`<allowed_image>@sha256:<64hex>` 不可变 digest 白名单、非阻塞单飞发布锁（`409 Conflict`）及 `< 30s` `/healthz` 探活失败自动回滚。
- **Fail-Open 品牌覆盖层与双主题界面**：默认采用 92% 纯中性瓷白/曜石双主题与精密天青蓝强调（`#0369a1` / `#38bdf8`），无闪烁系统/浅/深色切换、品牌一致表单控件，并支持挂载 `/etc/opl-eval/brand`（`brand.json` + 精确 4 文件白名单图标）注入双模 Logo、九宫格应用切换器、页脚链接与跨子域主题偏好 Cookie。

## 双轨架构对比矩阵

| 维度 | 轨道 A（`opl-eval-core`） | 轨道 B（`opl-eval-app-<slug>`） |
| --- | --- | --- |
| **适用场景** | ~80% 问卷星式量表、表格、图文 A/B 双盲评测 | ~20% 特殊临床交互、影像读片或第三方开源工具 |
| **开发者输入** | `rubric.yaml`、`cases.jsonl`、`raters.csv`（免写代码与构建镜像） | 读取 `EVAL_BASE_PATH=/<slug>` 的容器镜像，推送 GHCR `@sha256` |
| **内存占用** | 共享单容器 `< 45 MiB` RSS（可承载 10–20 个项目） | 默认每容器限额 `256m` / `0.5 vCPU` |
| **数据持久化** | `/srv/opl-eval/data/core/<slug>/eval.sqlite`（SQLite WAL） | `/srv/opl-eval/data/apps/<slug>:/data`（`1000:1000`，`0750`） |
| **回滚与备份** | Git 声明式配置 + SQLite 在线热备 AES-256 加密归档 | digest 锁定滚动发布 + `< 30s` 自动回滚 + 在线热备 |

## 2 分钟本地快速启动

```bash
# 1. 安装开发依赖（需要 Python 3.11+）
pip install -e ".[dev]"

# 2. 运行单元与对抗回归测试
pytest -v

# 3. 使用示例注册表与可选品牌覆盖层在本地预览
export EVAL_REGISTRY_PATH=./projects/registry.example.json
export EVAL_DATA_ROOT=./var/data
export EVAL_ADMIN_TOKENS_DIR=./var/admin-tokens
export EVAL_BRAND_DIR=./var/brand          # 可选 Fail-Open 品牌覆盖目录
export EVAL_COOKIE_SECURE=0                # 仅限本地 HTTP 调试
uvicorn opl_eval_core.app:app --host 127.0.0.1 --port 8800
```

打开 `http://127.0.0.1:8800/` 即可浏览根门户（仅展示 `"public_listing": true` 的公开项目；私密课题默认隐藏防枚举）。

## 实例覆盖层与隔离目录矩阵

| 宿主机路径 | 挂载与权限 | 用途说明 |
| --- | --- | --- |
| `/etc/opl-eval/registry.json` | 核心与代理只读 | 声明式项目台账（`slug`、`track`、`allowed_image`、`port`、`expires_on`）。 |
| `/etc/opl-eval/brand/` | 核心只读（`0755`） | 可选 `brand.json` 与白名单 `icon-light.webp`、`icon-dark.webp`、`apple-touch-icon.png`、`og-card.png`（通过 `/_core/brand/*` 提供）。 |
| `/etc/opl-eval/admin-tokens/` | 核心只读（`0710 root:1000`） | 轨道 A 管理员令牌（`<slug>.admin.token`），用于签发哈希化管理会话与导出结果。 |
| `/etc/opl-eval/deploy-tokens/` | 仅宿主机代理（`0700 root:root`） | 单项目 HMAC-SHA256 部署密钥，严禁挂入任何业务或核心容器。 |
| `/etc/opl-eval/core-capabilities/` | 核心只读（`0710 root:1000`） | 可选单项目 `<slug>.env` 凭据，用于签发腾讯云 COS XML v5 预签名直出媒体链接。 |
| `/etc/opl-eval/routes.d/*.caddy` | 由 `opl-eval-ctl` 生成 | 经 `caddy validate` 门禁校验的原子化子路径反代片段。 |

## 仓库目录结构

```text
opl-expert-eval/
├── opl-eval-core/         # 轨道 A 共享核心（FastAPI、SQLite WAL、品牌覆盖、安全 Markdown、COS v5 媒体）
├── opl-eval-agent/        # 受限 HMAC-SHA256 部署代理（限流、单飞锁、自动回滚）
├── opl-eval-ctl           # 声明式路由对账、令牌轮换与生命周期 CLI
├── deploy/                # Caddyfile 示例、systemd 单元、系统加固、加密备份与遥测脚本
├── projects/              # 脱敏 registry.example.json 示例模板
├── assets/branding/       # 官方浅/深色液态玻璃 Logo 与架构总览示意图
└── tests/                 # 单元、并发 WAL、回滚、Markdown/媒体与品牌白名单测试
```

## 验证与零泄露门禁

```bash
uv run --extra dev pytest -v
```

向任何公开分支或 Fork 推送代码前，请确保全部受跟踪文件中不包含私有域名、宿主机公网 IP、组织名称、冷备桶前缀或任何凭据密钥。

## 安全与许可

如发现安全隐患，请通过 GitHub Security Advisories 私下提交。数据脱敏与令牌隔离边界详见 [SECURITY.md](SECURITY.md)。

本项目遵循 [Apache License 2.0](LICENSE) 开源许可，版权声明见 [NOTICE](NOTICE)。
