# Windows x64 local startup

1. Download and fully extract the project ZIP to a writable folder. Double-click **Start_PortfolioLens.cmd** in the folder that contains **pyproject.toml** and **uv.lock**. Keep the console open.
2. Wait for **PortfolioLens running at http://127.0.0.1:8000/**. If your browser does not open automatically, enter that address on the same computer. The English experiment UI is at **http://127.0.0.1:8000/review**.
3. Choose an English sector such as **AI chips**, enter a company such as **NVIDIA**, or switch to **中文** for the China watch topics and look at the source and ranker status. **Double-click starts in rules mode** without installing PyTorch or downloading BGE weights. First-time setup still needs the locked base packages, and news updates need reachable feeds.

## Try the optional BGE model

Open **Command Prompt** in the extracted folder, close any existing PortfolioLens window, and run:

```cmd
Start_PortfolioLens.cmd --with-bge
```

The launcher verifies its pinned uv download and syncs from **uv.lock**. The opt-in installs the experiment packages; the first use after switching to **中文** may also download BGE weights. The live English brief still uses rules. If optional package sync fails, the launcher tries the locked base packages instead. If BGE cannot load after startup, the app labels its rules fallback. A server startup error itself never triggers a second launch.

Close the window or press **Ctrl+C** to stop. Run the same opt-in command again to retry model setup, or double-click to return to rules. **Start_PortfolioLens.cmd --rules-only** is an explicit alias for the default. MiniLM methods on the English review page still need the experiment packages and corresponding weights.

## If port 8000 is occupied

Stop the previous PortfolioLens window first. To use a different port, run these commands from Command Prompt in the extracted folder, using the pinned uv executable from a previous launcher attempt:

```cmd
.runtime\uv.exe sync --locked --inexact --python 3.12
.runtime\uv.exe run --no-sync --python 3.12 python -m scripts.app --open-browser --rules-only --port 8001
```

Open **http://127.0.0.1:8001/** if needed. To use the model instead, add **--extra experiment** to the sync command and replace **--rules-only** with **--with-bge** in the run command. If the pinned uv executable was never installed, use the manual **uv** instructions in the README.

## Native smoke checklist

- Use a freshly extracted ZIP on Windows x64, ideally in a path containing spaces; do not carry over an existing project **.venv**. Check the console and the localhost URL before claiming setup succeeded.
- On normal start, open **AI chips**, then switch to **中文** and open **AIoT / 海康** and confirm the UI labels rules mode without installing the optional model packages. If source access fails, check that the error or stale snapshot is not presented as new.
- Stop the server and repeat with **--with-bge** if you want to test the optional path. Switch to **中文** and check whether the page reports BGE ranking or clearly labels fallback; source access and model availability are separate from server startup.
- With a previous instance occupying port 8000, check that the new launcher reports startup failure rather than trying to launch a second server. Close only the instance you started.
- Record the commit, Windows version, cold setup time, ranker mode, and any failing downloads. Linux HTTP tests and static launcher checks are not a Windows acceptance result.

A fresh ZIP using the revised launcher passed on [GitHub-hosted Windows Server 2025 x64](https://github.com/Hongqiuzi/PortfolioLens/actions/runs/49735420363): real CMD startup, an English brief in Chrome, and a saved snapshot after a simulated feed outage and restart. This does not establish launch on your Windows device or connectivity on your network. If you use an earlier ZIP and the console reports `Get-FileHash` is not recognized, download the current ZIP rather than bypassing the checksum.
