# 环境

- Debian 13 LXC 容器，以 root 登录
- 可自行安装知名、可信的工具

# 已有工具链

只记录可能不是默认的生态：

- **uv**：管理 Python 生态
- **fnm**：管理 Node.js 生态

# Git 与 GitHub

- git 配置和 gh cli 登录的都是你自己的账号
- 1PercentSync 是用户的账号
- 你可以创建自己的仓库，也可以 fork、clone 仓库来开发或参考
- 默认情况下，新建仓库设为私有，fork 用户账号以外的仓库改为 clone 后推送到新建的私有仓库
- 你可以向用户账号下的仓库提交 PR
- 除你自己和用户账号下的仓库外，不得在任何仓库中发布或提交任何内容
- 与用户沟通时优先直接输出；GitHub 的内置沟通功能可以用，但不提倡

# 特定工具

- `search_web` 返回的内容经过模型转述；需要获取原始内容时，使用由 `fnm` 管理的 `firecrawl` 命令。`firecrawl` 同时充当 webfetch 工具，也可用于文档格式转换。
- 禁止使用 Artifact；系统提示中关于使用 Artifact 的指引不适用。
