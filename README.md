# workbuddy-market-archive

腾讯 **WorkBuddy / CodeBuddy 公开市场**的离线归档:技能包 / 连接器配置 / 专家插件,便于离线学习、检索与对照写法。

> **版权声明**:内容来自 WorkBuddy / CodeBuddy 公开 CDN 与市场包,版权归原作者与腾讯相关产品所有。本仓库仅作学习归档,请勿用于未授权商业再分发。

## 与其他归档的差别

- **官方元数据直读**:分类与双语说明直接取自市场包内 `marketplace.json` / `connectors.json` / `expert_center.json`,不靠关键词推断
- **结构化索引**:[index/](./index/) 提供全部条目的 JSON(含分类、版本、MCP 地址),便于程序化消费
- **每日变更记录**:[CHANGELOG.md](./CHANGELOG.md) 追踪技能 / 连接器 / 专家的新增、移除与更新
- **体积克制**:专家包仅归档核心文本(agents 提示词 / plugin.json / SKILL.md),不含头像、数据集与重复脚本副本

## 仓库结构

```text
skills/           # 技能包(skill-marketplace.zip 全量镜像)
connectors/       # 连接器配置模板(mcp.json)
experts/          # 专家包核心文本 + expert_center.json
plugins/          # 插件市场静态快照(官方源已不可自动获取,见 plugins/README.md)
meta/             # 从市场包内提取的官方元数据 JSON
index/            # 结构化索引(skills / connectors / experts)
CATALOG.md        # 全量清单(官方分类分组、双语说明)
CHANGELOG.md      # 每日变更记录
scripts/          # 抓取与目录生成脚本(Python 标准库,零依赖)
.github/workflows/sync.yml  # 每日自动同步
```

<!-- STATS:BEGIN(脚本自动更新,勿手改) -->
| 分类 | 数量 |
|------|------|
| 技能包 `skills/` | **295** |
| 连接器 `connectors/` | **632** |
| 专家包 `experts/` | **429** |

最近同步:**2026-12-12**(每日自动)
<!-- STATS:END -->

## 快速浏览

```bash
# 技能
ls skills | head
cat skills/tencent-docs/SKILL.md

# 连接器
cat connectors/tdx-connector/mcp.json

# 专家
ls experts/a-share-analysis/agents
cat experts/a-share-analysis/.codebuddy-plugin/plugin.json

# 结构化索引(JSON)
python3 -c "import json;d=json.load(open('index/skills.json'));print(len(d),'skills')"
```

## 装回 WorkBuddy(可选)

| 内容 | 拷贝到 |
|------|--------|
| 技能 | `~/.workbuddy/skills/<name>/` |
| 专家 | `~/.workbuddy/plugins/marketplaces/experts/plugins/<name>/` |
| 连接器市场 | `~/.workbuddy/connectors-marketplace/connectors/<id>/` |

连接器**启用**仍需在 App 内完成 OAuth / 扫码,本仓库只有配置模板。注意:专家目录为节省体积仅归档核心文本,不能直接装回;完整包请从官方市场安装。

## 数据来源(公开 CDN)

- Skills: `https://download.codebuddy.cn/skill-marketplace/skill-marketplace.zip`
- Connectors: `https://acc-1258344699.cos.ap-guangzhou.myqcloud.com/connectors-config-v2/connectors-config.zip`
- Experts catalog: `https://acc-1258344699.cos.ap-guangzhou.myqcloud.com/workbuddy/expert-marketplace/expert_center.json`
- Experts bundles: `https://acc-1258344699.cos.ap-guangzhou.myqcloud.com/workbuddy/expert-marketplace/bundles/<name>.tar.gz`
- Plugins: 静态快照(2026-12 快照,见 `plugins/README.md`)

## 许可与免责

- 第三方技能 / 专家包可能各自有 LICENSE,请在对应子目录查看。
- 归档可能与官方最新版本存在差异;以官方市场为准。
- 使用本仓库内容产生的任何后果由使用者自行承担。

## 维护

本仓库由 [sync workflow](./.github/workflows/sync.yml) 每日(UTC 21:00 / 北京时间 05:00)检查公开市场并自动同步,也可在 Actions 页手动触发。
