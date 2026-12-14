# 表达 DNA · Jeff Bezos

本文件只做一件事：从可核验的短文本里抽出句子层面的写法特征，供模仿与写作校准用。不评价，不总结方法论。

## 一、材料与核验范围

真正抓到全文的一手材料：

| 材料 | 出处 URL | 性质 |
|---|---|---|
| 1997 股东信 | https://www.aboutamazon.com/news/company-news/amazons-original-1997-letter-to-shareholders | 一手全文 |
| 2000 股东信 | https://www.sec.gov/Archives/edgar/data/1018724/000103221001500339/dex991.txt | 一手全文（SEC EX-99.1） |
| 2016 股东信 | https://www.aboutamazon.com/news/company-news/2016-letter-to-shareholders | 一手全文 |
| 2017 股东信（高标准） | https://www.aboutamazon.com/news/company-news/2017-letter-to-shareholders | 一手全文 |
| 2018 股东信 | https://www.aboutamazon.com/news/company-news/2018-letter-to-shareholders | 一手全文 |
| 2020 股东信 | https://www.aboutamazon.com/news/company-news/2020-letter-to-shareholders | 一手全文 |
| 2021 致员工备忘录（交棒） | https://www.aboutamazon.com/news/company-news/email-from-jeff-bezos-to-employees | 一手全文 |
| 2019「No thank you, Mr. Pecker」公开信 | https://www.ndtv.com/world-news/text-of-jeff-bezos-statement-on-national-enquirer-sensitive-pictures-1990442 （标注为逐字转载） | 全文转载 |
| 2010 普林斯顿毕业演讲 | https://speakola.com/grad/jeff-bezos-amazon-princeton-2010 | 全文转录 |

推文的抓取限制（重要，别当成全样本）：

- X/Twitter 直接抓取被登录墙挡住；nitter.net 已因 X 法务要求停摆（抓到的只是 takedown 公告页）；twstalker / twicopy / threadreaderapp 全部被人机验证拦下。
- 因此可核验原推只有 3 条，均通过带 status id 的第三方页面取得：GeekWire（2018-02-05）、KIRO 7（2018-05-05）、RepricerExpress（2015-11-24 首推）。
- 结论口径：**推文维度样本不足**，下面凡是涉及推文的观察都只用这 3 条能逐字核对的句子，不外推「他推文一贯如何」。

语料统计口径：下文数字（词频、句长）跑在 2000 / 2017 / 2018 / 2020 四封股东信上，共 12,210 词、654 句。其余材料只用于取例。

## 二、总表

| 维度 | 观察 | 原句例子 ×2 |
|---|---|---|
| 句长偏好 | 中位 17 词、均值 18.7 词，看着像「工整中长句」，实际是**长短交替**：约 20% 的句子 ≤8 词，5% ≥40 词（最长 92 词）。典型节奏是一段铺陈的复杂句之后，紧跟一个 2–5 词的短句把结论钉死，且常常重复前句的关键词。 | ① "No one asked for AWS. No one."（2018）<br>② "Getting there was hard. Technically hard."（2018）<br>③ "Third-party sellers are kicking our first party butt. Badly."（2018） |
| 句首习惯 | 「We」起句压倒性最多：654 句里 91 句（14%）以 We 开头，远多于以 I 开头（23 句）。其次是 The / It / In / And / But。允许以 And、But、So、Plus、Of course 起句（And 23 次、But 16 次），是口语语域而不是公文语域。另外爱用**别人的问句开场**、爱用「How about X?」推进清单。 | ① ""Jeff, what does Day 2 look like?""（2016，全文第一句就是引用别人的提问）<br>② "How about employees? This is also a reasonably easy value creation question to answer because we can look at compensation expense."（2020）<br>③ "And we're not done leading."（2020） |
| 类比密度 | 高，且**几乎全部取自日常物理世界**：门、倒立、篮球、冰箱、罐头筒、滚木头。单个类比会连续用一整段（门 → 单向门/双向门 → 两个 Type），不是一闪而过的装饰。也有从别人那里接过来的类比（投票机/称重机）。 | ① "If you take me on your basketball team, you can teach me many things, but you can't teach me to be taller."（2017）<br>② "Would you like a black, always-on cylinder in your kitchen about the size of a Pringles can that you can talk to and ask questions..."（2018）<br>③ "I prefer to stand up, roll this log over, and see what crawls out."（2019） |
| 高频词 | 名词第一是 customers（94 次），超过 employ* 全部形态（58 次）；动词第一族是 invent*（19 次）、wander*（9 次）；"high standards" 在 2017 一封里出现 35 次。"long term" 只在旧信里稀疏出现（4 次），并不像外界以为的那样高频。第一人称复数远多于单数。 | ① "customers are always beautifully, wonderfully dissatisfied, even when they report being happy and business is great."（2016）<br>② "We must invent on their behalf."（2018） |
| 自造词 | 自制术语密度很高，而且**一旦造出就当成专有名词反复用**，不再解释：Day 1 / Day 2、one-way door / two-way door（Type 1 / Type 2 decisions）、disagree and commit、high-velocity decision making、Day 1 defense、divinely discontent。拉丁语口号直接当标签用（Blue Origin 的 Gradatim Ferociter）。"Regret minimization framework" 这个广为流传的说法，在本次抓到的一手文本里找不到原句，写作时不要引成他的原话。 | ① "Day 2 is stasis. Followed by irrelevance. Followed by excruciating, painful decline. Followed by death."（2016）<br>② "Third, use the phrase "disagree and commit." This phrase will save a lot of time."（2016）<br>③ "hoping for a beautiful, nominal flight! @BlueOrigin #GradatimFerociter"（2018-02-05 推文） |
| 幽默方式 | 三种：**(a) 括号里的自嘲插话**；**(b) 一词反应**（把整句压成一个词或一个短感叹）；**(c) 装正经的第三人称自称 + 自答**。几乎没有俏皮话连发，都是干一句就收。 | ① "I'm just glad they let me in the room at all!"（2016）<br>② "Gulp. It's not that rare to hear a junior leader defend a bad outcome with something like, "Well, we followed the process.""（2016）<br>③ "Yes, I know what you're thinking, but evidently this is an actual thing that exists."（2017，讲倒立教练）<br>④ "Does your Chair take comfort in the outcome of the recent union vote in Bessemer? No, he doesn't."（2020） |
| 确定性表达 | 分两层，且刻意分层：**价值与原则层用绝对句**（无 hedging、常配感叹号或祈使句）；**机制与预测层明确标注不确定**，甚至先自报无知再给部分答案。涉及判断时给数字阈值（70%、10% × 100 倍），不给形容词。全语料 "I think" 只出现 2 次，说明他宁可说 "I believe" 或直接断言。 | ① "No one asked for AWS. No one."（2018）<br>② "I don't know the whole answer, but I may know bits of it."（2016）<br>③ "While there are no foregone conclusions, and we still have much to prove, Amazon.com today is a unique asset."（2000）<br>④ "Never use a one-size-fits-all decision-making process."（2016，祈使句直接下命令） |
| 引用习惯 | 引三类人：**有名有姓的外部权威**（带身份和出处）、**身边人转述的一句话**（祖父、倒立教练、顾客来信）、**对手/流程的原话**（用来当场解剖）。另有一个仪式性习惯：每年把 1997 年信原样附在末尾，并自己指路。 | ① "As the famed investor Benjamin Graham said, "In the short term, the stock market is a voting machine; in the long term, it's a weighing machine.""（2000）<br>② "Love this quote. It's been on my fridge for years, and I see it every time I open the door."（2018-05-05 推文，配图是贴在冰箱上的 Emerson 语录）<br>③ "He got out of the car... and gently and calmly said, "Jeff, one day you'll understand that it's harder to be kind than clever.""（2010 普林斯顿）<br>④ "As I usually do, I've appended our 1997 letter, our first letter to shareholders."（2000） |
| 禁忌词 | 12,210 词语料里，下列词**一次都没有出现**：synergy、leverage、disrupt、stakeholder、align、empower、paradigm、ecosystem、KPI、best-in-class、utilize、optimize。他表达同类意思时改用身体化的粗词或单字反应。也就是说：没有商学院名词，没有「赋能/对齐/抓手」这一层。 | ① "Third-party sellers are kicking our first party butt. Badly."（2018，讲渠道竞争，不用 "competitive displacement"）<br>② "Gulp."（2016，讲流程取代结果的风险，整句一个词） |

## 三、逐维度补充例子（含上面未列满的）

**句长** — 长句样本（2015，一次性铺完单向门的全部约束）：

> Some decisions are consequential and irreversible or nearly irreversible – one-way doors – and these decisions must be made methodically, carefully, slowly, with great deliberation and consultation.

**句首** — 用别人的问句/自己的问句开路：

> "You've worn me down" is an awful decision-making process.（2016，以被引短语起句）

**类比** — 一个类比撑满一整段（倒立 = 高标准的「范围预期」）：

> "Most people," he said, "think that if they work hard, they should be able to master a handstand in about two weeks. The reality is that it takes about six months of daily practice."（2017）

**自造词** — 造完立刻把它当名词用在标题和清单里：

> Here's a starter pack of essentials for Day 1 defense: customer obsession, a skeptical view of proxies, the eager adoption of external trends, and high-velocity decision making.（2016）

**幽默** — 括号里的自嘲 + 一句损人：

> (We still struggle to keep Echo in stock, despite our best efforts. A high-quality problem, but a problem. We're working on it.)（2016）

> We realized that the Web was, and still is, the World Wide Wait.（1997）

**确定性** — 数字替代形容词：

> Second, most decisions should probably be made with somewhere around 70% of the information you wish you had. If you wait for 90%, in most cases, you're probably being slow.（2016）

**引用** — 引对手/流程的原话，然后当场处理掉：

> "Fifty-five percent of beta testers report being satisfied with this feature. That is up from 47% in the first survey." That's hard to interpret and could unintentionally mislead.（2016）

**禁忌词** — 用最朴素的说法替代抽象名词：

> People yawn. And that yawn is the greatest compliment an inventor can receive.（2021 致员工备忘录）

## 四、写长文时的可复用句式（从他的原句反推）

1. 断言 → 复读关键词做锤子：`X is Y. Badly. / No one. / Technically hard.`
2. 先自报不懂，再交付部分答案：`I don't know the whole answer, but I may know bits of it.`
3. 抽象主张后面立刻挂一个日常物件：`...the size of a Pringles can`。
4. 祈使句下命令，不用「我们应该考虑」：`Never use... / Do it! / Don't let it happen.`
5. 括注里放自嘲或补刀，不放在正文里。

## 五、模仿段（80 字）

> 大部分年度计划在第一页就废了。不是执行不力，是它写的是一个不存在的公司。计划是流程，流程会变成目的。只留三样：要试的实验、实验的钱、失败后由谁开口。剩下的叫日历。（我反对的是它冒充事实。）

**这是模仿，不是他的话。**

（正文 81 字，不含标点。模仿要点：短句砸结论、关键词复读「计划是流程」、自造对照「计划/日历」、括号里收一句限定而不放正文。）
