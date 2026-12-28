# 本地 OCR 模型目录（选型 + 资源门槛）

本文件回答两个问题：**"本机跑得动哪个？"** 与 **"这个模型到底要装什么、要多少显存？"**。
数据截至 **2026-12-28**；每条都给来源，官方没公布的标「估算」。机器可读版本在
[../scripts/catalog.json](../scripts/catalog.json)，排序建议用 `python scripts/recommend.py`。

> 先别急着 OCR：**有文字层的 PDF 不需要 OCR**。`pdftotext paper.pdf -` 或 `pypdf` 能读出连贯文字，
> 就先用文字层（零误差、零显存），只在扫描件/图片/乱码时才上模型。
> MinerU 的 `flash` 档、Marker、Docling 都会自动优先走文字层。

---

## 1. MinerU 本地推理到底需要什么

MinerU 4.x 把"质量"和"运行时"拆开了：**tier 决定质量档，engine 决定用哪套推理栈**，两者独立配置
（[官方 Tiers and Runtimes](https://opendatalab.github.io/MinerU/usage/tiers/)）。

### 1.1 四个档位

| tier | 干什么 | 本地执行 | 模型体积 | 公开分（OmniDocBench 1.6） |
|---|---|---|---|---|
| `flash` | 快速预览 / 建索引 / 原生文档 | 原生 PDF 文字层 + Flash OCR（扫描件） | 最小 | 官方未单列 |
| `basic` | OCR + 公式 + 表格 | ONNX/Torch 小模型，**不需要 VLM** | 小模型包约 **400 MB** | **93.07** |
| `standard` | 复杂版面 / 高质量 | 小模型 + **VLM** | VLM 权重数 GB（估算） | **95.71** |
| `advanced` | 更高质量诉求 | 同 standard 的模型，更多推理计算 | 同上（不额外下权重） | 官方未单列 |

`advanced` **不下载独立权重**，复用 standard 的模型，只是算得更多——所以磁盘按 standard 估就够。

### 1.2 硬门槛（官方口径）

| 项 | 要求 | 出处 |
|---|---|---|
| Python | **>= 3.11, < 3.15**（装的时候注意，容易和项目解释器冲突 → 单独 venv） | README / PyPI |
| 内存 | 高吞吐本地部署**建议 >= 16 GB** | tiers 文档 |
| 显存 | NVIDIA 上 **8 GB 只是"规划起点"，不是任何工作负载的保证**；Auto 模式只在独显**显存 >= 6 GB** 时才用 GPU | tiers 文档 |
| Apple Silicon | **>= 16 GB 统一内存** + 直接装在 macOS（不要容器） | tiers 文档 |
| 磁盘 | basic 模型包 ~400 MB；standard/advanced 另加 VLM 权重（估算数 GB） | README |
| 网络 | 首次运行会**下载模型**（需要联网一次），之后可离线 | README |

### 1.3 运行时矩阵（决定你装哪个 extra）

| 环境 | 小模型后端 | VLM 引擎 |
|---|---|---|
| Apple Silicon / MPS | Torch / MPS | llama.cpp / Metal |
| Windows x64（base 包） | ONNX / GPU（DirectML、WebGPU）或 CPU | llama.cpp |
| Linux x86_64/aarch64（base 包） | ONNX / WebGPU 或 CPU | llama.cpp |
| Linux + 加速卡 + `mineru[full]` | Torch | **vLLM**（否则 LMDeploy） |
| Windows + 加速卡 + `mineru[full]` | Torch | **LMDeploy** |
| 纯 CPU | ONNX / CPU | llama.cpp |

即：`pip install mineru` 就能 CPU 跑 basic、GPU 用 ONNX/WebGPU 跑 basic；**要高吞吐的 standard 才需要 `mineru[full]`（Linux→vLLM，Windows→LMDeploy）**。

### 1.4 官方自动档位推荐（拿来做自检）

- 有 GPU → 四档全开；
- 纯 CPU 且 **>= 12 逻辑核** → 最高到 `standard`；**4–11 核** → 只能 `basic`；**< 4 核** → 只能 `flash`。

`mineru-kit hardware info --json` 会给出本机硬件、已装运行时、生效配置与校准记录（只读，不下载权重）。

### 1.5 装法

```bash
# 独立 venv（强烈建议：MinerU 要求 Python 3.11–3.14）
uv venv ~/research-skills-dependencies/venvs/mineru-ocr-local --python 3.12
# 日常用（CPU / ONNX / WebGPU）
uv pip install --python ~/research-skills-dependencies/venvs/mineru-ocr-local/bin/python -U "mineru>=4.0,<5"
# Linux 追高吞吐（vLLM）
uv pip install --python .../bin/python -U "mineru[full]>=4.0,<5"

mineru-kit parse paper.pdf -o paper.md --tier standard
```

本 skill 的对应后端：`mineru-local-basic`（basic）、`mineru-local-vlm`（standard）。

### 1.6 许可要注意

MinerU 是 **MinerU Open Source License**（Apache-2.0 **加附加条款**），**不是**纯 Apache-2.0。
商用/再分发前读 [LICENSE.md](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md)。
另：MinerU 内部**内嵌了 PaddleOCR 的版面/检测/公式模型**（README 致谢里写明），这也是它和百度系模型的渊源。

---

## 2. 百度系（PaddleOCR 家族）怎么选

同一个仓库下其实有**三条不同路线**，别混：

| 路线 | 是什么 | 出 Markdown？ | 显存 | 适合 |
|---|---|---|---|---|
| **PP-OCRv5 / v6**（检测+识别） | 纯文字检测 + 识别，无版面概念 | ✗ 只有文字行/框 | CPU 实时 | 只要字、不要版式；票据/车牌/截图 |
| **PP-StructureV3** | 流水线：版面 + 表格结构 + 公式 → Markdown/JSON | ✓ | 低（CPU 可跑） | 表格多的报告；要可解释的中间结果 |
| **PaddleOCR-VL 0.9B** | 端到端 VLM：NaViT 编码器 + ERNIE-4.5-0.3B | ✓ | **6–8 GB 量级** | 论文/多语种/公式，同尺寸最强 |

补充事实：

- **PaddleOCR-VL** 支持 **109 种语言**（含阿拉伯、印地、泰、西里尔），文本/表格/公式/图表统一处理，
  许可 **Apache-2.0**（商用条款干净，这也是它相对 MinerU 的一个实际优势）。
  推理两条路：官方 `paddleocr` pipeline，或把 0.9B 当普通 VLM 用 vLLM / transformers（[模型卡](https://huggingface.co/PaddlePaddle/PaddleOCR-VL)）。
- 版本在快跑：`PaddleOCR-VL-1.6`、`PaddleOCR-VL-1.8` 已出；用**别人的横评**看它时要看清版本号
  （MinerU 4.5 README 里给的对标数字是 1.8 的：Real5 94.67 / Wild 91.18）。
- 装法：`pip install paddlepaddle-gpu==3.2.1` + `pip install -U "paddleocr[doc-parser]>=3.4.0"`；
  CLI 是 `paddleocr doc_parser -i x.png --pipeline_version v1`。
- **PaddleOCR 3.x 的 CLI 形态在小版本间改过**，所以本 skill 用"跑完在输出目录里找最新 .md"的方式归一化产物；
  真失败时会把 stdout 原样打出来，照着调 `invoke.command` 即可。
- bf16 权重约 1.8 GB（0.9B × 2 字节）；但流水线还要加载 PP-DocLayoutV2 版面模型，**整条链才到 6–8 GB 量级**（估算，官方未公布单一数字）。

本 skill 对应后端：`paddleocr-vl`、`ppstructurev3`。

---

## 3. 其它本地模型

| 模型 | 权重来源 | 推理栈 | 显存 | 磁盘 | 语言 | 公式 | 许可 | 一句话 |
|---|---|---|---|---|---|---|---|---|
| **DeepSeek-OCR**（3B） | HF `deepseek-ai/DeepSeek-OCR` | vLLM（官方 recipe）/ transformers | 12 GB 起，16 GB 稳 | ~12 GB | 中英 | LaTeX | 见模型卡（未核实） | 视觉 token 压缩路线，单卡吞吐高，A100 上 PDF 并发约 2500 tokens/s |
| **dots.ocr**（1.7B + NaViT） | HF `rednote-hilab/dots.ocr` | vLLM / transformers | **随分辨率涨**：1200×800 在 T4 约 11 GB | ~8 GB | 100 种 | LaTeX | 见仓库（未核实） | OmniDocBench 曾报 SOTA；长文档偶有重复输出 |
| **olmOCR-2**（7B FP8） | HF `allenai/olmOCR-2-7B-1025-FP8` | vLLM（`max_model_len 16384`, `gpu_memory_utilization 0.9`） | 16 GB 勉强、**24 GB 舒服** | ~20 GB | 英文为主 | LaTeX | Apache-2.0（依仓库） | 专为学术 PDF 训练，有 olmOCR-Bench |
| **Granite-Docling 258M** | HF `ibm-granite/granite-docling-258M` | transformers / docling | CPU 可跑，2 GB 够 | ~1 GB | 中英 | LaTeX | Apache-2.0（依模型卡） | 输出 DocTags 不是 Markdown；精度低，胜在零门槛 |
| **Marker**（Surya+texify） | 随包下载 | `pip install marker-pdf` | 4 GB 起 | ~4 GB | 多语种 | LaTeX | **GPL-3.0 + 权重商用限制** | 工程成熟、CLI 好用；**商用先读许可，别默认 Apache** |
| **Qwen3-VL-8B** 等通用 VLM | HF | vLLM | 16–24 GB | ~17 GB | 多语种 | 一般 | 按模型卡 | 抢救怪版式时的兜底，不是专用 OCR，排版一致性差些 |

**显存怎么估**（自己算比记数字可靠）：

```
权重显存 ≈ 参数量 × 每参数字节数      # bf16=2, fp8/int8=1, 4bit≈0.5
总显存   ≈ 权重 + KV cache + 视觉token(随分辨率线性涨) + 框架开销(1–2 GB)
```

所以 0.9B bf16 ≈ 1.8 GB 权重，但**整条流水线**到 6–8 GB；3B bf16 ≈ 6 GB 权重，16 GB 卡才有余量谈并发。
分辨率是隐藏成本：dots.ocr、DeepSeek-OCR 的显存都随图像尺寸涨，降分辨率是最有效的省显存手段（也是掉精度的第一因）。

---

## 4. 按硬件档位选

| 本机条件 | 首选 | 次选 | 别碰 |
|---|---|---|---|
| 无独显 / 只有核显 | `mineru-local-basic`（CPU/ONNX）、`ppstructurev3` | `granite-docling-258m`、`marker`(CPU) | 任何 VLM 档 |
| 8 GB 显存 | `paddleocr-vl`（把分辨率调小） | `mineru-local-basic` + GPU、`marker` | standard/advanced 高并发、olmOCR-2 |
| 12–16 GB 显存 | `mineru-local-vlm`(standard)、`paddleocr-vl` | `dots-ocr`、`deepseek-ocr` | olmOCR-2 用默认 recipe |
| 24 GB+ | `olmocr-2`、`mineru-local-vlm`(advanced) | `dots-ocr` 全分辨率 | — |
| Apple Silicon ≥16 GB 统一内存 | MinerU（MPS + llama.cpp） | `paddleocr-vl`（MPS 支持有限，实测优先 MinerU） | 依赖 CUDA 的方案 |
| 内存 < 8 GB | 云端 API | — | 所有本地模型 |

**注意"统一内存"**：Apple Silicon 上显存和内存是同一池子，别把两个数字相加。

---

## 5. 精度证据（都能点开）

| 结论 | 来源 |
|---|---|
| MinerU 4.5 Standard = 95.71 / Real5 95.07 / Wild 91.85（OmniDocBench 1.6） | [MinerU README](https://github.com/opendatalab/MinerU) |
| MinerU 4.5 Basic = 93.07，小模型包 ~400 MB | 同上 |
| PaddleOCR-VL 0.9B 的 OmniDocBench v1.0/v1.5 对比与 109 语种 | [模型卡](https://huggingface.co/PaddlePaddle/PaddleOCR-VL) · [arXiv 2510.14528](https://arxiv.org/abs/2510.14528) |
| PaddleOCR-VL-1.8 的 Real5 94.67 / Wild 91.18（由 MinerU 侧给出） | MinerU README |
| DeepSeek-OCR 的压缩路线与推理配方 | [arXiv 2510.18234](https://arxiv.org/abs/2510.18234) · [repo](https://github.com/deepseek-ai/DeepSeek-OCR) |
| MinerU 2.5 的解耦 VLM 设计 | [arXiv 2509.22186](https://arxiv.org/abs/2509.22186) |

**基准不能直接当结论用**：OmniDocBench 的分数取决于版本（1.0/1.5/1.6 不可混比）、指标聚合方式和是否用 GT 版面。
本仓库的立场是——**先用你的真实论文抽 3–5 页做 A/B**，再决定给哪篇论文用哪个后端；分数只用来排除明显不够的选项。

## 6. 常见坑

1. **Python 版本打架**：MinerU 要 3.11–3.14，很多项目还在 3.9/3.10 → 一定单独 venv。
2. **首跑要联网**：权重是运行时下载的，离线机器要先在有网环境拉好再拷。
3. **量化换显存也换精度**：FP8/4bit 能进 16 GB，但公式和细表格最先崩。
4. **长文档重复**：VLM 类（dots.ocr、DeepSeek-OCR）长文档会出现段落复读，按页切再拼更稳。
5. **"支持 Markdown" ≠ "支持公式"**：有些模型只给纯文本行，公式会被拍平成乱码；选型时看 `output.formula` 字段。
6. **许可**：MinerU（Apache+附加）、PaddleOCR-VL（Apache-2.0）、Marker（GPL+商用限制）各不相同；`catalog.json` 里 `license_verified=false` 的，商用前必须自己核对。
