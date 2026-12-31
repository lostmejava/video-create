# product-3d-promo-video — WorkBuddy Skill

从 0 到 1 打造 3D 产品宣传片的可复用 WorkBuddy Skill：CAD/GLB 模型 → 远程 GPU 渲染机（Blender 4.5 + Cycles/OptiX）→ 多镜头机位设计 → 屏幕 UI / 指示灯 / 物理细节 → 2D 合成（科技背景、光束、无缝片尾预览）→ ffmpeg NVENC 总合成 → QA → 分段/流程图/交付包。

> 本技能由 **Noxcom 八通道光开关 NXOST10108B-FA 产品宣传片**（2026-12-23 ～ 2026-12-29）从 0 到 1 的完整开发过程沉淀而来；参考实现对应成片 **v18：1920×1080 / 60 fps / 2400 帧 / 40.0 秒**。

## 包含内容

```
product-3d-promo-video/
├── SKILL.md                               # 技能主文件（触发条件、S0–S8 流程、硬规则、参考片时间轴）
├── scripts/
│   ├── front_scan.py                      # Blender：接口扫描 v6（顶边留空背景→底边留空背景，RUN 绿灯亮）
│   ├── front_end.py                       # Blender：片尾 4K 透明底静帧
│   ├── orbit_v9b.py                       # Blender：180° 环绕（6.0s，界面1-1）
│   ├── rear_v10.py                        # Blender：电源区 + LAN/USB/Trigger 后板特写（30fps 源）
│   ├── make_scan_beams.py                 # 2D：右侧绿色接口光束叠加
│   ├── make_end_comp.py                   # 2D：片尾正面预览（4K 超采样/溶解/倒影/阴影/光扫）
│   ├── make_ui_tilt.py                    # 2D：科技背景倾斜悬浮 UI 展示
│   ├── make_open_frames.py / make_boot_frames.py   # 2D：开场总览 + 开机动画
│   └── assemble_final_v18.sh              # ffmpeg：8 段直拼总合成（NVENC cq17）
├── references/
│   ├── pipeline-v18.md                    # v18 全流程时间轴、机位、ffmpeg 命令
│   ├── model-and-camera-spec.md           # 模型坐标/屏幕/接口/指示灯/材质灯光/取景校验
│   ├── history-iterations.md              # v1→v18 迭代与踩坑记录
│   └── render-machine-delivery.md         # 渲染机接口模板、QA、交付包/流程帧/日报规范
└── assets/
    ├── flow_contact_sheet_21frames.jpg    # 成片 21 格流程总览
    └── led_status_closeup.png             # 三色指示灯状态参考（仅中间 RUN 绿灯亮）
```

## 安装（WorkBuddy）

**方式 A：用户级安装（所有工作区可用，推荐）**

```bash
git clone https://github.com/lostmejava/video-create.git
cp -r video-create/skills/product-3d-promo-video ~/.workbuddy/skills/
```

Windows 对应目录：`C:\Users\<用户名>\.workbuddy\skills\product-3d-promo-video\`。

**方式 B：项目级安装**：把 `product-3d-promo-video/` 放到项目的 `.workbuddy/skills/` 下。

安装后在 WorkBuddy 对话中提及“产品宣传片 / 3D 产品视频 / Blender 渲染 / 运镜 / 片尾预览 / 光开关 / Noxcom / 渲染机”等即可触发。

## 使用前准备

1. **模型与贴图**：在脚本同目录准备 `assets/optical_switch_v9.glb`、`assets/studio_small_09_1k.hdr`、`ui/screen_ui_new.jpg`、`ui/screen_ui_scan.png`（以及 `make_ui_tilt.py` 旁的 `screen_ui_p1/p2/p3.jpg`、片尾的 `end_bg_1080.png` 等）。
   - 本仓库出于体积/保密考虑**不包含**产品模型 GLB、STEP、UI 原图与渲染机私钥；它们由项目私有交付包提供。
2. **渲染机**：Blender 4.5.x LTS（Linux，GPU/OptiX）、`/usr/bin/ffmpeg`（NVENC）、SSH 密钥（自行配置，参照 `references/render-machine-delivery.md` 的占位模板，不要把私钥提交到仓库）。
3. **本地 2D 后处理**：Python 3 + `numpy` + `Pillow`。

## 快速上手（参考片 v18 重建）

```bash
BL=~/tools/blender-4.5.18-linux-x64/blender
cd ~/render_bundle
# 接口扫描：144 帧 + 遮罩 → 本地叠光 → 编码 60fps
MV_LSCALE=0.10 MV_FRONT=1.0 MV_NOBLUR=1 SEGMENT=1-144 $BL -b -P front_scan.py -- --gpu > render_scan_v6.log 2>&1
MASK=1 MV_LSCALE=0.10 MV_FRONT=1.0 MV_NOBLUR=1 SEGMENT=1-144 $BL -b -P front_scan.py -- --gpu > render_mask_v6.log 2>&1
# 环绕（必须带 --orbit）与片尾 4K 静帧
SEGMENT=433-576 $BL -b -P orbit_v9b.py -- --gpu --orbit > render_orbit.log 2>&1
SEGMENT=1-1 $BL -b -P front_end.py -- --gpu --frame 1 > still_end/log.txt 2>&1
# 后板特写（30fps 240 帧）
$BL -b -P rear_v10.py -- --gpu > v10_render.log 2>&1
# 本地 2D 合成后上传序列，最后执行总合成
bash assemble_final_v18.sh
```

完整机位坐标、ffmpeg 编码/倒放/拼接模板、QA 校验命令见 `references/pipeline-v18.md` 与 `references/render-machine-delivery.md`。

## 关键规则（SKILL 重点）

- 服务器代码/素材为准；**大改前先备份**（`backup/YYYYMMDD-HHMM-before-xxx/` + 成片备份），保证可回退。
- 长渲染前先出 2–6 张预览帧给需求方确认。
- 环绕脚本必须 `--orbit`，日志应出现 `SEGMENTED+ORBIT` 与 `UI still`。
- 指示灯：运行态仅中间 RUN 绿灯亮；STANDBY 暗琥珀、FAULT 暗红不亮。
- 接口扫描：起始顶部轮廓 + 上方空背景，结束底部轮廓 + 下方空背景，中间不出现整机全貌；光束始终扫在右侧绿色接口。
- 片尾：4K 静帧超采样、与环绕末帧对齐溶解（蓝背景逐渐显现）、倒影/接触阴影/背晕、产品斜向光扫。
- 总合成后必须查边界帧/流程图并做 `ffprobe + DECODE_OK + blackdetect`；条件允许时对比最终成片与 8 个母版直拼的 MD5，防止取错 trim 区间导致段落重复/缺失。

## 说明

- 本仓库仅包含技能说明、脚本与参考文档，不包含渲染机私钥、产品模型/贴图原始资产及成片视频（均在私有交付包中）。
- 脚本内的机位/尺寸参数针对参考产品（Noxcom 光开关，模型 300×350×160 mm）调校；换产品需按 `references/model-and-camera-spec.md` 重算 `CAM_KEYS` 与取景。
