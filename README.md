# MiniMax H3 Studio

One-click **MiniMax H3** for Windows: make **AI video with sound** (engine noise, sirens, dialogue, even Tamil speech) on your own **8 GB GPU laptop**, or on **Modal cloud** when you have no GPU.

From the Tamil tutorial on **[Stickman Updates Tamil](https://www.youtube.com/@stickman-updates-tamil)**.

**⬇ Download:** [MiniMax-H3-Studio.zip](https://github.com/neelan12/MiniMax-H3-Studio/releases/latest/download/MiniMax-H3-Studio.zip) → extract → double-click **`1 - Setup (first time only).bat`**

## What it does
- Downloads ComfyUI portable, the ComfyUI-GGUF node and the MiniMax H3 files (~32 GB) and puts every file in the right folder
- Opens **H3 Studio** in your browser (`http://127.0.0.1:7865`): Image, *Petti video* (camera reference) and Character sheet inputs, prompt, 5–15 s length
- **Laptop mode:** 8 GB VRAM, 864×480, about 10 minutes per 5 s shot, no credits, no limit
- **Cloud mode (optional):** Modal 48 GB GPU, 1344×768, about 4 minutes per shot, uses Modal's monthly free credit and stops at $29
- `PROMPTS.txt` has every prompt used in the video (police chase, tiger, Tamil talking head, product ad)

Full instructions: [`README.txt`](README.txt)

## Needs
Windows 10/11 · NVIDIA GPU with 8 GB VRAM or more · 16 GB RAM · ~40 GB free disk

## Licence
- H3 Studio scripts in this repo: MIT (see [`LICENSE`](LICENSE)).
- The **MiniMax H3 weights are not in this repo**; the setup downloads them. They are under the **MiniMax H3 Community License**, which is not an open-source licence: not licensed in the EU, UK, South Korea and USA; above $20M yearly revenue needs written permission from MiniMax; commercial products must show "MiniMax H3". Read it before commercial use: https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE
- Made with MiniMax H3. This is general information, not legal advice.
