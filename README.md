# 两日会话 · Codex Daily Sidebar

在 macOS 版 Codex 左侧边栏顶部添加 **今天** 和 **昨天**。无论在哪个项目里继续聊，更新过的会话都会在下次同步时排到当天前面。原项目保留，点标题就能回到会话。

![两日会话面板示例，今天和昨天收起时分别显示最新三条会话](docs/panel.png)

图中为示例数据。**插件面板**和本地网页支持按标题或项目名搜索，每天收起时保留最新 3 条，展开后显示全部。**原生侧边栏**的折叠数量由 Codex 控制。

## 安装

这是通过 GitHub 分发的第三方 Codex 自定义市场。需要登录 macOS 桌面版，使用支持 `codex plugin` 的 CLI，确保 `python3` 和 `/usr/bin/python3` 可用。插件只用 Python 标准库。

在终端运行以下命令。如果本机已注册名为 `daily-sidebar-local` 的本地市场，可以继续使用原有安装，无需重复添加。

```sh
codex plugin marketplace add https://github.com/puppet16/codex-daily-sidebar.git
codex plugin add daily-sidebar@daily-sidebar-local
```

1. 在 Codex 桌面版新开会话，输入 **「用两日会话设置今天和昨天的侧边栏分区」**。这一步会创建或绑定分区、将它们放到顶部，并移动符合条件的会话。已有同名分区时，请先确认是否交给插件管理。
2. 输入 **「打开两日会话列表」**，即可查看和搜索。面板的刷新按钮只重新读取列表。需要同步原生侧边栏时说 **「刷新今天和昨天的侧边栏会话」**。只想核对数量可以说 **「预览两日会话分组」**。
3. **可选的自动刷新**。在「设置 → Hooks」中找到 `daily-sidebar@daily-sidebar-local`，检查[两个事件](plugins/daily-sidebar/hooks/hooks.json)及其调用的[同步脚本](plugins/daily-sidebar/skills/daily-sidebar/scripts/sidebar.py)，确认后分别信任 `UserPromptSubmit` 和 `Stop`。提交消息和回复结束时会自动同步。跨过午夜后，下一次触发时才切换日期。可随时在设置中取消信任。

## 哪些会话会移动

- 按本机时区和会话最后更新时间 `updatedAt` 排序。昨天的会话今天继续聊，就会进入「今天」。早于昨天的会话移出日期分区，仍可在历史记录中找到。
- 仅处理当前账号的本机桌面会话。保留置顶会话、其他自定义分区、已归档会话、附属会话和子代理的原状。不会修改标题、切换项目、改变工作目录或删除会话。
- 两个日期分区内的手动排序会在刷新时重排。同名项目以编号区分，没有项目的会话标为「未分配项目」。

## 兼容性与数据

在 macOS、桌面端 26.1218.102019、内置 CLI 0.180.0-alpha.5.1、独立 CLI 0.179.0 和系统 Python 3.9.6 上测试。插件依赖桌面端现有的分区工具、本地 MCP、[Hooks](https://learn.chatgpt.com/docs/hooks) 和 [Codex App Server](https://learn.chatgpt.com/docs/app-server) 的实验接口。新版客户端可能改变接口或数据库结构。若分区被重命名或客户端升级后同步失败，请先预览并核对绑定。

插件只读打开 `.codex-global-state.sqlite` 和 `state_5.sqlite`，用于匹配项目、分区与会话归属，通过 App Server 修改会话的分区和顺序。分组和渲染不使用会话正文预览。面板使用会话标题、项目名、ID 和时间。插件本身没有外部数据收集服务。

默认在 `~/.codex/daily-sidebar/` 保存分区绑定 `sections.json` 和同步锁 `sync.lock`。设置了 `CODEX_HOME` 时，数据目录跟随该配置。打开独立网页时会额外生成 `projects.html`，文件权限为 `0600`，以明文保存上面这些会话信息。后续同步会更新已有快照。网页上的刷新只重新载入文件。

**共用电脑或切换账号时**，先关闭面板和已打开的网页，按需移除本地快照，在新账号中重新绑定。刷新失败时，面板可能仍显示上次的列表。不要分享绑定文件、快照或含有私人标题的截图。

## 更新和卸载

从 GitHub 安装后，可按以下方式获取更新。更新后重新检查两个脚本的信任状态。

```sh
codex plugin marketplace upgrade daily-sidebar-local
codex plugin add daily-sidebar@daily-sidebar-local
```

卸载插件可运行 `codex plugin remove daily-sidebar@daily-sidebar-local`。若不再使用此市场，可再运行 `codex plugin marketplace remove daily-sidebar-local`。卸载后原生分区与本地数据保留。可在桌面端移除两个分区并保留会话，另行清理本地快照与绑定。

## 从源码验证

下载源码并解压，或克隆仓库。进入含有本文件的目录运行测试。测试使用模拟数据，无需真实账号。若需从本地目录安装，将上方添加市场的命令替换为 `codex plugin marketplace add "$PWD"`。

```sh
/usr/bin/python3 -EB -m unittest discover -s tests
```

以下命令仅供已完成绑定的用户使用，依次为预览、实际同步、导出本地网页。

```sh
scripts=plugins/daily-sidebar/skills/daily-sidebar/scripts
/usr/bin/python3 -EB "$scripts/sidebar.py"
/usr/bin/python3 -EB "$scripts/sidebar.py" --apply
/usr/bin/python3 -EB "$scripts/view.py"
```
