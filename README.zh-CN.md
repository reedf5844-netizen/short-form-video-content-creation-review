# 短视频叙事审查 Skill

[English](README.md) | **简体中文**

这是一个面向 AI 创作代理的短视频审查工具。它将空间构图、快感记忆、反馈强度、预留时间和节律等理论转化为分阶段审查规则，并将审查结论绑定到视频证据。

## 目录

| 文件 | 用途 |
|---|---|
| `SKILL.md` | 英文 Skill 入口和执行要求 |
| `gates.md` | 31 项审查判据与失败示例 |
| `gate.py` | 检查审查表结构、阶段、时间窗口和事件覆盖 |
| `audit.py` | 扫描视频、提取证据、生成模板、执行最终阻断检查 |
| `motion.py` | 抖动及叠化候选检测 |
| `frames.py` | 提取开头五秒的逐帧图像 |
| `default.json`、`production-example.json` | 默认规则和生产项目规则示例 |
| `test_audit.py` | 使用合成视频运行的自动化测试 |
| 论文、图文报告和参考帧 | 仓库中的英文研究材料 |

## 环境

需要 Python 3、FFmpeg、FFprobe。抖动和叠化候选检测还需要 OpenCV 和 NumPy。

```sh
python3 -m pip install opencv-python numpy
ffmpeg -version
ffprobe -version
```

## 执行流程

以下命令适用于仓库根目录的平铺源码。完整目录结构可下载 shortfilm-gates-en.zip。证据目录必须尚不存在。

```sh
python3 audit.py scan /path/to/film.mp4 /path/to/evidence
python3 audit.py sample /path/to/evidence 0.1 0.3 0.6 1.5 2.75 4.9
python3 audit.py template /path/to/evidence Candidate-v1 opening egypt > /path/to/ledger.json
python3 audit.py check /path/to/ledger.json /path/to/evidence
```

模板初始状态为 PENDING。审片者查看原片、导出的图像和音频，填写每项的状态、事实、理由、审查者、时间和证据编号。需要时继续执行 `sample`，补充对应时刻。成片使用 `film` 阶段，覆盖全片事件和转场。

## 规则如何执行

- **证据绑定**　记录源视频、抽帧、音频的 SHA-256。检查文件是否变化、证据编号是否存在、证据是否接近填写的时间。
- **空间与动作**　空间关系需要可见证据。动作、转场和声音相关检查需要至少两个不同时间的样本。每个转场需要转场前、交接时和转场后的有序证据。
- **开场**　H01–H03 记录感官刺激、异常和欲望线索的时间窗口。H04 检查三个窗口是否在前 0.5 秒有共同交集。
- **全片**　事件区间须连续覆盖视频。已记录的反馈点须有对应证据。转场须有前后证据，项目可设置最大反馈间隔。
- **候选检测**　扫描黑场、冻结、静音、镜头变化，并用光流和图像混合特征标记抖动、叠化候选。每条候选需填写审查决定和理由。判为 issue 时停止。
- **项目规则**　可设置时长范围、画幅、音轨要求、音频峰值和最大反馈间隔。策略内容的哈希绑定到审查表，变更策略后需要重新审查。

使用生产规则示例时，生成模板和检查均须指定同一策略。

```sh
python3 audit.py template /path/to/evidence Candidate-v1 film egypt --policy production-example.json > /path/to/film-ledger.json
python3 audit.py check /path/to/film-ledger.json /path/to/evidence --policy production-example.json
```

示例策略要求 170–190 秒、16:9、有音轨、峰值不高于 −1 dB、反馈间隔不超过 3 秒。请按项目要求复制并修改策略。默认策略不强制这些项目参数。

## 填写示例

每项审查记录保留模板中的 name 和 tag，并填写如下字段。

```json
{
  "status": "PASS",
  "at": "Opening, 0.10 s",
  "fact": "The ruler's hand and the substitute are visible in separate regions.",
  "reason": "The layout makes the difference in control legible.",
  "reviewer": "reviewer-1",
  "time_s": 0.1,
  "evidence_ids": ["sample-00001"]
}
```

这只是格式示例。必须根据实际画面填写。检测候选在 `detector_review` 中以候选 ID 为键，填写 `decision`、`reason` 和 `reviewer`。决定可为 `intentional`、`false_positive` 或 `issue`。音频接近满幅时还需填写 `audio_peak` 的复核记录。

## 返回结果

| 退出码 | 含义 |
|---|---|
| 0 | 当前阶段的记录与证据检查通过 |
| 1 | 旧版结构检查输入无效 |
| 2 | 存在失败项 |
| 3 | 缺证据、证据不符或策略不满足 |
| 4 | 存在待审项 |

`gate.py check` 仅检查记录结构。开场和成片验收必须使用 `audit.py check`。

## 能力边界

光流和叠化检测可能误报或漏报。镜头运动、人物动作、遮挡、空间因果和情绪变化需要视觉模型或人工结合原片判断。代码验证证据文件与记录的对应关系，不能证明审查者描述真实，也不能测量观众的快感或保证传播效果。需要用真实观众数据验证相关假设。

## 测试

```sh
python3 -m unittest test_audit -v
```

测试覆盖通过、失败、待审、证据缺失、时间不符、策略变更、画幅限制、转场证据和检测问题阻断。
