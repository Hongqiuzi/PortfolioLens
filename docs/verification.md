# Verification notes

## Controlled English experiment

A fresh locked Linux CPU environment reproduced the repository's dataset hash, grouped split, epoch logs, frozen and fine-tuned rankings, and both sentence- and article-level metrics exactly. It regenerated the benchmark chart from the result JSON. This checks reproducibility under the pinned data and model setup; it does not add an independent split.

```bash
uv sync --locked --python 3.12 --extra experiment
uv run --no-sync python scripts/audit.py --download
uv run --no-sync python -m scripts.dataset
uv run --no-sync python -m scripts.experiment
uv run --no-sync python -m scripts.plot_results
uv run --no-sync python -m scripts.diagnose_english
uv run --no-sync python -m unittest discover -s tests -v
```

## Local brief

The integrated suite passed 43 unit tests. Chromium loaded the live China AI brief, switched to the AIoT/Hikvision preset, preserved the selection across reload, and ran the English sample through the TF-IDF endpoint. Both China presets showed four reachable source entries at the successful check. This smoke test exercised source transparency and interaction, not relevance accuracy.

- The base-only Linux setup served the home page, review page, and live AIoT brief with no torch or transformers installed. Starting a second server on an occupied port failed without taking down the first server.
- Chromium with deterministic fixtures verified the five-item budget, separate background, phone-width layout, source notes, persisted topic, loading states, stale fallback, and switching topics while an older response was pending.
- The Windows x64 lock resolution and launcher format were checked, but a native Windows double-click and news-feed access on the user's network were **not** verified. For the exact native checklist see [Windows startup](windows.md).
- The local brief depends on the sources that respond to the current query. A successful live smoke test describes a specific time and network, not guaranteed availability or accuracy.

## English-first release

From a freshly extracted Git ZIP, the locked base installed without Torch or Transformers. A real Chromium run opened the live English default and the separate model-review page. Live requests returned English results for **AI chips** and **NVDA** and retained the existing Chinese **AIoT/Hikvision** route. A narrow custom watch (Lithium recycling) was accepted but returned no qualifying events during that check; the app displayed an honest empty result. Headline relevance and breadth of live coverage have not been measured.

The browser fixtures checked automatic reload of the selected watch, add/remove saved watches, independent English/Chinese preferences, localized source timestamps, mobile width, and stale/empty/failure states. Forced-feed-failure testing after restarting the process confirmed the two languages' snapshots remained separate and visibly dated. Windows x64 dependency resolution and archive contents were checked; a native double-click on the user's PC was not.
