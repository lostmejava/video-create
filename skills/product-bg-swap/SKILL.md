---
name: product-bg-swap
description: 实拍产品视频抠像换科技风/光子实验室 3D 背景、产品-台面自然贴合、手持晃动消除与多机位虚拟运镜分镜、3D 跟踪接口特效标注、按硬切点精确拆段的完整流水线（SAM2 + LK 单应/PnP 位姿跟踪 + Blender Cycles OptiX 背景 + 4K 单应重投影合成）。触发词：实拍换背景、产品视频换背景、抠出来换背景、贴合背景桌面、运镜稳定、多个运镜、多机位分镜剪辑、给换背景加特效、虚拟运镜、把镜头拆成几段、拆成三段视频。
---

# 实拍产品视频换科技背景 · 多机位运镜 · 贴合合成（标准可复用流程）

> 本流程已在 DJI Pocket 3 4K60 实拍的 Noxcom 2U 光开关**前面板段（0722，4.5–8.28s）**与**后面板段（0728，0–7.22s）**上完整验证并交付 5 版成片。经数值回归验证：通用脚本与已交付成片位姿差 ≤0.01mm、合成像素 99% 完全一致（平均差 0.001/255）。

---

## 1. 先判断用户要哪一种成品模式

| 模式 | 适用场景 | 配置特征 | 已验证案例 |
|---|---|---|---|
| **A. 单机位纯换背景（自然融合）** | 原运镜可接受，只想换掉杂乱实拍背景，贴合台面 | `shots` 省略（自动用 `mode:"track"` 原跟踪机位），`fx.enabled:false` | 0722 前面板 4.5–8.28s |
| **B. 单机位 + 科技特效** | 同上，外加接口标注/全息环/光扫/标题牌 | 省略 `shots`，`fx.enabled:true` | 0728 首版特效版 |
| **C. 多机位虚拟分镜 + 贴合 + 特效（推荐默认）** | 用户嫌手持不稳、运镜单调，或想要"近景推近/环绕/特写"多机位感；或底边贴合要求高 | `shots` 3 段（如各 144 帧硬切），`fx.enabled:true` | 0728 贴合优化多机位版 |

**动手前必须问清/确认（遵守用户习惯，不擅自做主）：**
1. **先看原片**：不要没看原片产品外观、位置、朝向、手持晃动就配背景或写机位。先抽时间轴网格图（Step 0）自己看，必要时发用户确认选段。
2. **确认选段与模式**：哪几秒/哪些帧、用 A/B/C 哪种、背景风格（默认深蓝光子实验室 `bg_A_optics_lab.jpg`，备选青色全息舱 `bg_B_holo_chamber.jpg`）、纯换背景还是加特效。
3. **先备份再重渲**：已出过的成片**绝不覆盖**，新版本用新文件名（或写新 `work_dir`）；重渲前先备份旧结果。方向不明先问用户。

---

## 2. 运行环境（Linux GPU 渲染主机，实测 RTX 5070 Ti 16GB）

- GPU 主机连接：通过 SSH 登录渲染主机（具体内网 IP、用户名与密钥路径从当前项目的本地记忆/用户处获取，**不要硬编码进公开仓库**），把原视频与脚本 scp 上去执行。
- Blender：4.5+（实测 4.5.18，Cycles **OptiX GPU**），可用 `BLENDER=/path/to/blender` 指定，默认从 PATH 查找。
- SAM2 独立 venv：`~/venvs/sam2/bin/python`（torch cu128 + sam2-main），权重 `~/models/sam2.1_hiera_large.pt`。首次装机跑 `scripts/setup_sam2.sh`（venv 无 ensurepip 时用 `--without-pip` + get-pip，脚本已处理；`VENV_PY` 环境变量可指定 venv 路径）。
- 合成/跟踪用 Python：用 SAM2 venv（已带 numpy/cv2/PIL）或装了 opencv-python 的 python3。
- 编码：用系统 **`/usr/bin/ffmpeg`**（Ubuntu ffmpeg 6.1.1，`libx264` crf16 稳定；不要用 `~/tools/ffmpeg` 的 nvenc，与驱动 580 不兼容；本机 Windows 无 ffmpeg 时可用 `imageio_ffmpeg.get_ffmpeg_exe()`）。
- 工作目录：每个素材在渲染机上建**独立目录**（如 `~/vbs_<项目名>`），脚本从本 skill 目录 `scripts/` 直接调用或整目录拷到远端执行。**不要**把可执行脚本只放在 `/tmp` 里裸跑（重启易丢且容易拿错版本），建议放 `<work_dir>/scripts/`。

### 脚本清单（全部通过 `--config config.json` 驱动，零硬编码项目路径）

| 脚本 | 作用 | 运行解释器 |
|---|---|---|
| `config.py` | 公共配置读取、`look_at_cam`、SO(3) 平滑、投影 | 被其他脚本 import |
| `inspect_source.py` | 抽 1080p+4K 帧（从第 0 帧到 end_fi）、时间轴网格、100px 标定网格图 | 任意带 PIL 的 python + ffmpeg |
| `setup_sam2.sh` | 渲染机安装 SAM2 venv 与 large 权重 | bash |
| `gen_backdrop.py` | 生成新背景板（密钥只走环境变量 `BG_GEN_KEY`，严禁硬编码） | python（requests/PIL） |
| `run_sam2.py` | SAM2 视频抠像（box+正负点），输出全局帧号掩膜与 12 帧 QA | SAM2 venv python（GPU） |
| `track_pose.py` | 参考四角 + 双向 LK 单应 + 网格 PnP + SO(3) 矩阵平滑 + QA | venv python |
| `make_virtual_plan.py` | 生成多机位（或单机位跟踪）虚拟相机与源帧映射 `virtual_cams.json` | python3 |
| `render_bg.py` | Blender Cycles OptiX 渲染深岩台面+背景板（吃 `virtual_cams.json`） | `blender -b --python` |
| `compose.py` | 桌面贴合合成核心（3D 下裙、银脚压暗、4K 采样、镜像倒影、接触影、调色）+ 可选特效 | venv python（多进程 Pool） |
| `split_shots.py` | 按精确帧区间 `select` + 音轨 `atrim` 拆成独立 MP4 | python + ffmpeg |
| `run_pipeline.sh` | 一键串联（支持 `--preview` 先出预览、`--stage` 单步重跑、`--split` 自动拆段） | bash（渲染机） |

---

## 3. 标准作业流程（8 步）

### Step 0 · 原片上传、抽帧与外观机位勘察
1. 把原片 scp 到渲染机（如 `~/DJI_xxxx_D.MP4`）。
2. 复制一份 `examples/` 下的 config 模板到工作目录，先填 `work_dir`、`video_path`、`start_fi`、`end_fi`（0-based 原片全局帧号，闭区间），其余标定值下一步再填。
3. 运行 `python3 scripts/inspect_source.py --config config.json`（`start_fi>0` 时它也会从第 0 帧抽到 `end_fi`，保证全局帧号 `fi` 与文件名 `f_{fi+1:04d}.jpg` 处处对齐）。
4. 查看 `probe/timeline_grid.jpg` 和 `probe/grid_f_XXXX.jpg`：**记录**产品朝向（前面板还是后面板）、四角像素位置、接口布局、台面接触线位置、原机位起伏/偏航幅度，向用户汇报并确认选段与模式。

### Step 1 · 物理平面标定（最关键的输入）
详细坐标约定与测量方法见 **`references/calibration.md`**（改产品必看）。核心要点：
- 参考四边形 `[TL, TR, BR, BL]`（`track.ref_corners_px`）定义 `Z=0` 平面、`Y∈[0, H_m]`，**其底边即物理 `Y=0`**。
- `W_m, H_m` 必须是该四边形对应的**真实物理米数**（19" 机架 2U 前面板含挂耳宽 0.4826m，后面板外沿宽 0.446m，高 0.0889m）。
- `Y_desk` 是相对参考底边的台面高度：参考底边就是贴桌线时 `Y_desk=0.0`（0722）；参考底边在机壳下沿而机脚底面比它略低/略高时按实测偏移（0728 为 `-0.008`）。**判断标准**：投影出来的 `Y=Y_desk` 直线要与画面中真实的桌面接触线重合。
- `skirt_top_y`：3D 下裙四边形顶边（默认 0.018m，位于接口/风扇以下的干净面板区），向下补到 `Y_desk`；`foot_darken:true` 会把 `[Y_desk, 0.001]` 内的亮银机脚压暗成深灰（前面板无银脚外露时设 false）。
- `f_px`：DJI Pocket 3（等效 20mm）1080p 为 `1066.67`；换相机按 `f_px = 等效焦距mm / 36 * 1920`（35mm 全画幅等效换算）。

### Step 2 · SAM2 抠像
- 在 `sam2` 中填 `ann_fi`（选产品最完整、最清晰的一帧）、`box`（略大于产品外沿，含底部机身但避开大片桌面阴影）、`pos_points`（5–10 个产品表面正点）与可选 `neg_points`（背景/桌面负点）。
- 运行：`~/venvs/sam2/bin/python scripts/run_sam2.py --config config.json`
- 验收：`probe/mask_qa_12.jpg`（12 帧抽样，品红压暗区应全为背景）。掩膜底部略漏底裙/机脚**正常**，后续用 3D 下裙补齐；但不能吞入大块邻物或整段丢目标。若丢目标，加正点或改 `ann_fi` 重跑。

### Step 3 · 相机位姿跟踪
- 在 `track` 中填 `ref_fi`（通常等于 `ann_fi`）和亚像素精度的 `ref_corners_px`（TL,TR,BR,BL）。
- 运行：`~/venvs/sam2/bin/python scripts/track_pose.py --config config.json`
- 硬指标（脚本内置断言，不过会直接报错）：
  - `solvePnP` 重投影 RMS 均值应 `< 1px`（0728 实测 0.412px）；
  - 相邻帧相机中心位移 `< 0.02m`（防姿态翻转/跳变）；相机始终在参考平面前方 `Z > 0.2m`。
- **必看** `probe/pose_track_qa.jpg`：9 个时刻的绿色投影四边形必须始终贴住面板四角。

### Step 4 · 虚拟运镜/多机位分镜规划
- 单机位直接用跟踪机位（模式 A/B）：删掉 `shots` 字段即可，`src_start=start_fi`，`fi_src` 顺序推进。
- 多机位分镜（模式 C）：`shots` 数组定义每段 `{label, length, src_start, mode, ...}`，支持三种模式：
  - `linear`：相机位置 `C_from→C_to`、注视点 `target_from→target_to` 线性插值，`f_scale_from→f_scale_to` 变焦倍率插值（用于高位斜俯推近、数码推近特写）。
  - `arc`：绕产品以固定半径 `radius`、高度 `height` 做水平偏航弧线 `yaw_deg_from→yaw_deg_to`（用于平视环绕运镜）。
  - `track`：直接沿用平滑后的实拍跟踪机位。
- 运镜安全边界（重要）：
  - 产品按平面单应 `Z=0` 重投影，**虚拟相机偏离原机位控制在 4–5cm 以内、旋转在几度到十几度以内**，否则顶盖后沿透视会出现近似形变；特写尽量用 4K 数码变焦（`f_scale` 1.38→1.56）而不是把虚拟相机推到机身里。
  - 段与段之间用**硬切**（不叠化），每段独立 `t_shot` 计时，特效淡入时间按段内 0–0.5s 设计。
  - 每段 `src_start + length - 1` 不能超过已抽帧范围（`track_pose.py` 会自动把所有 `fi_src` 覆盖进跟踪范围）。
- 运行 `python3 scripts/make_virtual_plan.py --config config.json` 生成 `virtual_cams.json`。

### Step 5 · Blender 3D 科技背景渲染（先预览，再全量）
1. **先跑预览（必须）**：
   ```bash
   BLENDER=/path/to/blender bash scripts/run_pipeline.sh --config config.json --preview
   ```
   （前提是 `run_sam2.py` 已跑完，因为 compose 预览要读 masks。）
   产出 `comp_v_prev/preview_sheet_6.jpg`（6 帧拼版）和 `foot_zoom.jpg`（3 段底边贴桌处放大条）。
2. **把预览图发给用户确认**，重点核对：
   - 产品底边是否切齐在桌面直线上、无黑色三角楔块/阶梯边；
   - 有没有顶盖透视变形过头、标注框重叠、机位构图裁切难看。
3. 不满意就改 `shots` / `Y_desk` / `skirt_top_y` / `callouts` 后重跑 `--preview`（`render_bg.py` 已存在的帧会跳过，改相机后注意先删对应的 `bg_v_prev/*.png` 再重跑，避免吃到旧缓存背景！）。
4. 全量背景：`bash scripts/run_pipeline.sh --config config.json --stage bg`（单进程 OptiX 20 采样+降噪；432 张在 RTX 5070 Ti 上约 15 分钟；**不要**开 3 个分片并行，实测总吞吐无提升反而占显存）。

### Step 6 · 正式合成与编码
- 全量合成（CPU 多进程极快，432 帧几分钟内完成）：
  `~/venvs/sam2/bin/python scripts/compose.py --config config.json`（或 `--workers 14`；改局部帧可用 `--only 36,180,360`）。
- 编码 + QA 九宫格：
  `bash scripts/run_pipeline.sh --config config.json --stage encode`
  产出 `<work_dir>/product_bg_swap_<N>f.mp4`（1920×1080、59.94fps、libx264 crf16 + yuv420p + 原片连续 AAC 音轨，音轨用 `1:a:0?` 兼容无音轨素材）及 `qa_9.jpg`。
- 交付前：用 ffprobe/ffmpeg 解码核对帧数与时长，查看 `qa_9.jpg`，最好连播检查一遍并如实向用户说明审片范围。

### Step 7 · 特效标注定制（可选）
`fx.enabled:true` 时包含：四角 L 框 + 顶边光点、接口物理锚点角标 + 引线 + 标签盒（自动避开画面边缘和其他标签、画幅外锚点自动隐藏）、桌面 3 层同心全息环 + 旋转弧（在台面 `Y_desk` 平面，被产品自然遮挡）、轮廓青色 rim glow、首 1.75s 轻柔冷光扫、38 颗漂浮微粒、左上产品标题 + 右上状态牌。
接口锚点坐标怎么定：直接在物理平面上量 `X`（以参考四边形中心为 0，右为正，单位 m）与 `Y`（以参考底边为 0，上为正，单位 m，须在 `[0, H_m]` 内）。写法见 `examples/noxcom_0728_rear.config.json` 的 `fx.callouts`。

### Step 8 · 把多镜头拆成 N 段独立视频
用户要多机位各段独立成片时（本次已交付验证）：
```bash
python scripts/split_shots.py --video <成片.mp4> --cams <work_dir>/virtual_cams.json \
  --out-dir <输出目录> --names "镜头1_高位斜俯推近,镜头2_平视偏航环绕,镜头3_风扇电源特写"
# 或不依赖 virtual_cams.json，直接指定闭区间帧号：
python scripts/split_shots.py --video <成片.mp4> --ranges 0:143,144:287,288:431 \
  --names 镜头1,镜头2,镜头3 --out-dir <输出目录>
```
- **严禁**用 `ffmpeg -ss ... -c copy` 拆：关键帧不对齐会把下一段/上一段的帧带进来或黑屏。
- 本脚本用 `select='between(n,a,b)',setpts=...` + `atrim=start=...:end=...` 精确到帧切视频和音轨，CRF 16 重编码保持画质；每段独立从 0s 计时，切点即硬切点。
- 验收：解码数帧数 = 每段 `length`，拼一张每段首末帧 2×N 核验图发给用户，确认无跨镜混入。

---

## 4. 交付与汇报规范

- 本地交付目录建议：`E:\wzs\cad-test\out\实拍换背景_<标识>\`；多镜头拆分放其下 `三镜头拆分/`（或 `分镜拆分/`）子目录。
- 每个新版用新文件名，不覆盖已交付版本；附 QA 九宫格图、（多机位时）底边贴合放大对比。
- 结尾写清**未检查项与风险**（如：平面单应近似的顶盖透视误差、是否已全片连播审片、背景贴图与台面的视差近似）。
- 按用户 standing 规则：写日报到 `E:\workbuddy\日报-<日期>-<主题>.txt`（追加或新建不覆盖他人内容），并追加项目记忆 `.workbuddy/memory/YYYY-MM-DD.md`。

## 5. 必读的踩坑清单

写代码或改参数前，先扫一遍 **`references/pitfalls.md`**（14 个已踩过的坑与根因，含 Rodrigues 翻转、底裙亮度补边黑楔块、ProductProxy 大黑梯形、`look_at_cam` 少转置、4K 裁剪框坐标域错误、拆段 `-c copy` 错位等）。
