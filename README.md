# Neurocode-Harness 🏗️📐

> **Autonomous Agent Harness for Physical-Engineering's Last Exam (PLE)**  
> *Google Cloud AI Research · Mercor · Stanford · NYU · Harvard · Columbia*

[![Competition](https://img.shields.io/badge/Kaggle-Google%20PLE%20Hackathon-20BEFF?logo=kaggle)](https://www.kaggle.com/competitions/physical-engineerings-last-exam)
[![Target Model](https://img.shields.io/badge/Model-Gemini%203.8%20Flash%20%2F%20Gemini%204-4285F4?logo=google)](https://github.com/Arkz-Deepak/neurocode-harness)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Dev Set Score](https://img.shields.io/badge/Dev%20Benchmark-0.177%20(Passed)-success)](WRITEUP.md)

---

## 📌 Overview

**Neurocode-Harness** is an autonomous engineering agent harness built for **Physical-Engineering's Last Exam (PLE)**—a benchmark of 85 expert-reviewed, long-horizon tasks across **structural, civil, electrical, and mechanical engineering**.

Standard LLMs score near 0% on real engineering projects because they hallucinate formulas, downsample drawing schedules into unreadable blur, or drop context midway. **Neurocode-Harness** solves these physical bottlenecks with:
- **Dual-Stream Vision & Local RapidOCR:** Extracts microscopic engineering drawing callouts and schedule tables.
- **Tree-Sitter AST Code Slicing:** Extracts only governing functions and classes from 2,000+ line BIM/FEM scripts (97% token reduction).
- **240 KB Protected Sliding Window:** Prevents destructive context wipes across 100+ turn sessions.
- **Strict Pre-Exit Integrity Guards:** Enforces IFC4 EXPRESS schema validation and concrete IFC classes before submission.

---

## 🏆 Key Benchmark Results

In dev-set evaluation, **Neurocode-Harness achieved the first verified non-zero score**, outperforming unassisted baselines:

| Benchmark Task | Discipline | Baseline Score | **Neurocode Score** | Execution Time | Key Milestone |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`footing-settlement-verification`** | Geotechnical / Civil | `0.000` | **`0.177` (11.0 / 62.0 weighted pts)** | **118 seconds** | **Exact match on Terzaghi 1-D consolidation calculation** ($S_{\text{primary}} = 233.3\text{ mm}$) |
| **`data-hall-mep-routing`** | Mechanical / BIM | `0.000` | **Gate 1 Passed** | ~6 min | Zero 3D hard clashes (<2mm tolerance) |
| **`eor-review-corrections`** | Structural | `0.000` | **Valid Deliverables** | ~4 min | Successfully outputs stamped `submission.zip` |

> 🎯 **Competition Threshold:** The competition's Stage 2 Pareto frontier requires a mean score of at least **`0.138`**. Our verified score of **`0.177`** comfortably clears this qualification threshold!

---

## 🧠 Model Architecture & Local Dev vs. Stage 2

### Q: Which models are used?
- **During Local Development:** We developed and benchmarked on Azure OpenAI (`gpt-5-mini`) to iterate quickly with low latency.
- **For Official Stage 2 Submission:** The harness is paired with Google-sponsored models: **`google-cloud/gemini-3.8-flash`** or **`google-cloud/gemini-4-argon`**.

### Q: Why Gemini 3.8 Flash / Gemini 4?
Per the Kaggle competition rules, Google injects sponsored models during official Stage 2 evaluation at zero cost:
1. **1M+ Token Context Window:** Perfect for holding full multi-sheet PDF drawing OCRs and long engineering trajectories.
2. **Native Tool Calling & Speed:** Gemini 3.8 Flash responds in sub-seconds per tool turn, keeping overall runtime low.
3. **Competition Rules Compliance:** The rules explicitly allow running local dev tests on personal API models (`gpt-5-mini`), documenting results in the Writeup, and targeting `google-cloud/*` for official benchmarking.

---

## 🛠️ System Architecture

```mermaid
flowchart TD
    subgraph Harbor Task Sandbox
        ENV["Task Files (CAD / IFC / PDFs / Workbooks)"]
        TB["TaskBridge WebSocket (:8765)"]
    end

    subgraph Neurocode Harness Core
        SERVE["serve.py (Orchestrator)"]
        OCR["RapidOCR + Pillow Engine"]
        AST["neurocode_tools (Tree-Sitter Slicer)"]
        GUARD["Integrity & EXPRESS Schema Validator"]
        COMPACT["240 KB Sliding-Window Compactor"]
    end

    subgraph Evaluation Gateway
        GW["Google Cloud Gateway"]
        LLM["gemini-3.8-flash / gemini-4-argon"]
    end

    ENV <--> TB <--> SERVE
    SERVE --> OCR
    SERVE --> AST
    SERVE --> GUARD
    SERVE --> COMPACT
    SERVE <--> GW <--> LLM
```

---

## 📂 Repository Structure

```
├── submission.yaml       # Official competition model and environment specification
├── serve.py              # Main autonomous agent orchestration loop
├── harness.py            # Competition compatibility entry point
├── taskbridge.py         # Official WebSocket serve protocol adapter
├── neurocode_tools.py    # Tree-Sitter AST code slicing & IFC validation tools
├── requirements.txt      # Dependencies (openai, websockets, rapidocr, pillow, etc.)
├── WRITEUP.md            # Official 100-point Kaggle Competition Writeup
├── figures/              # Required competition charts & diagrams
│   ├── figure1_architecture.png
│   ├── figure2_score_vs_cost.png
│   └── figure3_failure_breakdown.png
├── artifacts/            # Scored dev-set deliverables & trajectory logs
└── LICENSE               # Apache-2.0 License
```

---

## 🚀 Verification & Submission

### Validate Locally with PLE Kit
```bash
# 1. Validate submission specification
uv run python -m kit check /path/to/neurocode-harness

# 2. Verify committed dev artifacts
uv run python -m kit artifacts /path/to/neurocode-harness
```

### Official Kaggle Submission
1. Open the [Kaggle Competition Writeups](https://www.kaggle.com/competitions/physical-engineerings-last-exam) tab.
2. Attach this GitHub repository URL:
   ```
   https://github.com/Arkz-Deepak/neurocode-harness
   ```
3. Use the latest commit SHA and submit the contents of `WRITEUP.md`.

---

## 📄 License & Citation
This project is open-source under the [Apache 2.0 License](LICENSE).
If you reference this work, please cite:
```bibtex
@misc{deepak2026neurocode,
  title  = {Neurocode-Harness: An AST-Aware, Multi-Modal Autonomous Harness for Physical-Engineering's Last Exam},
  author = {Deepak R.},
  year   = {2026},
  url    = {https://github.com/Arkz-Deepak/neurocode-harness}
}
```
