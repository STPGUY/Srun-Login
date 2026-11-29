# AGENTS.md - srun-login

## 命令
- 安装运行时依赖：`pip install -r requirements.txt`；项目未声明 dev/test 依赖。
- 运行应用：先创建本地 `auth.json`，再执行 `python login.py`；`auth.json` 缺失或格式无效时 `login.py` 会 `exit(-1)`。
- 运行全部测试：`python -m unittest tests/test_login.py`。
- 运行单个测试类/方法：`python -m unittest tests.test_login.TestUtils` 或 `python -m unittest tests.test_login.TestUtils.test_md5_hash`。
- 项目未提交 lint/格式化配置；`ruff check .` 仅在本地已安装 Ruff 时可用。

## 运行时配置与密钥
- `auth.json` 是本地凭据文件，格式为 JSON 数组，每个元素为 `{"username": "...", "password": "..."}`；不得读取、打印、提交或写入补丁。
- `.gitignore` 已忽略 `*.log`、`.ruff_cache/`、`.python-path` 与 `auth.json`；`auth.json` 已从版本控制移除，切勿重新 `git add`。
- `login.py` 会将 DEBUG 级别日志写入 `srun_login.log`，并向 stdout 输出 INFO 级别。

## 架构
- 单一入口：`login.py`。
- `Manager` 继承 `requests.Session`，负责探测可用 host、获取 IP、challenge/token、login/logout/check 请求以及重试适配器。
- `utils/base.py`、`utils/hash.py`、`utils/xencode.py` 实现 srun 协议编码，对应 `tests/test_login.py` 中的离线测试；不要用标准 base64/hash 行为替换。
- `utils/device.py` 提供登录时随机选取的伪 OS / name 对。

## 调度与登录流程
- `main()` 创建一个 `Manager`，立即执行一次 `network_check`，随后启动 `BlockingScheduler`。
- 校园网约 01:30 踢下线；调度围绕该时间点优化，常量集中在 `login.py` 顶部（`KICK_OFF_HOUR`/`KICK_OFF_MINUTE`/`BURST_START_MINUTE`/`BURST_END_MINUTE`/`WATCH_END_MINUTE`/`BURST_INTERVAL_SECONDS`/`WATCH_INTERVAL_SECONDS`）。
- 调度策略：
  - 低峰期每 15 分钟执行一次 `quarterly_check`（对齐整点/15/30/45 分），高峰窗口 `01:29`-`01:45` 内跳过，避免与高频检查冲突。
  - `01:29` 启动每 10 秒一次的 `network_check`（快速恢复窗口）。
  - `01:36` 同 job id 切换为每 60 秒一次（观察窗口）。
  - `01:45` 停止窗口检测。
- 遇到 BAS/Nas 错误时，`login()` 会递增 `acid`，上限 `max_ac_id = 10`。
- 凭据错误或账号被禁用（4xx 类失败）会触发 `network_check()` 从 `auth.json` 中随机切换账号重试。
- 检测到非 `ok` 时，`network_check()` 会先清空 `manager.ip`，再走登录流程，避免旧缓存 IP 触发登录失败。

## 工作流注意事项
- 网络相关方法访问 HDU/srun 端点；离线验证请使用 `tests/test_login.py` 中的协议工具测试。
- 保持改动最小：仓库为单一自动化脚本加协议工具，不是可打包的应用。
- Windows 开机自启依赖 `start_wifi.bat`，默认使用 `PATH` 中的 `python`；若本地 `.python-path` 存在则读取其首行作为解释器路径。部署时需确保解释器可用且已安装运行时依赖。