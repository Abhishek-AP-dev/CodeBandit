# Setting up the local model (Ollama)


The local model is the backup for when Gemini is busy, and it lets the app work with no key or internet. It runs on your own computer through [Ollama](https://ollama.com), a free program that downloads open AI models and serves them at `http://localhost:11434`.

## 1. Install Ollama

Download the Windows installer from [ollama.com/download](https://ollama.com/download) and run it. Ollama then starts by itself and runs in the background, with a llama icon in the system tray. Check it's working:

```powershell
ollama --version
```

## 2. Pick a model for your computer

The default is **`qwen2.5-coder:7b`**, a model trained specially on code, which matters for spotting security bugs. The number before the `b` is how many billion parameters it has. More parameters means better reviews, but it needs more memory and runs slower.

| Your computer | Model to use | Download size |
|---|---|---|
| NVIDIA graphics card with 8 GB or more, or 16 GB+ RAM (the default) | `qwen2.5-coder:7b` | about 4.7 GB |
| 8 GB RAM, no separate graphics card | `qwen2.5-coder:3b` | about 1.9 GB |
| Older or low-memory laptop | `qwen2.5-coder:1.5b` | about 1 GB |

To check your computer: open Task Manager (Ctrl+Shift+Esc), go to **Performance**, and look at **Memory** for RAM and **GPU** for "Dedicated GPU memory". Models with `coder` in the name do better on this app than general chat models of the same size.

## 3. Download the model

```powershell
ollama pull qwen2.5-coder:7b
```

You only do this once. To see which models you have, run `ollama list`.

## 4. Tell the app which model to use

Open your **`.env`** file. This is the only file you change. Set:

```
AI_PROVIDER=auto
OLLAMA_MODEL=qwen2.5-coder:7b
OLLAMA_URL=http://localhost:11434
```

- Use the exact name you pulled in step 3, including the part after the colon.
- If you leave `OLLAMA_MODEL` out, the app uses `qwen2.5-coder:7b`.
- To use only the local model, set `AI_PROVIDER=ollama`.
- Restart the app (`streamlit run app.py`) after changing `.env`.

## 5. Check it works

```powershell
ollama run qwen2.5-coder:7b "Say OK"
ollama ps
```

The first command should answer "OK". Run `ollama ps` while it's loaded: the **PROCESSOR** column should say `100% GPU` if your graphics card is doing the work. If it says `CPU`, it still works, just more slowly.

On the app page, each scan shows **"Answered by: …"**, so you can see whether Gemini or the local model replied.

## If something goes wrong

| Message in the app | Fix |
|---|---|
| "The local model isn't reachable" | Ollama isn't running. Start the Ollama app from the Start menu |
| "The local model 'X' isn't downloaded" | Run `ollama pull X`, or fix the spelling of `OLLAMA_MODEL` in `.env` |
| "The local model didn't answer within 180 seconds" | The model is too big for your computer. Pick a smaller one from the table |

Local models are free and private, but even the 7B model finds fewer issues than Gemini.
