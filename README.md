# BabilGemV5Lite

A portable real-time translation and inpainting tool designed for Visual Novels and games. Extracts text directly from memory via LunaHook or captures screen dialogue via OCR, translates it, and seamlessly inpaints speech bubbles.

---

## Features

* **Memory Hook (LunaHook):** Intercepts game text directly from RAM for 32-bit and 64-bit processes.
* **Screen OCR (DirectML PP-OCRv6):** GPU-accelerated text detection and recognition from game windows.
* **Manga Inpainting (AOT-GAN):** Erases original dialogue and restores underlying art textures.
* **Local Offline Translation (Vulkan LLM):** Runs quantized GGUF models locally (Hy-MT3 by Tencent, Gemma 4 by TheStageAI, PLaMo 3 Translate by Preferred Networks) via Vulkan GPU acceleration.
* **Window Upscaling (Anime4K):** Real-time shader upscaling for windowed games.
* **100% Portable:** Fully self-contained. Embedded Python runtime. No writes to AppData, registry, or external drives.

---

## Quick Start

Simply double-click `run.bat`.
* **Zero prerequisites:** Python is not required to be installed on your system.
* On the first run, `run.bat` automatically configures the embedded Python runtime, installs dependencies, downloads AI models from Hugging Face, and launches the application.
* Subsequent runs start instantly.

---

## Model Repository

AI models are hosted on Hugging Face and downloaded automatically on setup:
* [Maverick21125/BabilGemV5Lite-Models](https://huggingface.co/Maverick21125/BabilGemV5Lite-Models)

---

## Acknowledgements & Third-Party Credits

BabilGemV5Lite is powered by several fantastic open-source projects, AI models, and tools. Third-party binaries and models are fetched automatically on-demand during setup from their official upstream repositories:

* **[LunaHook / LunaTranslator](https://github.com/HIllya51/LunaTranslator)** by HIllya51
  * *Role:* Real-time 32-bit & 64-bit game process memory text hooking.
  * *License:* GPL-3.0
* **[Magpie](https://github.com/Blinue/Magpie)** by Blinue
  * *Role:* Real-time window and game shader upscaling framework.
  * *License:* GPL-3.0
* **[Anime4K](https://github.com/bloc97/Anime4K)** by bloc97
  * *Role:* High-quality anime shader upscaling and line reconstruction algorithms.
  * *License:* MIT
* **[PaddleOCR (PP-OCRv6)](https://github.com/PaddlePaddle/PaddleOCR)** by Baidu
  * *Role:* Ultra-fast GPU-accelerated East Asian text detection and recognition models.
  * *Runtime:* Executed via RapidOCR and DirectML (DirectX 12).
  * *License:* Apache-2.0
* **[Manga Inpainting AOT](https://github.com/zyddnys/manga-image-translator)** by zyddnys (manga-image-translator)
  * *Role:* Fine-tuned deep learning inpainting model specialized in Japanese manga, comic art, and Visual Novel dialogue bubble removal and art texture restoration.
  * *Format:* DirectML-optimized ONNX model (`aot.onnx`), based on the manga-image-translator inpainting weights and downloaded automatically from Hugging Face.
  * *License:* GPL-3.0 (weights) / Apache-2.0 (architecture) / MIT (ONNX export)
* **[LaMa Inpainting (Carve/LaMa-ONNX)](https://huggingface.co/Carve/LaMa-ONNX)** by Carve (based on [advimman/lama](https://github.com/advimman/lama))
  * *Role:* High-resolution Large Mask Inpainting model for clean dialogue removal and complex background reconstruction.
  * *Format:* DirectML-optimized static ONNX model (`lama_dml_opt.onnx`), patched for DirectX 12 GPU execution and downloaded automatically from Hugging Face.
  * *License:* Apache-2.0
* **[Hy-MT3 GGUF](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF)** ([7B GGUF](https://huggingface.co/tencent/Hy-MT3-7B-GGUF)) by Tencent
  * *Role:* Next-generation multilingual neural translation models (1.8B and 7B, supporting 102 languages) for fast, local 100% offline translation and game localization.
  * *Runtime:* Accelerated via `llama-cpp-python` with Vulkan GPU backend.
  * *License:* Apache-2.0
* **[Gemma 4 GGUF](https://huggingface.co/TheStageAI/gemma-4-E2B-it-GGUF)** ([E4B GGUF](https://huggingface.co/TheStageAI/gemma-4-E4B-it-GGUF)) by TheStageAI (based on Google Gemma)
  * *Role:* Lightweight quantized instruction and translation models (E2B and E4B) for local text generation and translation.
  * *Runtime:* Accelerated via `llama-cpp-python` with Vulkan GPU backend.
  * *License:* Apache-2.0
* **[PLaMo 3 Translate GGUF](https://huggingface.co/pfnet/plamo-3-translate-0.8b-GGUF)** ([2B GGUF](https://huggingface.co/pfnet/plamo-3-translate-2b-GGUF)) by Preferred Networks (PFN)
  * *Role:* Lightweight JA↔EN focused and multilingual local translation models (0.8B and 2B) using the PFML3 prompt format.
  * *Runtime:* Accelerated via `llama-cpp-python` with Vulkan GPU backend.
  * *License:* [PLaMo Community License](https://plamo.preferredai.jp/info/plamo-community-license-en)
* **[RapidOCR](https://github.com/RapidAI/RapidOCR)** by RapidAI
  * *Role:* Cross-platform ONNX runtime wrapper for PP-OCR inference.
  * *License:* Apache-2.0

---

## License

Open-source under MIT License.
