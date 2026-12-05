# zh-sync：Melo 中文版自动跟随上游

`zh-main` 分支 = 上游 [aarush-io/melo](https://github.com/aarush-io/melo) `main` + 社区多语言（上游 PR #16）+ 简体中文（`values-zh-rCN`）+ 繁體中文（`values-zh-rTW`）。
手机上装的是本仓库 Release 里的签名 APK，App 自带的「检查更新」读的是本仓库（构建时 `-PmeloUpdateRepository=augustlies/melo`），所以每次这里发新 Release，手机就会提示更新。

## 每天发生什么

| 时间 (北京时间) | 在哪 | 做什么 |
|---|---|---|
| 04:00 | 同步机（当前：titan 的 cron） | `zh-sync/daily-sync.sh`：合并上游 `main` → 只翻译缺失/英文改过的中文条目 → 校验 → 单测 → 推送 `zh-main` |
| 推送后 | GitHub Actions `zh release` | 上游 `versionName` 变了才构建签名 APK 并发 Release（tag `v<上游版本>.<N>`） |
| 07:30 | GitHub Actions `zh release`（定时） | 看门狗：`zh-main` 落后上游超过 2 天就开 issue「zh-main 落后上游」，跟上后自动关闭 |

- 合并冲突：同步脚本放弃这次合并、什么都不推（不会硬发版），退出码 2；两天后看门狗开 issue。
- 测试失败：不推送，退出码 3，第二天重试。
- 有条目翻译失败（占位符不对、夹简体字等）：其余照常推，失败的保持英文，下次再译。

## 版本号规则

- Release tag / APK `versionName`：`<上游 versionName>.<N>`，如上游 1.4.1 → `v1.4.1.1`。App 的版本比较按数字逐段比，`1.4.1.1 > 1.4.1`，上游出 1.4.2 后 `1.4.2.1 > 1.4.1.x`。
- `versionCode` = 上游 versionCode × 100 + N。
- 同一个上游版本只自动发一次；要重发（比如修了翻译）：Actions → zh release → Run workflow，勾 `force`，得到 `.2`、`.3`…
- APK 资产名 `Melo-v<版本>.apk`，这是 App 更新器要找的名字。

## 翻译工具 `zh_i18n.py`

```
python3 zh-sync/zh_i18n.py status     # 缺多少、哪些英文改过
python3 zh-sync/zh_i18n.py sync       # 翻译需要的条目并重写中文文件（需要 XINGCHI_API_KEY）
python3 zh-sync/zh_i18n.py check      # 只校验
```

- 英文 `app/src/main/res/values/*strings*.xml` 是基准。中文文件与英文文件一一对应、同顺序；英文删掉的键中文也删；`translatable="false"` 不进中文；字体证书数组原样复制。
- `state.json` 记每条中文是按哪一版英文翻的（英文哈希），英文一改就重译。
- 翻译用 Codex CLI（`codex-config.toml`：星驰 `gpt-6.1-sol`，`wire_api = "responses"`，关掉工具/联网），每批 ≤60 条一次 `codex exec`，最多 8 个并行，失败的再试一轮。只能用这个模型；星驰只放行编程客户端，所以必须走 Codex CLI，不能直接 HTTP。
- 提示词与术语表：`prompt-zh-rCN.md`、`prompt-zh-rTW.md`（繁中会附上同批简中译文作参考，但要求台湾用语）。
- 校验：占位符多重集合与英文一致、XML 可解析、引号已转义、无裸 `&`、禁用词（简中：图书馆/洗牌/收音机/无线电；繁中另含大陆用语）、繁中不得出现简体字。

## 当前同步机（titan）的布置

- 专用克隆：`/root/melo-zh-sync`（`origin` = `git@github.com:augustlies/melo.git`，`upstream` = `https://github.com/aarush-io/melo.git`），`local.properties` 指向 Android SDK。
- 推送凭据：仓库 Deploy key「titan-melo-zh-sync」（读写，只限本仓库），私钥 `/root/.ssh/melo_deploy`，只在 titan 上。
- cron：`0 20 * * *`（UTC，= 北京 04:00）运行 `/root/zhsync-cron.sh`，它从本机 Pi 配置读出星驰 key 放进环境变量后调用 `daily-sync.sh`。日志：`/root/zhsync-logs/<时间>/`。
- 签名不在同步机上做：keystore 只在 GitHub Actions secrets（`MELO_KEYSTORE_B64`、`MELO_KEYSTORE_PASSWORD`）和主人自己的私密备份里。

## titan 删机后：迁移到 GitHub Actions 定时任务

1. 决定是否同意把星驰 key 放进本仓库的 Actions secret（这是迁移的前提；不同意就换一台常开的机器照上一节布置）。同意的话，在 仓库 Settings → Secrets and variables → Actions 新建 `XINGCHI_API_KEY`。
2. 把 `zh-sync/actions-sync.yml.example` 复制成 `.github/workflows/zh-sync.yml`，提交到默认分支（定时任务只在默认分支上跑；本仓库默认分支设为 `zh-main`）。
3. 工作流里用 `GITHUB_TOKEN` 推送，`GITHUB_TOKEN` 推送的提交不会再触发 `zh release`，所以示例工作流在推送后用 `gh workflow run "zh release" --ref zh-main` 显式触发一次（`workflow_dispatch`，不勾 force 时同一上游版本不会重复发版）。
4. 在仓库 Settings → Deploy keys 删掉「titan-melo-zh-sync」，删掉 titan 上的 cron。
5. 手动 Run workflow 一次 `zh sync`，确认日志里合并、翻译、测试、推送都正常。
