# skills

本机 `~/.nanobot/workspace/skills/` 的镜像，38 个 skill，随 `my_researchbox_01` 分支走。

用途：换机器或重装时把这一层恢复出来，不用逐个重装。

## 恢复

```bash
rsync -a skills/ ~/.nanobot/workspace/skills/
```

恢复后还差一步登记：在目标机器的 `~/.nanobot/workspace/skills_registry.json` 里给每个 skill 写一条 `status=active`。只拷目录不登记，skill 调不起来。

## 没放进来的东西

| 路径 | 为什么不放 |
|---|---|
| `*/__pycache__/`、`*.pyc` | 编译产物 |
| `agent-self-upgrade/outputs/` | 每日回溯结果，含本机对话信号 |
| `agent-self-upgrade/state/` | 预测台账与核对记录，属运行数据 |

skill 用到的数据也不在这里：reading-log 的台账在 `reading-log/reading-log.json`，扫描结果在 `scans/`，思路轨迹在 `trajectory/`，看板数据在 `phd-board/` 之外的数据目录。

## 更新

改完本机 skill 后同步一次：

```bash
cd ~/nanobot
rsync -a --exclude '__pycache__/' --exclude '*.pyc' --exclude '.usage.log' \
  --exclude 'agent-self-upgrade/outputs/' --exclude 'agent-self-upgrade/state/' \
  ~/.nanobot/workspace/skills/ skills/
git add skills && git commit -m "chore(skills): sync" && git push
```

## 来源

一部分来自 ClawHub（humanizer、prisma-2020-review-assistant、karpathy-guidelines 等），各自目录内的 LICENSE 与插件元数据原样保留。一部分从 aristotle-bee 仓移植，一部分本机自写（org-ai-scan、reading-log、phd-board、scholar-card、grove-okr、hegel-perspective、jeff-bezos-decision、van-de-ven-perspective、weick-perspective）。

`literature-request/scripts/requests.py` 里的 Unpaywall 联系邮箱在本仓用的是 GitHub noreply 地址，本机工作副本保留原地址。
