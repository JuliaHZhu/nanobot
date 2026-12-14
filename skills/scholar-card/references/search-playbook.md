# 学者搜索策略（固定版，2026-12-10 实测）

这份文件管一件事：拿到一个姓名，按什么顺序、用什么工具、花多久、什么时候停。

## 0 工具栈（已装好，直接调）

| 工具 | 用途 | 怎么调 |
|---|---|---|
| `~/.local/bin/cfx` | 反检测 headless 浏览器（camoufox-cli 0.8.0），用于官网、编委页、会议 program | 绝对路径调用，不依赖 PATH |
| `curl` | 快速探测可达性与响应时间，不下 JS | `curl -s -o /dev/null -m 25 -w "%{http_code} %{time_total}\n" URL` |
| Crossref | 文章清单、卷期页、DOI 核验 | `skills/reading-log/scripts/xref_scan.py` 或 `curl api.crossref.org/works/<DOI>` |
| ORCID | 身份确认、机构、完整发表清单 | `curl -H "Accept: application/json" https://pub.orcid.org/v3.0/expanded-search/?q=family-name:X` |
| 内置 `web_search` / `web_fetch` | 找官网入口、找编委页、快速读一页静态 HTML | 工具调用，无需 shell |

`cfx` 是个包装脚本，做的事只有一件：把无 sudo 环境下缺的 GTK/X11/ALSA 库补进 `LD_LIBRARY_PATH`（解包在 `~/camoufox-libs/root/`）。换机器重建的办法写在文件末尾。

浏览器命令速查在 `references/camoufox-cheatsheet.md`（`cfx skill` 的原样输出，406 行，需要时读）。

## 1 铁律：先 API，后浏览器

顺序不可换。理由只有一个：API 五秒出结构化结果，浏览器一页三到三十秒且随时改版。

| 步 | 做什么 | 预计 |
|---|---|---|
| 1 | Crossref 拉文章清单，看年份跨度、期刊、共同作者 | 10 秒 |
| 2 | ORCID 确认这个人是谁（同名排重）、拿机构与完整清单 | 5 秒 |
| 3 | 官网抓职称、学位、研究中心、邮箱、CV | 3–10 秒/页 |
| 4 | 编委页 / 会议 program 确认圈子位置 | 3–10 秒/页 |
| 5 | 学位论文致谢（CNKI / ProQuest）找师承 | 人工，5–10 分钟 |
| 6 | 基金（基金委 / CORDIS / UKRI） | 3–10 秒/页，多为 SPA |

步 1–2 没跑完就开浏览器，等于先去翻书架再查目录。

## 2 官网六步（每次一样）

```bash
# ① 进学院师资目录
~/.local/bin/cfx --tab p1 open "https://<学院域名>/faculty"
~/.local/bin/cfx --tab p1 snapshot -i | grep -iE "directory|staff|people"

# ② 进目录页，列出人名（SPA 要给 3 秒）
~/.local/bin/cfx --tab p1 open "<目录页 URL>"
~/.local/bin/cfx --tab p1 wait 3000
~/.local/bin/cfx --tab p1 snapshot -i | grep -E 'link "[A-Z][a-z]+ [A-Z]'

# ③ 点进个人页（ref 从上一行拿）
~/.local/bin/cfx --tab p1 click @e63
~/.local/bin/cfx --tab p1 url          # 记下 URL，写进事实层

# ④ 抓正文（比 text body 干净，去掉了 iframe 与导航）
~/.local/bin/cfx --tab p1 eval "document.body.innerText.replace(/\n{2,}/g,'\n').trim().slice(0,1500)"

# ⑤ 有 CV PDF 就下，没有就算
~/.local/bin/cfx --tab p1 eval "Array.from(document.querySelectorAll('a')).filter(a=>/\.pdf$/i.test(a.href)).map(a=>a.href).join('\n')"

# ⑥ 关 tab（最后一张 tab 关了 daemon 自己退）
~/.local/bin/cfx --tab p1 close
```

一次抓一页，抓完立刻把结论写进卡的「事实」段，带 `〔官网：URL／YYYY-MM-DD〕`。不要先攒十页再整理，浏览器一关就忘了哪句来自哪页。

## 3 今天实测的站点能力

| 站点 | 结果 | 实测 | 结论 |
|---|---|---|---|
| ORCID 个人页 | ✅ 可用 | 0.27s，67 KB 静态 | 步 2 首选 |
| 商学院官网（IÉSEG） | ✅ 可用 | 3.4s；个人页一次拿到职称、两个博士学位与年份、所属 track、研究中心、邮箱 | 步 3 主路 |
| NSFC 大数据门户 `kd.nsfc.cn` | ⚠ 需等 JS | 首屏只 1087 字节；`open` 报 30s 超时但标题能拿到 | `open` → `wait 5000` → `snapshot -i` |
| LetPub 基金库 | ❌ 不可用 | `curl` 25 秒未下完 131 KB；浏览器 goto 超时两次 | 放弃，改基金委官网 + 单位科研处公示 |
| Google Scholar 作者搜索 | ❌ 不可用 | 直接 302 到 `accounts.google.com` 登录页 | 不碰。作者计量改用 ORCID + Crossref |

## 4 抓不到时怎么办（对照表）

| 想要 | 抓不到时的替代 | 不允许的做法 |
|---|---|---|
| h-index、被引数 | Semantic Scholar API（`api.semanticscholar.org/graph/v1/author/search`） | 拿引用数当圈内地位判断依据 |
| 完整发表清单 | ORCID works → Crossref 补齐卷期页 | 拿 Google Scholar 首页当清单 |
| 师承 | 学位论文致谢（CNKI / ProQuest）→ 各篇 acknowledgements | 拿「师从某学派」这种二手说法 |
| 在研基金 | 基金委官网、单位科研处公示、CORDIS、UKRI Gateway | 拿 LetPub 缓存当立项证据 |
| 编委任期 | 期刊 editorial board 页（常有历史存档） | 拿「好像是编委」写进卡 |

遇到 403、验证码、登录墙：停。记一行「站点拒绝，待人工」，不绕。

## 5 时间预算与停手条件

| 项 | 上限 | 超了怎么办 |
|---|---|---|
| 单个 A 档学者 | 40 分钟 | 剩什么记「待核」，下次带问 |
| 官网页面 | 3 页（目录、个人页、CV） | 第 4 页起必须先回答「这一页能改我哪个行动」 |
| 单页加载 | 30 秒 | 换 curl 试一次；仍不行就记「站点慢/拒绝」 |
| 同一字段 | 换 2 个来源 | 还没有就留空，空白进盲区清单 |

## 6 判据与验证

判据三条：

1. 每条进「事实」的官网信息，带完整 URL 与抓取日期。
2. 同名排重做过：至少有一条证据（ORCID、机构、研究主题）能把这人和同名者分开。
3. 抓不到的不写进「事实」，写进「待核」。

验证一条命令：

```bash
~/.local/bin/cfx open "https://www.ieseg.fr/en/faculty-and-research/academic-staff/faculty-directory/" \
  && ~/.local/bin/cfx wait 3000 \
  && ~/.local/bin/cfx snapshot -i | grep -cE 'link "[A-Z][a-z]+ [A-Z]'
```

输出大于 10，说明目录页可读、人名可枚举，整条链路是通的。

## 7 礼貌与边界

- 同站请求间隔 ≥ 2 秒，一人最多 5 页。
- 不登录任何站点，不用他人账号。
- 不绕验证码，不伪造身份。
- 只抓公开页面：师资页、编委页、会议 program、基金公示。个人社交账号、家庭成员、住址、健康不抓，这是卡片红线，也是这一步的边界。

## 8 换机器怎么重建（无 sudo）

```bash
# 1 浏览器本体（约 1.3 GB）
export PATH=$HOME/.local/node/bin:$PATH
npm i -g camoufox-cli && camoufox-cli install

# 2 系统库：递归下载 GTK 依赖，解包到家里，不走 apt install
mkdir -p ~/camoufox-libs/{debs,root} && cd ~/camoufox-libs/debs
PKGS=$(apt-cache depends --recurse --no-recommends --no-suggests \
  --no-conflicts --no-breaks --no-replaces --no-enhances libgtk-3-0t64 \
  | grep -E '^\w' | sed 's/<[^>]*>//g' | sort -u | tr '\n' ' ')
apt-get download $PKGS libasound2t64 libgbm1 libdrm2 libglvnd0 libx11-xcb1
cd .. && for d in debs/*.deb; do dpkg-deb -x "$d" root/; done
rm -rf debs

# 3 写包装脚本 ~/.local/bin/cfx（内容见本文件第 0 节说明）
```

`~/.local/bin` 不在 PATH，所以一律用绝对路径调用。

## 9 评估过但没装的第三方 skill（2026-12-10）

ClawHub 上「google scholar」「scholar research」类的包，扫了一圈，结论是不装：

| 类型 | 代表 | 不装的理由 |
|---|---|---|
| Google Scholar API 包装 | `justserpapi-google-scholar-*`、`dataify-google-scholar` | 要第三方 key，按次计费；而 GS 本身今天测下来直接跳登录，包也拿不到东西 |
| 学者聚合检索 | `scholar-research`、`academic-research-hub` | 0 安装、无维护记录，装进来是给自己加不确定性 |
| 通用浏览器自动化 | `agent-browser`（84k 安装） | 功能与 camoufox-cli 重叠；camoufox 有反指纹，访问学校官网更稳 |

现有组合（camoufox-cli + 内置 web_search/web_fetch + Crossref/ORCID API）已经覆盖了六组字段的全部公开来源。再加一层包装只会多一个故障点。
