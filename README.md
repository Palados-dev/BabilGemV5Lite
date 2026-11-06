# BabilGemV5Lite

A portable real-time translation and inpainting tool designed for Visual Novels and games. Extracts text directly from memory via LunaHook or captures screen dialogue via OCR, translates it, and seamlessly inpaints speech bubbles.

---

## Features

* **Memory Hook (LunaHook):** Intercepts game text directly from RAM for 32-bit and 64-bit processes.
* **Screen OCR (DirectML PP-OCRv6):** GPU-accelerated text detection and recognition from game windows.
* **Manga Inpainting (AOT-GAN):** Erases original dialogue and restores underlying art textures.
* **Local Offline Translation (Vulkan LLM):** Runs GGUF translation models locally via Vulkan GPU acceleration.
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

## License

Open-source under MIT License.
