# MonoCruise 简体中文汉化版

> 本项目是社区维护的**非官方简体中文汉化版**，基于
> [luuukske/MonoCruise](https://github.com/luuukske/MonoCruise) `v1.1.3`
>（提交 `4f4d1952f6eeadf7d7fd7cf85e0a4f10658734f9`）制作。
> 原项目作者为 Lukas Deschryver。本仓库不代表原项目官方，也不声称获得原作者背书。

## 下载与安装

安装包发布在本仓库的 [Releases](https://github.com/x-114514/MonoCruise-zh-CN/releases/latest)。

运行 `MonoCruise.installer.zh-CN.exe` 后：

MonoCruise 尚未进行代码签名，因此 Windows 可能显示“Windows 已保护你的电脑”。点击 **更多信息**，然后点击 **仍要运行**。部分杀毒软件也会标记未签名的应用；这是误报，完整源代码位于本页面。

1. 安装向导可以选择安装文件夹。
2. 可以按需创建桌面快捷方式。
3. 可以勾选在 ETS2/ATS 运行时自动启动 MonoCruise。
4. 完成后从开始菜单或桌面快捷方式运行 MonoCruise。

本汉化版沿用 MonoCruise 的安装目录和配置位置。升级原有 `v1.1.3` 安装时，
`config.json`、日志和驾驶设置会保留。

为保证简体中文翻译不会被官方英文更新覆盖，本汉化版锁定在 `1.1.3`，
并停用了官方自动更新。需要升级时，请手动下载并安装后续汉化包。

## 使用方法

### 首次启动

- 第一次打开会提示“支持汉化维护”按钮的位置和自动更新停用原因。
- 在设置顶部选择 `简体中文` 或 `English`；切换语言后需要重启 MonoCruise。
- 在“输入设备”中连接踏板，并按提示依次踩下刹车和油门。

### 绑定巡航按键

在“设置 → 巡航控制”中：

- 直接点击“组合”左侧的深色框，记录一个普通输入。
- 点击“组合”，同时按住 2–3 个输入，稳定按住约 80 毫秒后全部松开即可保存。
- 可以混用键盘、方向盘/手柄按钮、方向帽和 HID 按钮，也可以跨设备组合。
- 按 `Esc` 或再次点击“组合”可以取消。
- 组合输入仍会正常传给游戏；若与游戏内组合重叠，两边可能同时响应。
- 不同动作可以共用任意输入。例如 `A+B` 绑定启动、`A+C` 绑定加速时，按住
  `A+B+C` 会同时满足两个组合并分别触发。共享输入不会清除其他动作的绑定。

### 更新说明

设置中的“更新”会打开汉化版更新说明，不会下载或安装官方英文包。

### 雨刮器冲突修复

汉化版内置的 `scs_sdk_controller.dll` 已修正控制标识冲突，不会再覆盖 ETS2
原生雨刮器设置。应用启动时会自动将游戏目录中的旧插件替换为修正版；若游戏
正在运行，请退出游戏后在 MonoCruise 中重新安装 SDK。

## 支持汉化维护

可以在应用设置最底部点击“支持汉化维护”，或在下方扫描二维码。支持完全自愿，
不影响任何功能；此收款码用于汉化维护，不是原项目作者的 Patreon。

<p align="center">
  <img src="ui/main_window/assets/support_translation_qr.png"
       alt="支持 MonoCruise 简体中文汉化维护"
       width="280">
</p>

## 从源码构建

本项目保留完整源码和测试。Windows 上可使用 Python 3.12、PyInstaller 和
Inno Setup 重新构建：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe tools\fetch_sdk_bundle.py
.\.venv\Scripts\pyinstaller.exe --noconfirm monocruise.spec
.\.venv\Scripts\pyinstaller.exe --noconfirm updater\updater.spec
.\.venv\Scripts\pyinstaller.exe --noconfirm checker\checker.spec
iscc /DMyAppVersion=1.1.3 installer\MonoCruise.iss
```

运行测试：

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
$env:MONOCRUISE_STRICT_SKIPS = "1"
.\.venv\Scripts\python.exe -m pytest -m "not needs_clips"
.\.venv\Scripts\python.exe -m ruff check .
```

本版本新增了中英文界面、组合键记录与触发、安装器中文资源、更新锁定、
首次使用提示和汉化维护入口。驾驶控制与安全算法来自原项目，翻译和界面改动
不改变其控制逻辑。

## 开源协议与署名

- 原项目及本汉化修改使用 **MIT License**，完整声明见 [LICENSE](LICENSE)。
- 原项目第三方代码和资源的许可证、版权声明保留在
  [THIRD_PARTY_LICENSES](THIRD_PARTY_LICENSES) 以及各模块的 `LICENSES.txt` 中。
- 安装器简体中文语言资源来自 MIT 许可的
  [kira-96/Inno-Setup-Chinese-Simplified-Translation](https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation)，
  许可证随仓库保存在 `installer/languages/LICENSE.txt`。
- 上游说明原文保留在下方折叠区域，原项目地址和作者署名未被移除。

<details>
<summary>原始上游 README（英文原文）</summary>

<a href="https://sourceforge.net/p/monocruise/"><img alt="Download MonoCruise" src="https://sourceforge.net/sflogo.php?type=18&amp;group_id=3904914" width=150></a>
[![Download MonoCruise](https://img.shields.io/sourceforge/dw/monocruise.svg)](https://sourceforge.net/projects/monocruise/files/)
[![Download MonoCruise](https://img.shields.io/sourceforge/dt/monocruise.svg)](https://sourceforge.net/projects/monocruise/files/)

## Visit the official site for accurate and up-to-date showcases and information: https://ld-tech.org/projects/monocruise/

# MonoCruise
MonoCruise is a third-party software that sits in between ETS2/ATS and your pedals.
MonoCruise has a ton of quality of life features, like a better Adaptive Cruise Control, Automatic Emergency Braking, or a One-Pedal Driving system for heavy traffic.
Every feature (including ACC and AEB) works in TruckersMP and singleplayer ETS2/ATS, and every feature can be turned off.

![image_2025-07-02_202137925](https://github.com/user-attachments/assets/0b35aa19-340f-44a9-8e8b-0493c9cd30ca)

## Requirements
- Windows 10 or 11 (64-bit)
- Euro Truck Simulator 2 or American Truck Simulator
- Physical pedals (USB or DirectInput, for example the pedals of a wheel set). MonoCruise sits between your pedals and the game, so driving with only a keyboard or controller is not supported.

### features

**Cruise & speed control**
- Adaptive Cruise Control (ACC): holds a safe following distance from the vehicle ahead, slows down with traffic and pulls away with it again
- ACC gap level adjustment: 4 gap levels, assignable to buttons
- Traditional Cruise Control with speed limiter mode, plus an optional global speed limit
- Short and long speed increment/decrement buttons (configurable step sizes)
- km/h in ETS2, mph in ATS

**Safety**
- Automatic Emergency Braking (AEB): predicts where your truck is going and brakes for vehicles you would otherwise hit
- Emergency stop detection: full brake lock on sudden pedal slam or crash

**Pedal & driving feel**
- One-Pedal Driving system: press the gas to speed up, ease off to brake progressively
- Exponential braking and accelerating: configurable non-linear pedal curves
- Learns how hard your truck can accelerate and brake, so cruise and ACC stay accurate with any load
- Hill compensation, and follows the in-game Braking intensity slider
- Hill assist: holds the brake while you are stopped, and can be turned off so the truck rolls

**Comfort & automation**
- Auto start and stop together with the game, for non-intrusive UX
- Auto enable hazard lights when braking for traffic, auto disable on acceleration
- Live braking and accelerating bar on the bottom of the screen

**Input**
- Multi-device button support: joystick buttons, hat directions, keyboard keys and USB button devices
- Automatic pedal reconnect: recovers gracefully if your pedals disconnect mid-drive

## .exe install

1. Download "MonoCruise.installer.exe" from the [latest release on GitHub](https://github.com/luuukske/MonoCruise/releases/latest).

&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="https://github.com/luuukske/MonoCruise/releases/latest/download/MonoCruise.installer.exe"><img alt="Download the MonoCruise installer" src="https://img.shields.io/github/v/release/luuukske/MonoCruise?label=Download%20installer&style=for-the-badge"></a>

2. Run the installer.

   MonoCruise is not code-signed yet, so Windows may show "Windows protected your PC". Click **More info**, then **Run anyway**. Some antivirus programs also flag unsigned apps; that is a false positive, and the full source code is on this page.

   Leave "Start MonoCruise automatically when ETS2/ATS is running" ticked if you want MonoCruise to open together with the game.
3. Run MonoCruise. It installs the SDK files the game needs to communicate with MonoCruise.
4. Start the game, and press ok or enter when asked for SDK confirmation.

   <img src="https://github.com/user-attachments/assets/76c706de-60b6-457c-ae78-0dc6185810df" alt="In-game SDK confirmation dialog" width="400"/>

5. Wait for MonoCruise to connect.
6. Open the settings on the MonoCruise window.
7. Press "Connect to pedals".
8. Tap your brake pedal.
9. Tap your gas pedal.

### set up the cruise control (optional):
10. Scroll down to the Cruise Control settings.
11. Press the button next to the one you want to assign (Enable/Disable, Increase, Decrease, and optionally the ACC distance buttons).
12. Press the key or wheel button you want to use.

Now you're done and can use MonoCruise in ETS2 or ATS.

> [!IMPORTANT]
> MonoCruise has to keep running while you drive. When it was started together with the game, it stays minimised and closes again when you quit the game.

To stop MonoCruise starting with the game, untick "Autostart MonoCruise" in the settings. If that setting is greyed out, autostart was not chosen in the installer: reinstall with it ticked, or enable "MonoCruiseChecker" in Task Manager under Startup apps.

### Updating
MonoCruise tells you when an update is out. Install it with the "Update" button in the MonoCruise settings; your settings are kept.

### Coming from v1.0.x?
v1.1.0 is a full rewrite. Uninstall v1.0.x first (Windows Settings > Apps), then install v1.1.0 and connect your pedals and buttons again.

## Adaptive Cruise Control (v1.1.0 and above):
Turn on Adaptive Cruise Control in the settings. With cruise control on, it holds a safe following distance from the vehicle ahead in singleplayer or TruckersMP, slows down with traffic, and speeds back up to your set speed when the road clears. The following gap has 4 levels, set from "Following distance" under Adaptive Cruise Control in the settings, or changed while driving with the optional ACC distance buttons (bind just one and it cycles through all four).

Pressing the brake turns cruise control off.

> [!CAUTION]
> ACC is still experimental and can brake harder than needed in some situations. Stay ready to take over.

## Automatic Emergency Braking (v1.1.0 and above):
AEB is off by default. Turn it on with "Emergency Braking" in the settings. It watches the traffic around you along the path your truck is taking. When a collision is coming it beeps, flashes the cruise panel and brakes as hard as needed to stop behind the vehicle. It works with or without cruise control.

To override AEB, press the gas pedal fully. Pressing the brake yourself does not cancel it.

> [!CAUTION]
> AEB is experimental. It can brake when there is no real danger, for example at intersections or when traffic changes lanes next to you. Keep your eyes on the road: AEB is a backup, not a replacement for braking yourself.

## Privacy
MonoCruise runs entirely on your own PC: no account, no telemetry, no ads. It only goes online to check for updates and for a newer SDK plugin.

The one exception is opt-in: "Help improve AEB and ACC" in the settings (off by default) shares short, anonymous recordings of AEB events so AEB and ACC can be tested against real driving. The prompt shows exactly what is shared before you tick it, and unticking stops it.

## Support
- Questions and help: [Discord](https://discord.gg/MM9eV4CSxt)
- Bugs: [open an issue](https://github.com/luuukske/MonoCruise/issues). Attach `monocruise.log`, and `monocruise.prev.log` if you restarted MonoCruise since the problem. Both are in the MonoCruise install folder, by default `%LOCALAPPDATA%\Programs\MonoCruise`.

## .py install
Not supported yet, but you can try it.

## uses:
- [ETS2LA plugin](https://gitlab.com/ETS2LA/ets2la_plugin): used for getting AI/MP vehicle data for ACC and AEB.
- [Truck_Telemetry](https://github.com/dreagonmon/truck_telemetry): used to get telemetry data from the game.
- [scscontroller](https://github.com/ETS2LA/scs-sdk-controller/tree/main): used to send commands to the game like braking, gas, hazards, etc.
- [PySide6](https://doc.qt.io/qtforpython-6/): used as the UI framework.
- [pygame-ce](https://github.com/pygame-community/pygame-ce): used to get pedal values and to play sounds.
- [hidapi](https://github.com/trezor/cython-hidapi): used to read USB button devices.

This project is licensed under the MIT License.
It includes third-party code under the CC0-1.0, MIT, and BSD 3-Clause licenses.

See [THIRD_PARTY_LICENSES/](THIRD_PARTY_LICENSES/) for details.

</details>
