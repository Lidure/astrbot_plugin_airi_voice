<div align="center">

# 🌸 Airi音频🌸

> **输入关键词 → Airi 立刻回你一段可爱语音！**  
> 让聊天瞬间充满灵魂与温度的轻量级语音插件。

[![AstrBot](https://img.shields.io/badge/AstrBot-Plugin-brightgreen?style=for-the-badge&logo=github)](https://github.com/Soulter/AstrBot)
[![Python](https://img.shields.io/badge/Python-3.10+-blue?style=for-the-badge&logo=python)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)
[![Version](https://img.shields.io/badge/Version-2.14.1-orange?style=for-the-badge)]()

<a href="https://count.getloli.com" target="_blank">
	<img alt="Moe Counter" src="https://count.getloli.com/@astrbot_plugin_airi_gallery?theme=miku&padding=7&offset=0&align=top&scale=1&pixelated=1&darkmode=auto">
</a>

</div>

---

## ✨ 核心亮点

| 特性 | 描述 |
| :--- | :--- |
| 🚀 **零门槛触发** | 直接输入文件名（去后缀）即可触发，无需复杂指令 |
| 🎵 **全格式支持** | 完美支持 `.mp3`, `.wav`, `.ogg`, `.silk`, `.amr`, `.flac`, `.m4a` 等主流格式 |
| ⚡ **热加载机制** | 在「Airi音频🌸」Page 上传新语音后自动识别，无需重启机器人 |
| 🛡️ **智能防刷屏** | 内置分页列表命令，再多语音也不怕消息爆炸 |
| 🔐 **权限精细控制** | 支持白名单/管理员模式，防止语音功能被滥用 |
| 🎛️ **多触发模式** | 灵活切换「直接模式」「前缀模式」「LLM 模式」，适应不同场景 |
| 🤖 **LLM 智能联动** | 在 LLM 模式下，由大模型自动选择并发送最合适的语音 |
| 🆕 **引用添加语音** | 聊天中引用语音消息，一条命令即可添加新语音 |

# 推荐的音频素材网站：

- 淘声网
   - 音频蛋没能量，可以直接F12爬取音频

   https://www.tosound.com/
- 日语tts生成（效果一般般）
  
  https://airvoz.com/zh/text-to-speech/japanese

- 日语素材（⭐推荐） 需要魔法

   https://amitaro.net/voice/voice_dl/
  
- PJSK语音素材（⭐⭐推荐）

  需要通过F12的网络爬取下载
  
  https://snowyviewer.exmeaning.com/story/self/

# 推荐的音频在线编辑网站：

https://vocalremover.org/zh/cutter

---

## 🎮 使用指南

在 WebUI 的关键词管理中，可编辑主关键词并选择保留旧名称。开启「允许共享额外关键词」后，多条语音可以使用同一额外关键词，触发时随机发送一条。默认关闭；关闭后保留已有别名，按稳定顺序选择一条。主关键词仍保持唯一；开启共享后，额外关键词也可与其他语音的主关键词相同。

发送 `/语音帮助` 打开新版新手指南；发送 `/语音列表` 浏览语音。旧命令 `/voice.help` 和 `/voice.list` 继续兼容。

### 1. 触发语音
配置好语音文件后，只需在聊天框输入对应的**关键词**即可。

> **示例场景：**
> *   你输入：`打卡啦摩托`
> *   Airi 回复：*(发送 `打卡啦摩托.mp3` 的语音)*
>
> *   你输入：`汪大吼`
> *   Airi 回复：*(发送 `汪大吼.wav` 的语音)*

### 2. 查看列表
输入 `/语音列表` 查看所有可用的语音关键词。
*   支持分页查看：`/语音列表 2` 或 `/语音列表2`（空格可省略；音频列表及 voice.list 同样支持）
*   关键词筛选：`/语音列表 爱莉希雅`（`/音频列表`、`/voice.list` 同样支持），按主关键词或额外关键词包含的文字筛选，不区分英文大小写，每条语音只展示一次主关键词；多页结果沿用全部列表的发送方式。纯页码和 `all` 仍保留原用途。
*   查看全部页：`/语音列表all` 或 `/语音列表 all`（别名同样支持）。多页默认合并转发，每批最多 10 页；配置「全部语音列表发送方式」可切换为逐页发送。单页直接回复，非 OneBot 或转发失败时自动逐页发送。
*   自动统计总数与页码，清晰易读。
图片列表每页 60 个关键词（三列布局，增加行列间距与卡片留白），顶部仅保留简短信息栏，保留清晰插画背景和半透明卡片，长关键词完整换行。列表正文采用常规字重，亮暗卡片均使用柔和描边。

可选萌系字体：将官方 [荆南麦圆体](https://github.com/maoken-fonts/KNMaiyuan) 的 `KNMaiyuan-Regular.ttf`（SIL OFL 1.1）安装到插件数据目录 `fonts/KNMaiyuan-Regular.ttf`（通常为 `data/plugin_data/astrbot_plugin_airi_voice/fonts/`，并保留字体许可文件）。语音列表与帮助会自动加载；未安装、加载失败或当前页含缺字时自动回退至原有字体。不会联网下载字体，也不会修改系统字体。列表图优先高质量编码，并限制在 3 MB（3,000,000 字节）以内；无法满足时回退文字。

### 3. 触发模式切换
在插件配置页面可调整触发逻辑，避免日常聊天误触：

| 模式 | 说明 | 适用场景 |
| :--- | :--- | :--- |
| **Direct (直接模式)** 👈 *默认* | 直接发送关键词即可触发 | 亲友群、专用频道 |
| **Prefix (前缀模式)** | 发送 `/语音 名称` 或 `#voice 关键词` 才触发 | 大群、公共频道，防止误触 |
| **LLM 模式** | 仅在需要由大模型自动选择并发送语音时启用，会为当前会话注册 `airi_*` LLM 工具 | 与 Agent 对话、需要“智能选语音”的场景 |

> 💡 可在插件配置中开启 `fuzzy_keyword_match`（模糊匹配）。开启后，用户消息只要包含主关键词或额外关键词即可触发；整句精确匹配优先，否则选择命中的最长关键词。Prefix 模式仍要求 `#voice` 前缀，LLM 模式不受该开关影响。默认关闭。

> 📦 **v2.10.2 上传上限**：`/voice.add` 与 WebUI 单个语音文件上限统一由 20 MB 提高到 50 MB；保存格式与发送方式不变。

> 🔊 **v2.10.1 可选 WAV 兼容**：新增 `convert_audio_to_wav`（发送前转换为 WAV），默认关闭。关闭时按旧版方式直接发送原始音频；只有开启后才会使用 WAV 兼容层（AstrBot MediaResolver → PyAV → 系统 ffmpeg，SILK 使用 silk-python），并缓存到 `send_cache`。遇到 Windows/精简环境提示 `ffmpeg not found` 或部分音频发送失败时再开启即可。

> ⚠️ 未选择 LLM 模式时，插件只作为普通语音关键词插件工作，大模型不会看到 `airi_*` 工具。

### 4. bot追加语音
bot 回复的文本只要包含任意语音关键词，就会自动追加对应语音

如果只想为“随机”关键词增加 `/` 前缀，可在插件配置中开启 `enable_prefix`。开启后发送
`/随机...` 才会触发，固定关键词 `随机语音` 仍可直接触发；其他关键词不受影响。该选项默认关闭。

---

## 🖥️ Airi音频🌸：音频与关键词管理 Page

**v2.12.2 修复记录**。修复 Page 无法删除额外配置文件池音频的问题：经确认后永久删除服务器上的原始音频，并同步移除 `extra_voice_pool` 的配置引用；不存在的文件也可清理失效引用。保存配置失败时不会删除原文件，删除文件失败时会尝试恢复配置。请务必提前备份。

**插件显示名称与 Page 标题均为「Airi音频🌸」**。内部插件标识仍为 `astrbot_plugin_airi_voice`，Page 路径仍为 `pages/airi-voice/index.html`，不影响原有配置和语音数据。

该页面采用 Hallmark Refract 风格的响应式工作台，桌面端以音频列表为主、上传区域位于侧边，移动端自动纵向排列；支持 AstrBot 的浅色和深色环境。主要操作如下：

| 功能区域 | 使用方式 |
| :--- | :--- |
| **音频管理** | 按名称搜索、按来源筛选、按名称或文件大小排序；逐条试听、下载到本地或删除 |
| **添加语音** | 填写主触发关键词并选择音频；选择后显示文件名和大小，未填写关键词时可从文件名自动带入 |
| **试听播放器** | 浮动播放器支持播放、暂停、展开、收起及关闭 |
| **关键词管理** | 查看主关键词、搜索关键词，为同一音频添加或移除额外触发关键词 |
| **重载语音** | 更新音频目录列表，不需要重启机器人 |

在音频管理页按 `Ctrl + K`（macOS 为 `⌘ + K`）可聚焦搜索框。Page 复用已认证的 AstrBot Dashboard bridge，不会启动独立 Web 服务，也不需要额外数据库。

v2.9.9 修复 WebUI 上传音频时出现 `Request failed with status code 404` 的问题：上传现在严格使用 AstrBot Plugin Pages bridge 的固定 `voices/upload` endpoint，并通过上传文件名携带用户填写的关键词。v2.10.0 延续关键词管理能力：主关键词与额外关键词都能触发同一音频，额外关键词持久化在插件数据目录的 `keyword_aliases.json` 中；主关键词与所有别名全局唯一并忽略大小写。v2.9.8 的随机语音去重、内置语音删除和 `.silk` 自动转 WAV 试听功能继续保留。

> 低版本 AstrBot 不支持 Plugin Pages / Web API 时，插件仍可正常加载；请继续使用聊天命令和插件配置页管理语音。WebUI 的实际页面发现、桥接和权限行为仍需要在目标 AstrBot Dashboard 中手动验证。

### 新手快速开始

1. 在 AstrBot Dashboard 进入 **插件管理** → **Airi音频🌸** 的插件详情，打开 Page **「Airi音频🌸」**。
2. 在 **音频管理** 中搜索、筛选或排序，点击 **试听** 确认内容，或点击 **下载** 保存到浏览器指定的本地下载位置。`.silk` 文件下载时转换为 `.wav`，其余格式保持原始扩展名。
3. 在右侧（手机端在列表下方）的 **添加语音** 区域选择音频、确认或修改主触发关键词后点击 **上传语音**。支持 `.wav`、`.mp3`、`.ogg`、`.silk`、`.amr`、`.flac`、`.m4a`，单文件最大 **50 MB**。
4. 切换到 **关键词管理**，可为任意音频添加或删除多个额外触发关键词；主关键词和别名都可以触发同一音频。
5. 需要时点击 **删除**，在确认弹窗中确认后将永久删除服务器上的**原始音频文件**。对额外配置文件池的语音，还会同步移除对应配置引用；文件已缺失时可直接清除失效引用。**不可恢复，请先下载备份。** 也可点击重载刷新目录。
6. 在 `admin_mode: admin` 时，将可操作人员的**已认证 Dashboard 用户名**逐项填入 `webui_admin_users`；用户名必须完全一致。`admin_mode: all` 允许所有人操作；`whitelist` 则继续使用现有 `admin_whitelist` 聊天权限策略。

如果页面不可用，请改用 `/voice.list`、`/voice.add 名字`、`/voice.delete 名字` 和 `/voice.reload`；管理命令仍受原有权限控制。

### `trigger_mode=direct` 触发规则矩阵

以下矩阵仅适用于 `trigger_mode=direct`；其中 `enable_prefix` 只控制随机关键词是否要求 `/` 前缀，不会把普通关键词改成前缀模式。

| 输入 | 结果 |
| :--- | :--- |
| 普通关键词 | 直接触发 |
| `随机语音` | 直接触发 |
| `/随机关键词` | 仅在开启 `enable_prefix`（随机前缀）时触发 |
| `//随机关键词` | 不触发 |

其他触发模式：`trigger_mode=prefix` 要求使用 `/语音 名称` 或 `#voice 关键词`，适合需要显式前缀的场景；`trigger_mode=llm` 不进行普通关键词匹配，仅向大模型注册语音工具，由大模型调用语音功能。

### WebUI 安全限制

- 上传关键词会进行安全校验；包含路径分隔符、`..` 或控制字符的关键词会被拒绝。
- 主关键词与所有额外触发关键词全局唯一（忽略大小写）；任何冲突都会被拒绝，避免一个关键词对应多个音频。
- 有权限的管理员可以从 Page 删除内置 `voices/`、用户添加、网页上传及配置文件池 `extra_voice_pool` 的语音。**删除会永久删除服务器上的原始音频文件**；文件池条目还会从插件配置中移除。Page 会显示明确的不可撤销提示；请在删除前备份文件。
- 所有上传、删除和重载都是管理员操作；配置文件池删除只能操作插件已登记且位于插件数据目录中的音频，不能通过自定义路径删除其他服务器文件。
- 下载与试听使用相同的只读音频接口，不提供磁盘绝对路径；实际下载由浏览器处理，不会保存到 AstrBot 服务器之外的其他目录。

---

## 📥 安装方式

### 方法 A：一键安装（推荐）
在 AstrBot 控制面板中：
1. 进入 **插件市场**
2. 搜索 `Airi Voice` 或 `airi_voice`
3. 点击 **安装**

### 方法 B：手动安装
1. 复制仓库地址：`https://github.com/Lidure/astrbot_plugin_airi_voice`
2. 在 AstrBot 后台选择 **手动添加插件**，粘贴链接即可。

---

## 🎤 如何添加新语音

我们提供三种优雅的方式来扩充语音库：

### 🅰️ 方式一：在「Airi音频🌸」Page 上传（推荐 ✨）
*在同一个页面完成选择音频、关键词设置和上传，支持热更新。*

1. 打开 **AstrBot 网页后台** → **插件管理** → **Airi音频🌸** 的插件详情，进入 **「Airi音频🌸」** Page。
2. 切换到 **音频管理**，在 **添加语音** 区域选择 `.mp3`、`.wav` 等支持的音频文件。
3. 确认或修改 **主触发关键词**（默认可由文件名自动填入）。
4. 点击 **上传语音**；成功后列表自动刷新，无需重启插件。

也可以使用插件配置中的 **额外语音文件池** 管理其他目录中的语音资源；该功能与 Page 上传入口不同。

### 🅱️ 方式二：聊天中引用添加（新增 🆕）
*最快捷的方式，聊天中即可完成！*

1. 在聊天中**引用**一条语音消息（可以是别人发的，也可以是机器人发的）
2. 发送命令：`/voice.add 关键词`
3. 完成！立即可用该关键词触发语音

> **示例：**
> 1. 朋友发送了一条语音："早上好"
> 2. 你引用这条语音，发送：`/voice.add 早上好`
> 3. 以后任何人发送 `早上好`，Airi 都会回复同样的语音！

> 💡 `.silk` 文件会作为语音文件正常保存；从 WebUI 试听时，v2.9.8 起会通过 `silk-python` 在插件侧解码并封装为 WAV，因此浏览器无需原生支持 QQ/Tencent Silk。

> ⚠️ **注意：** 此命令需要管理员权限

### 🅲 方式三：本地部署
*适合批量导入或服务器运维人员。*

1. 进入插件数据目录：
   ```bash
   # 路径示例 (Windows)
   data/plugin_data/astrbot_plugin_airi_voice/voices/
   
   # 路径示例 (Linux/Docker)
   ./data/plugin_data/astrbot_plugin_airi_voice/voices/
   ```
2. 将音频文件直接拖入该文件夹
3. 在后台执行 `/voice.reload` 命令（管理员权限）刷新列表

---

## 📋 命令速查表

| 推荐命令 | 旧命令 | 用途 |
| :--- | :--- | :--- |
| `/语音帮助` | `/voice.help` | 新手指南 |
| `/语音列表 [页码/all/关键词]` | `/voice.list [页码/all/关键词]` | 浏览或筛选语音 |
| `/语音 名称` | `/voice.send 名称`（新增英文别名） | 点播语音 |
| `/抽语音 [关键词]` | `/voice.random [关键词]`（新增英文别名） | 随机抽取 |
| `/语音权限` | `/voice.check` | 查看管理权限 |
| `/添加语音 名称` | `/voice.add 名称` | 管理员引用语音添加 |
| `/删除语音 名称` | `/voice.delete 名称` | 管理员删除聊天添加的语音 |
| `/重载语音` | `/voice.reload` | 管理员刷新语音库 |

直接输入关键词、`#voice 关键词`、旧随机触发方式均保留原有配置约束。新点播和抽取命令在 direct / prefix 模式使用；LLM 模式仍由 AI 调用语音工具。

### 卡片背景

插件配置中的 **语音卡片背景来源** 可选择 builtin（默认）、gallery（Airi画廊本地图库）、poke（Airi Core Poke排行插画库）。画廊分类默认 AI绘图，优先按亮暗选择实际的 AI绘图亮 / AI绘图暗 分类，也可指定其他分类；亮暗模式默认 auto，按北京时间 06:00–17:59 切换亮色，其他时间暗色。无图或未安装相应插件时自动使用内置背景，无需网络。

---

## 🔐 权限说明

| 权限模式 | 说明 | 配置方式 |
| :--- | :--- | :--- |
| `all` | 所有人可使用管理命令 | 插件配置中设置 `admin_mode: all` |
| `admin` | 仅平台管理员可用 | 插件配置中设置 `admin_mode: admin` |
| `whitelist` 👈 *默认* | 仅白名单用户可用 | 在 `admin_whitelist` 中添加用户 ID 或昵称 |

> 💡 使用 `/voice.check` 可查看当前用户的权限状态

---

## 📁 文件存储说明

| 来源 | 存储位置 | 插件更新后 |
| :--- | :--- | :--- |
| 本地 `voices/` 目录 | `plugins/astrbot_plugin_airi_voice/voices/` | ⚠️ 可能被覆盖 |
| 网页上传 | `data/plugin_data/astrbot_plugin_airi_voice/extra_voices/` | ✅ 持久保存 |
| `/voice.add` 添加 | `data/plugin_data/astrbot_plugin_airi_voice/extra_voices/` | ✅ 持久保存 |

> 💡 推荐使用网页上传或 `/voice.add` 方式，确保语音文件不会因插件更新而丢失

---

<div align="center">

![](https://github.com/user-attachments/assets/a01804f7-7769-4688-9caa-4f7da2796d8d)

*配置简单，响应迅速，让互动更有趣*

</div>

---

## ❤️ 鸣谢与支持

- **框架支持**: 感谢 [AstrBot](https://github.com/Soulter/AstrBot) 提供强大且灵活的插件架构。
- **灵感来源**: 致力于让每一个机器人都拥有独特的声音。
- **热心帮助**：非常感谢[茶冰](https://github.com/ChaBingovo)对该插件的完善和改进！

### 🐛 问题反馈
遇到 Bug？有新点子？或者想分享你制作的语音包？
欢迎提交 [Issue](https://github.com/Lidure/astrbot_plugin_airi_voice/issues) 或 [Pull Request](https://github.com/Lidure/astrbot_plugin_airi_voice/pulls)！

---

<div align="center">

**Made with 💕 by [lidure](https://github.com/Lidure)**  
📅 最后更新：2026.06  
📜 遵循 MIT 协议开源

</div>

### Airi 公共图片字体

语音列表与帮助优先读取插件数据目录同级的 `airi_shared/fonts/KNMaiyuan-Regular.ttf`（荆南麦圆体，SIL OFL 1.1）。未安装共享字体时仍支持原有插件专用字体；加载失败或缺字时回退系统原字体。
