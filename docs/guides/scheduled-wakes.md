# 定时唤醒

> 读者：新用户 / 高级用户 ｜ 前置：有一个想让它在固定时刻自己跑的任务。
> 目标：给任务加「到点自动投递一条消息」，并理解等待裁决门与不置顶。

## 界面

1. 打开任务，点头部「唤醒」徽标（或 rail 的「定时」入口）→ 定时任务页。
2. 新建：目标会话、触发方式（**单次** `at` / **间隔** `every` / **cron** 5 段）、标签、投递的 prompt、次数上限（默认 20）。
3. 保存后在任务头看到「N 分钟后唤醒」；到点平台向该任务投递一条以【定时唤醒 开头的消息，agent 像收到你的消息一样跑一轮。

## CLI

```bash
# 每天 20:00 向会话 <sid> 投递巡检指令
helmopc-web schedule add --sid <sid> --cron "0 20 * * *" --label "每日巡检" --max-fires 30 --prompt "只读巡检：服务状态、错误日志、磁盘，列出问题不要修改"
# 90 分钟后单次提醒
helmopc-web schedule add --sid <sid> --in 90m --label "回看结果" --prompt "回看上一个回合的产物，给出结论"
helmopc-web schedule list / pause <id> / resume <id> / del <id>
```

`--kind new_session` 到点新建会话（可带 `--title/--profile/--engine`）；`--replace-same-label` 防重跑堆积。API：`POST /api/sessions/{sid}/schedules`。

## 预期结果

到点后任务里出现「【定时唤醒 N/M】…」用户消息，随后是 agent 回复；任务列表里它会按「最近动作」顶上来——**不想被顶**：右键该任务勾「定时唤醒不置顶」（移入「定时任务」分类也会自动开）。

## 等待裁决门（必须知道）

agent 回复以【等待用户裁决】收尾 → 平台**自动暂停该任务全部唤醒**（防止 15 分钟后又被拽回循环），直到你回话：在任务里回一句，或在首页「待确认」答复（答复送回任务即恢复）。`schedule list` 里看到 `paused` 就是这个原因。

## 已结束的定时任务

`done` 不是终态：改字段或点「再次启用」即重开（cron 重算下次时刻；间隔立即跑第一次；单次过期会 400 防误补投）。保留期默认 90 天（`run.done_job_retain_days`，0 = 不清）。
