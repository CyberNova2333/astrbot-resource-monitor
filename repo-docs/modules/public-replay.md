# 公开离线回放：从固定输入到告警文本

[公开回放](https://astrbot-resource-monitor.cbnv.me/) 展示真实 Python 判据如何从固定样例得到窗口、抑制、静音与恢复结论。所有结果在构建时生成；浏览器只选择和播放已经生成的步骤，不访问样例地址、不实时监控，也不发送通知。它不替代 [AstrBot 部署与配置说明](https://docs.cbnv.me/astrbot-resource-monitor/docs/)。

## 一次回放怎样产生

`demo/generate.py` 提供原创 40 字节、3 个分块和固定 UTC 时钟，调用现有 `watch.probes.probe_chunk` / `probe_manifest`、`AlertState.ingest` 与 `watch.render`。固定客户端只接受预置的 `example.test` 路由，未知路由、流式请求与超出响应预算都直接失败。命令行构建另装 Python audit hook，拒绝 DNS、网络连接、绑定和发包。没有调用 `Monitor`、TLS 探针、AstrBot 宿主、消息适配器或状态文件读写。

场景中的 2/3 失败窗口、连续 2 轮恢复和 10 ms 响应耗时都是明确标出的固定输入，不会成为插件运行时的默认配置。真实插件仍由部署配置提供判据。回放不累计真实线路覆盖率，不证明实际通知已送达。

| 固定场景 | 用户能检查的机制 | 输出边界 |
| --- | --- | --- |
| 分块内容错误 | 两轮失败才告警；无效清单产生 unknown；两次成功确认恢复 | unknown 不被当作健康，不改写既有故障窗口 |
| Range 被忽略 | HTTP 200 返回整包仍违反分块契约；206 恢复 | 不把成功状态码等同于内容正确 |
| 清单故障抑制 | 先处理清单，记录但抑制其下游分块通知；上游恢复后解除抑制 | 只抑制通知，保留故障状态 |
| 维护静音 | 静音期间继续推进状态，解除静音后下一轮产生告警 | 仅渲染文本，永不提交消息 |

`replay-data.json` 保留每步固定输入、实际请求参数、原始探针结果、状态窗口、通知对象与真实渲染文本。界面支持场景切换、单步、播放/暂停、重置和中英文说明。Python 输出保持原文；翻译的解释不会改写判据。页面状态只存在当前页面，刷新从头开始；切到后台自动暂停。禁用 JavaScript 后，21 步的输入、状态和消息仍以静态 HTML 展示。

## 源码、许可与完整产物

`tools/build_public_demo.py` 在新建的仓库外目录生成完整站点。正式构建拒绝脏工作树及非当前 HEAD 的来源 SHA；本机评审必须显式使用 `--review`，回执标记 `testBuild: true`，默认发布校验拒绝它。

`demo-info.json` 记录精确来源提交、固定数据摘要及核心输入文件摘要；`asset-manifest.json` 逐文件记录路径、字节数与 SHA-256。校验器核对完整路径集合、原始许可字节、固定域名、实际核心再生成结果、HTML 和脚本；修改后重新计算文件摘要也不能使域名、脚本、样例或许可篡改通过。SHA-256 绑定产物完整性，探针里的 MD5 继续使用被模拟客户端的分块判据，两者职责不同。

界面和固定样例是本项目原创材料，按项目 AGPL-3.0-only 与附加条款提供。回放不捆绑第三方运行期脚本、字体、Python 包或二进制资产。站点提供 5 份完整许可/署名材料和精确对应源码链接，既有文档主题的第三方许可继续按原文档构建流程保留。

```sh
python3 tools/build_public_demo.py build --output /tmp/astrbot-replay-review --source-commit "$(git rev-parse HEAD)" --review
python3 tools/build_public_demo.py verify --output /tmp/astrbot-replay-review --source-commit "$(git rev-parse HEAD)" --review
python3 -m unittest tests.test_public_demo -v
```

输出目录必须尚不存在且位于源码树之外。复验应新建输出目录，不覆盖仍在使用的产物。

## 发布与旧文档

原 `.github/workflows/docs-pages.yml` 继续仅向中央站移交经批准的文档快照。新增 `demo-pages.yml` 仅手动、仅 main 运行，保留原地址/分支守卫、全量离线测试、HTTP 连接层回归；通过构建校验与真实浏览器验收后上传整个 Pages 产物。构建前和部署前均核对远端 main，拒绝发布已经落后的来源。原源检查工作流继续独立运行。

根路径成为回放入口；原源码中实际存在的 `/docs/`、`/api-reference/`、`/en/` 及对应文档页映射到中央同内容路径。重定向有固定 canonical 与可点击退路；JavaScript 开启时原样保留 query/hash，关闭时可通过固定链接进入对应页，但不能动态复制 query/hash。未知路径保持 404，不猜测文档目的地。

文档语言只在真实 base 内的中立根入口根据偏好选择。明确中英路径优先；监听按真实 base 同步，语言菜单仅为同项目对等页面补回遗漏查询，保留目标锚点、显式查询、原路由钩子与单次 history。普通导航、外链及 base 外路径保持原语义。

## 验证入口与限制

原完整检查、`tests/test_public_demo.py`、文档语言测试与文档构建共同覆盖生成和导航契约。`tools/test_public_demo_browser.mjs` 用真实浏览器核对 1440、390、320、横屏、暗色以及中英无 JavaScript 页面，逐步对照真实 Python 数据、检查响应摘要、页面错误和外部请求；接受现有的 `PLAYWRIGHT_MODULE` 和可选 `BROWSER_EXECUTABLE` 环境入口，不向源码树安装浏览器依赖。

实际公网发布还需对照 GitHub 精确 run/head 与 artifact 摘要、固定站点各文件、旧文档最终落点和中央快照。回放验收不证明真实设备、网络、AstrBot 宿主或 QQ 官方适配器已通过部署验收。

证据状态：机制依据当前源码；具体执行结果与尚未发布范围见[变更记录](../change-log.md)。
