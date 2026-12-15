# Windows x64 local startup

1. Download and fully extract the project ZIP to a writable folder. Double-click **Start_PortfolioLens.cmd** in the folder that contains **pyproject.toml** and **uv.lock**. Keep the console open.
2. Wait for **PortfolioLens running at http://127.0.0.1:8000/**. If your browser does not open automatically, enter that address on the same computer. The English experiment UI is at **http://127.0.0.1:8000/review**.
3. Select a watch topic and look at the source and ranker status. The first brief using Chinese BGE may download model weights. If BGE cannot load, the brief can fall back to rules; news updates still require reachable sources.

The launcher verifies its pinned uv download and syncs from **uv.lock**, not a new dependency resolution. If synchronizing the experiment packages fails, it tries the locked base packages and starts in explicit rules-only mode. It does not restart the server with a different mode when the server itself fails. If you want rules-only from the start, open Command Prompt in the extracted folder and run:

```cmd
Start_PortfolioLens.cmd --rules-only
```

Close the window or press **Ctrl+C** to stop. Double-click the launcher again to retry normal model setup. Rules-only mode needs base packages on first use, and does not enable the MiniLM methods in the English review interface unless their extra dependencies have already been installed.

## If port 8000 is occupied

Stop the previous PortfolioLens window first. To use a different port, run these commands from Command Prompt in the extracted folder, using the pinned uv executable from a previous launcher attempt:

```cmd
.runtime\uv.exe sync --locked --inexact --python 3.12
.runtime\uv.exe run --no-sync --python 3.12 python -m scripts.app --open-browser --rules-only --port 8001
```

Open **http://127.0.0.1:8001/** if needed. To use the model instead, add **--extra experiment** to the sync command and omit **--rules-only** from the run command. If the pinned uv executable was never installed, use the manual **uv** instructions in the README.

## Native smoke checklist

- Use a freshly extracted ZIP on Windows x64, ideally in a path containing spaces; do not carry over an existing project **.venv**. Check the console and the localhost URL before claiming setup succeeded.
- On normal start, open **全部 AI** and **AIoT / 海康** and check whether the page reports actual BGE ranking or the fallback; source access and model availability are separate from server startup.
- Stop the server and repeat with **--rules-only**. Confirm the UI starts and labels rule-based ranking instead of trying to fetch BGE weights. If source access fails, confirm that the error or stale snapshot does not claim to be new.
- With a previous instance occupying port 8000, check that the new launcher reports startup failure rather than trying to launch a second server. Close only the instance you started.
- Record the commit, Windows version, cold setup time, ranker mode, and any failing downloads. Linux HTTP tests and static launcher checks are not a Windows acceptance result.
