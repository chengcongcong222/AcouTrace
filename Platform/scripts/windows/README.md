# Windows 桌面启动

双击桌面的 **NS3-BELLHOP 水声仿真平台**，等待启动窗口关闭，浏览器会自动打开工作台。已经启动时再次双击，只打开网页。关闭网页不停止后台；Windows 重启后再双击即可。

启动失败时窗口保留错误提示；日志位于 `%LOCALAPPDATA%\NS3-BELLHOP\Launcher\last-start.log`，每次启动覆盖，不累积日志。未设置 Windows 开机自启。

## 安装或恢复图标

前提：已准备好 WSL 中的可用系统，且该项目的 `Platform/.runtime/current-system.env` 指向现有部署。桌面启动器不安装依赖、不编译项目，也不恢复或删除运行数据。

在 Windows PowerShell 执行下面命令，将发行版名称、Linux 用户名和项目路径替换为本机值。安装脚本位于项目的 `Platform/scripts/windows` 中，可通过 `\\wsl.localhost\发行版\项目路径` 访问：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "\\wsl.localhost\Ubuntu-24.04\home\your-user\your-project\Platform\scripts\windows\install-desktop-shortcut.ps1" -Distribution "Ubuntu-24.04" -LinuxUser "your-user" -RepositoryRoot "/home/your-user/your-project"
```

安装器从 Windows 获取实际桌面路径，创建一个图标；小型脚本、图标及配置保存在 `%LOCALAPPDATA%\NS3-BELLHOP\Launcher`。`ExecutionPolicy Bypass` 只用于这次脚本进程，不修改系统执行策略，不需要管理员权限。

项目移位后，用新路径重新执行安装器。更新网页版本时，图标继续读取同一项目的 `current-system.env`，无需重新创建。

## 启动行为

- 明确选择安装时指定的 WSL 发行版和 Linux 用户，调用现有 `start-platform.sh start`。
- 缺少本机启动配置时停止，不回退到另一套系统或自动构建。
- 同一用户重复点击时只执行一次启动，避免并发创建服务。
- 分别检查 Linux 和 Windows 访问网页、后台就绪接口；确认就绪后打开默认浏览器。
- 部分服务异常时提示失败，不强制重启或中断已有实验。

需要停止系统时，在 WSL 项目根目录执行 `./start-platform.sh stop`。停止前先完成正在运行的实验。

维护验证可运行已安装的 `launch-platform.ps1 -NoBrowser -NonInteractive`：走同一启动与就绪检查，但不打开浏览器、失败时不等待回车。
