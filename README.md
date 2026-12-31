<div align="center">

# 🎬 video-create

**AI 视频创作可复用流水线 · WorkBuddy Skills 合集**

从实拍抠像换景、多机位虚拟运镜，到 3D 建模渲染宣传片 —— 把已验证的产品视频制作方法沉淀为开箱即用的 Skill。

[![Platform](https://img.shields.io/badge/Platform-WorkBuddy%20Skills-1f6feb?style=for-the-badge&logoColor=white)](https://www.workbuddy.cn/)
[![Blender](https://img.shields.io/badge/Blender-4.5%20Cycles%20OptiX-e87d0d?style=for-the-badge&logo=blender&logoColor=white)](https://www.blender.org/)
[![SAM2](https://img.shields.io/badge/SAM2-Video%20Matting-00b4d8?style=for-the-badge)](https://github.com/facebookresearch/sam2)
[![OpenCV](https://img.shields.io/badge/OpenCV-PnP%20%2B%20LK%20Homography-5c3ee8?style=for-the-badge&logo=opencv&logoColor=white)](https://opencv.org/)
[![FFmpeg](https://img.shields.io/badge/FFmpeg-libx264%20%7C%20Frame--Exact-007808?style=for-the-badge&logo=ffmpeg&logoColor=white)](https://ffmpeg.org/)
[![License](https://img.shields.io/badge/License-MIT-22c55e?style=for-the-badge)](#-license)

</div>

---

![Three-shot showcase](docs/images/hero_3shots.jpg)

## ✨ 包含的 Skills

| Skill | 解决什么问题 | 核心能力 | 参考实现 |
|---|---|---|---|
| **[product-bg-swap](skills/product-bg-swap/)** | 实拍产品视频背景杂乱、手持运镜抖、产品放不进桌面、想加科技特效 | SAM2 抠像 → LK 单应 + 网格 PnP 位姿跟踪 → Blender Cycles 3D 台面背景 → **虚拟多机位分镜**（推近/弧线/4K 数码特写）→ **3D 下裙切齐桌面 + 平面镜像倒影 + 双层接触影** → 3D 锚定 HUD 特效 → 按帧精确拆段 | Noxcom 2U 光开关前/后面板实拍（DJI Pocket 3 4K60） |
| **[product-3d-promo-video](skills/product-3d-promo-video/)** | 从 0 到 1 制作高质感 3D 建模产品宣传片 | CAD/GLB 建模 → Blender Cycles OptiX 多机位渲染 → 屏幕 UI / 状态灯 / 光扫 / 片尾预览合成 → ffmpeg 分段与整片总装 → QA 与交付包 | Noxcom 光开关宣传片 v18（1080p60 / 40s / 2400 帧） |

> 💡 每个 Skill 都是标准目录结构（`SKILL.md` + `scripts/` + `references/` + `assets/`），既可作为 **WorkBuddy Skill** 安装后对话自动触发，也可单独拿脚本在渲染机上手动执行。

---

## 🆚 Before / After 实拍效果

![Before vs After](docs/images/before_after.jpg)

### 实测验证指标（product-bg-swap）

| 指标 | 实测结果 |
|---|---|
| 位姿跟踪重投影误差 | 平均 **0.412 px**（1080p 下） |
| 相邻帧相机位移跳变 | 最大 **0.9 mm**（阈值 20 mm） |
| 通用脚本 vs 已交付成片回归 | 位姿差 **≤ 0.01 mm**；3 帧平均像素差 **0.001 / 255** |
| Blender ↔ Python 投影一致性 | 四角交叉自检误差 **< 0.5 px**（实测 ~0.0001 px） |
| 多机位镜头结构 | 3 × 144 帧硬切（2.40s + 2.40s + 2.40s），支持按硬切点精确拆为独立 MP4 |

---

## 🏗️ 流水线架构（product-bg-swap）

![Pipeline](docs/images/pipeline.svg)

三个设计理念：

1. **平面几何代替"土法补边"**：机身底裙不用亮度阈值去猜（会把桌面黑影包成黑三角），而是在 3D 平面 `Z=0` 上从 `skirt_top_y` 投影四边形切齐到台面 `Y_desk`；倒影也是 3D 点关于 `Y_desk` 对称后重投影。
2. **4K 母帧直接采样**：虚拟运镜与特写放大不是放大 1080p 视频，而是用 `H_1080 @ S` 单应矩阵直接从 **4K 原帧** warp 采样到 1920×1080，数码推近 1.56x 依然锐利。
3. **一个 config 驱动全链路**：改产品只需改 `config.json`（物理尺寸、参考四角、台面高度、SAM2 提示框、镜头规划、特效锚点），代码里零项目硬编码路径。

---

## 📦 仓库结构

```text
video-create/
├── README.md                                  # 仓库主页说明
├── LICENSE                                    # MIT License
├── docs/images/                               # 效果展示图与架构图
├── examples/                                  # product-bg-swap 实测 config 模板
│   ├── noxcom_0728_rear.config.json           #   多机位分镜 + 特效版（后面板 0–7.2s）
│   └── noxcom_0722_front.config.json          #   单机位稳定纯换背景版（前面板 4.5–8.28s）
├── skills/
│   ├── product-bg-swap/                       # 实拍换背景 + 虚拟多机位 Skill
│   │   ├── SKILL.md                           # 触发词 + 8 步标准 SOP + 验收标准
│   │   ├── scripts/                           # 11 个全流程脚本 + 一键编排
│   │   ├── references/
│   │   │   ├── calibration.md                 # 坐标系/焦距/Y_desk/锚点标定指南
│   │   │   └── pitfalls.md                    # 15 个实测踩坑与根因（防回退必读）
│   │   └── assets/                            # 两张科技背景板贴图（深蓝光子实验室 / 全息舱）
│   └── product-3d-promo-video/                # 3D 建模宣传片全流程 Skill
│       ├── SKILL.md
│       ├── scripts/                           # Blender 机位脚本 + 2D 合成 + 总装脚本
│       ├── references/                        # v18 时间轴、模型机位规范、迭代记录
│       └── assets/                            # 21 帧流程图、LED 灯态参考
└── tests/
    └── selfcheck.py                           # 离线几何/位姿/拆段自测
```

---

## 🚀 快速开始

### 1. 安装为 WorkBuddy Skill

**Windows（PowerShell / Git Bash 均可）：**

```bash
git clone https://github.com/lostmejava/video-create.git
# 用户级安装（所有工作区可用）
mkdir -p ~/.workbuddy/skills
cp -r video-create/skills/product-bg-swap ~/.workbuddy/skills/
cp -r video-create/skills/product-3d-promo-video ~/.workbuddy/skills/
```

> Windows 下 `~/.workbuddy/skills/` 对应 `C:\Users\<用户名>\.workbuddy\skills\`。
> 也可做**项目级安装**：复制到项目目录下的 `.workbuddy/skills/`。

安装后直接在 WorkBuddy 里说：
- *"把这段实拍视频抠出来换个科技风背景，机位稳一点"* → 触发 `product-bg-swap`
- *"用多机位分镜剪辑，给我三镜头"* / *"把这三个镜头拆成 3 段视频"* → 触发 `product-bg-swap`
- *"帮我做一条 3D 产品宣传片 / 渲染机出片"* → 触发 `product-3d-promo-video`

### 2. 手动跑流水线（无 WorkBuddy 也可）

前置：一台带 NVIDIA GPU 的 Linux 渲染机（推荐 RTX 3060 Ti 及以上，实测 RTX 5070 Ti 16GB）、Blender 4.5+、ffmpeg，以及 SAM2 环境：

```bash
# 首次安装 SAM2 环境（独立 venv，不影响系统 python）
bash skills/product-bg-swap/scripts/setup_sam2.sh

# 复制并修改配置（重点是 work_dir / video_path / ref_corners_px / W_m / H_m / sam2.box）
cp examples/noxcom_0728_rear.config.json my_config.json

# 先出 6 帧预览 + 底边贴合放大图确认效果（强烈建议）
BLENDER=/path/to/blender bash skills/product-bg-swap/scripts/run_pipeline.sh \
  --config my_config.json --preview

# 确认后全量跑：抽帧 → SAM2 → 位姿跟踪 → 虚拟相机 → Blender 背景 → 合成 → 编码 → 自动拆 3 段
BLENDER=/path/to/blender VENV_PY=~/venvs/sam2/bin/python \
  bash skills/product-bg-swap/scripts/run_pipeline.sh --config my_config.json --split
```

也可以只跑单阶段：`--stage inspect|sam2|track|plan|bg|compose|encode`。

---

## 🔬 运行自测

```bash
python tests/selfcheck.py
```

覆盖：`look_at_cam` 目标居中投影、4K 裁剪坐标链 `H_1080 @ S` 闭环、π 附近旋转矩阵平滑无翻转（SO(3) 正交性）、镜头切分区间无重叠无遗漏；若提供 `REF_0728_VIRTUAL_JSON` 环境变量还会与历史成片虚拟相机参数做逐帧比对。

---

## 🛣️ 后续计划 / 可扩展方向

- [ ] 更多背景板预设（深空灰、暖白洁净实验室、户外展台）与透明通道背景导出
- [ ] 非平面机身（弧形/多面体）的多平面分区跟踪与遮挡深度层
- [ ] 将两段实拍换背景与 3D 片头/片尾无缝拼接的混合包装模板

## ⚠️ 说明与边界

- 多机位虚拟运镜基于 **Z=0 面板平面单应近似**：机位偏离实拍机位建议控制在 **4–5 cm** 以内，否则机身顶盖后沿会出现轻微近似形变。
- 脚本与文档已脱敏内网 IP、账号和 API 密钥；自定义背景图生成脚本通过环境变量 `BG_GEN_KEY` 传入密钥。

## 📄 License

[MIT](LICENSE) © 2026 KarySen ([@lostmejava](https://github.com/lostmejava))
