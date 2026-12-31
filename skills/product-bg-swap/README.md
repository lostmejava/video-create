# product-bg-swap — 实拍产品视频换科技背景 · 虚拟多机位 Skill

> 抠出来 → 换掉背景 → **贴合台面** → **消除手持晃动并做多机位运镜** → 加 3D 跟踪特效 → **按镜头精确拆段**。

详细 8 步作业规范与触发词见 **[`SKILL.md`](SKILL.md)**；改产品前必读 **[`references/calibration.md`](references/calibration.md)**（坐标系与 Y_desk）和 **[`references/pitfalls.md`](references/pitfalls.md)**（15 个实测踩坑根因）。

![Before vs After](../../docs/images/before_after.jpg)

## 三种开箱模式

1. **单机位纯换背景（自然融合）**：配置里不写 `shots`、`fx.enabled: false`。参考 [`../../examples/noxcom_0722_front.config.json`](../../examples/noxcom_0722_front.config.json)。
2. **单机位 + 科技特效**：同上，但 `fx.enabled: true`。
3. **多机位分镜 + 贴合 + 特效（推荐）**：配置里定义 3 段 `shots`（linear 推近 / arc 弧线 / 4K 数码特写），参考 [`../../examples/noxcom_0728_rear.config.json`](../../examples/noxcom_0728_rear.config.json)。

## 一键命令（Linux GPU 主机）

```bash
# 先预览（只渲 6 帧背景 + 6 帧合成 + 底边放大条）
BLENDER=blender bash scripts/run_pipeline.sh --config /path/config.json --preview

# 全量执行并自动按硬切点拆成 3 段独立 MP4
BLENDER=blender VENV_PY=~/venvs/sam2/bin/python bash scripts/run_pipeline.sh \
  --config /path/config.json --split

# 单独拆段（不依赖 virtual_cams.json，直接给帧闭区间）
python scripts/split_shots.py --video result.mp4 \
  --ranges 0:143,144:287,288:431 --names 镜头1,镜头2,镜头3 --out-dir split_out
```

## 文件说明

| 文件 | 职责 |
|---|---|
| `scripts/config.py` | 统一读 `config.json`、解析背景图绝对路径、公共几何与 SO(3) 平滑 |
| `scripts/inspect_source.py` | 抽 1080p+4K 帧、时间轴网格、标定网格图 |
| `scripts/run_sam2.py` / `setup_sam2.sh` | SAM2 视频抠像与首次环境安装 |
| `scripts/track_pose.py` | 参考四角 + 双向 LK 单应 + 网格 PnP + SO(3) 矩阵平滑 |
| `scripts/make_virtual_plan.py` | 生成多机位/单机位 `virtual_cams.json` |
| `scripts/render_bg.py` | Blender Cycles OptiX 渲染台面与背景板（含投影自检） |
| `scripts/compose.py` | 贴合合成（3D 下裙/银脚压暗/4K 采样/倒影/接触影/调色）与可选特效；支持 `--preview` 和 `--only` |
| `scripts/split_shots.py` | 精确按帧 `select` + `atrim` 拆段（禁止 `-c copy` 硬切） |
| `scripts/run_pipeline.sh` | 端到端编排（`--preview` / `--stage` / `--split`） |
| `scripts/gen_backdrop.py` | 生成自定义背景板（环境变量 `BG_GEN_KEY` 传密钥） |
