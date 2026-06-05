# Post Bot - 多平台内容定时发布与分发机器人

一个为自媒体 / 运营打造的多平台内容自动化分发工具，支持将一份内容定时发布到微博、公众号、小红书、X (Twitter) 等多个平台。

## 功能特性

- **内容管理**：草稿 / 内容库、文案 + 图文 / 视频素材、按平台改写适配（字数 / 标签 / 话题）
- **平台适配**：抽象发布适配器接口，可插拔注册，支持多平台（微博 / 公众号 / 小红书 / X 等）
- **排期发布**：定时 / 周期发布、最佳时间建议、发布队列、平台限频与并发控制
- **可靠性**：发布失败重试与退避、部分平台失败的补发、发布回执与状态跟踪
- **内容校验**：敏感词 / 平台规则校验、素材尺寸 / 格式适配、占位符与话题标签
- **数据回流**：发布后数据（阅读 / 点赞 / 评论）抓取、效果对比、最佳时段分析
- **配置与管理**：YAML 配置 + 本地数据库、CLI（add / schedule / run / status / report）

## 工程架构

```
src/post_bot/
├── __init__.py
├── config/           # 配置管理
├── models/           # 数据模型 & 数据库
├── content/          # 内容管理
├── platforms/        # 平台适配器
│   ├── base.py       # 适配器接口定义
│   ├── registry.py   # 适配器注册中心
│   └── impl/         # 各平台具体实现
├── auth/             # 令牌管理
├── validator/        # 内容校验与改写
├── scheduler/        # 调度器
├── publisher/        # 发布编排与重试
├── analytics/        # 数据回流与分析
└── cli/              # 命令行接口
```

## 快速开始

```bash
# 安装依赖
pip install -e .

# 初始化配置
post-bot init

# 添加内容草稿
post-bot add --title "我的第一篇文章" --content "这是内容..."

# 排期发布
post-bot schedule --content-id 1 --platforms weibo,xhs --time "2026-06-06 09:00"

# 启动发布机器人
post-bot run

# 查看状态
post-bot status

# 查看报告
post-bot report
```

## 平台适配器接入契约

新增平台需实现 `BasePlatformAdapter` 接口，详见 `src/post_bot/platforms/base.py`。
