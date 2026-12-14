# BabilGemV5Lite

A portable real-time translation and inpainting tool designed for Visual Novels and games. Powered by a lightweight **.NET 10 WPF native UI (`BabilUI`)** and an isolated **DirectML + Vulkan Python inference backend**, it captures text directly from RAM via LunaHook or screen OCR, translates it locally or online, and seamlessly inpaints dialogue bubbles in real time.

---

## Features

* **Native Modern Desktop UI (C# WPF on .NET 10):** Frameless, flicker-free interface featuring a custom theme studio (20 curated dark & light themes, 2/3-stop gradient editor, smart color-harmony engine, and persistent saved custom themes) paired with a theme-reactive Tower of Babel logo & taskbar icon.
* **Memory Hook (LunaHook):** Intercepts game text directly from RAM for 32-bit and 64-bit processes with a 3-column live stream and dual-translation support.
* **Screen OCR (DirectML PP-OCRv6):** GPU-accelerated text detection and recognition from game windows.
* **Manga Inpainting (AOT-GAN & LaMa DirectML):** Erases original dialogue, restores underlying art textures, and renders crisp FreeType2 anti-aliased translations back into bubbles.
* **Local Offline Translation (Vulkan LLM):** Runs quantized GGUF models locally (Hy-MT3 by Tencent, Gemma 4 by TheStageAI, PLaMo 3 Translate by Preferred Networks) via Vulkan GPU acceleration.
* **Window Upscaling (Anime4K / Magpie):** Real-time shader upscaling and borderless capture for windowed games.
* **100% Portable & Auto-Updating:** Self-contained setup via `run.bat`. Embedded Python & portable `.NET 10` Windows Desktop Runtime (zero PySide6/Qt footprint). No writes to AppData or registry.

---

## Quick Start

Simply double-click `run.bat`.
* **Zero prerequisites:** Neither Python nor .NET needs to be preinstalled.
* On the first run, `run.bat` automatically installs embedded Python 3.10, portable `.NET 10` Windows Desktop Runtime, DirectML/Vulkan packages, Node.js, AI models from Hugging Face, LunaHook, and Magpie, then launches `BabilUI.dll`.
* Existing installations automatically upgrade from legacy releases via `run.bat` while preserving user configurations and downloaded models.

---

## Building from Source (Optional)

End-user binaries (`tools/babil_ui/BabilUI.dll` and `tools/box_overlay/BabilBoxOverlay.dll`) are already included ready-to-run. To rebuild the C# components from source with the .NET 10 SDK:

* **Main UI:** `BabilDesktop\build.bat`
* **Box Overlay:** `BabilBoxOverlay\build.bat`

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
