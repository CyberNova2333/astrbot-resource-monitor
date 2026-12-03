# 指南变更记录

## 2026-12-04 01:39 CST：新增真实 Python 固定情景回放与旧文档兼容

- 新增[公开离线回放](modules/public-replay.md)：构建期实际调用现有 probes / AlertState / render，原创 40 字节样例生成 4 场景、21 步；浏览器仅在本页回放，明确不实时监控、不发送通知。业务 `watch/`、`main.py`、运行依赖与原 docs snapshot 工作流没有修改。
- 完整产物包含精确源码回执、逐文件字节与 SHA-256、5 份原始许可/署名、17 条已知文档路径迁移；正式导出拒绝脏树，manual main Pages 在原检查、完整产物与真实浏览器验收后部署。元数据与双语 README 同步回放/中央文档入口。
- 文档主题修复明确 URL 优先、真实 base 与中立根偏好范围，语言菜单保留 query/hash、原路由 veto/reject 和单次 history；13 项语言行为回归在旧版 12 失败 / 1 通过，修复后全部通过并接入 docs:build；本机真实 base 下 10 组语言与桌面/手机菜单来回测试通过，query/hash、单次 history 与后退均核实。未扩修改第三方启动脚本或存储层。
- 已执行：完整 Python 266 项（261 通过、5 项因系统 Python 缺 aiohttp 跳过），包含新增 13 项回放/无网络/产物负向回归；语法检查、地址守卫通过。分支检查首次受 GnuTLS -110 阻断，保留原日志后仅使用设备既有代理重验通过（远端只有 main）。初次 diff check 发现被修改日期行的空格，已局部修正。
- 已执行真实 Edge 7 场景：桌面、390/320 手机、横屏、暗色、中英无 JavaScript；逐步对照全部固定结果，播放/暂停/重置/语言/输入展开通过，无横向溢出、页面错误、响应摘要差异或外部请求。首版截图暴露控制栏与时间线 display 被通用显隐规则覆盖，已最小修复，v3 复验及截图通过；无 JavaScript 时所有操作控件隐藏，21 步正文可读。
- 正常 pre-push 首次把 SVG 的公开 W3C 命名空间误报为部署地址，未推送或跳过钩子。按守卫原有“协议与规范”范围补齐标准主机，并将文本 `.svg` 纳入工作树扫描；标准命名空间正例、同一 SVG 的陌生 href 与伪后缀负例覆盖边界。旧实现稳定红灯后，原守卫回归 30/30 通过，完整工作树和实际未推送提交扫描均通过；其他 URL、凭据与提交历史检查未改变。
- 范围：本条记录发布前本机验证；真实公网、GitHub CI 与中央新快照尚待发布后核对。原真实宿主、DNS/TLS、通知送达、实体设备与持久化部署验收范围不由回放代替。

Synced through 7f4276c4399b6a430d7569398521c06d990961ff

## 2026-11-15 20:50 CST：全面重置文档体系并升级 Standard 源码指南

- 触发：全工作区文档重置，彻底清除此前面向主机性能监控的模板幻觉文本，并将分散在旧版 `docs/PROBES.md` 中的全部技术事实并入 `docs-site/` 与 `repo-docs/` 后移除冗余散页。
- 扩展为 Standard 包：新增 4 篇概念模块（[配置源、分层与过期降级](modules/sources-and-degraded.md)、[十项探针判据、多数共识与分块轮转](modules/probes-and-rotation.md)、[告警抑制窗口、持久化队列与人工确认](modules/alert-state-and-delivery.md)、[目标校验、响应上限与命令闸门](modules/security-and-gates.md)）及[术语表](glossary.md)，同步更新主入口、真实运行主流程、代码地图与两份审计记录。
- 纠偏与补充：依据 `main.py`、`watch/` 源码、`_conf_schema.json`、`config.example.json` 与 `tests/` 全部 20 个测试文件，补全 10 项探针全表、两级抑制键、7 天轮转覆盖、`PublicResolver` / `64 MiB` / `render.safe()` 防护边界，以及 `config.example.json` 与运行期告警键名差异说明。
- 验证：本轮运行 `validate_repo_docs.py`（Standard 模式）、`python3 tools/check-no-endpoints.py --verbose`、`python3 -m unittest discover -s tests -t . -v`、`python3 -m compileall -q tools watch main.py` 及 VitePress 站点构建。

Synced through 8777215a96373c8b67299a0ce8955469b905f37b

## 2026-10-29 22:00 CST：文档站迁移为 VitePress 默认主题

按维护任务统一切换站点工具链至 VitePress 1.6.4 默认主题并补充锁文件守卫检验；早期构建与审计基线保留作历史参照（原 Lite 范围已由本轮 Standard 重置覆盖）。
