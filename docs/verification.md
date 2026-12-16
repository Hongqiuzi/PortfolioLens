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

## Native Windows x64 release check (December 16, 2026)

- [First Windows Server 2025 run](https://github.com/Hongqiuzi/PortfolioLens/actions/runs/49735062534): a clean ZIP of `5cd3483` did not launch because Windows PowerShell could not find `Get-FileHash` after downloading the pinned uv wheel.
- [Passing Windows Server 2025 run](https://github.com/Hongqiuzi/PortfolioLens/actions/runs/49735420363): the revised `4a46142` ZIP retains mandatory SHA-256 verification, using .NET to hash and extract the wheel. The exact unmodified ZIP was extracted into a fresh directory with spaces and Chinese characters. The actual CMD launcher started in rules mode and emitted the English home URL after 19.3 seconds. Headless Chrome rendered five cards on the live default watch. The browser launch URL was captured in CI and handed to Chrome; no manual desktop double-click on the student's computer was exercised.
- With all source requests made to fail and the application restarted, it showed the same five cards, the original visible cache timestamp, and “Cached snapshot, not live.” A watch without an earlier snapshot returned an unavailable state and no borrowed cards. This was a simulated feed outage after setup, not installation with no connection.
- Independent Linux check: all 66 tests passed with the new replay/scoring tests and no model packages. No native Windows 10/11 home or campus-network, ARM64, or opt-in BGE compatibility claim is made.

## English curated replay

The [blind English headline audit](english-brief-audit.md) checked 30 supplied headlines (26 events) on three ET days. The title gate retained 3/10 grade-2 events on AI chips and 1/6 on NVDA. The release code and frozen findings can be replayed without network access. Separate live smoke checks still measure availability and rendering only, not live ranking accuracy.

## English intake follow-up (December 16, 2026)

The [independent dated replay and development-set regression](english-gate-validation.md) distinguish title-only changes from a conditional publisher-description test. Both existing archived audit commands still reproduce the frozen baseline, and all 93 current unit tests passed on the locked base environment. A synthetic feed-to-HTTP check demonstrated the explicitly corroborated NVIDIA match and rejected the same scenario without issuer evidence.

A real Linux HTTP check served default English, AI chips, NVDA, and Chinese AIoT; after a simulated feed outage and restart, each saved brief retained its timestamp and cards, and a never-opened watch did not borrow a cache. [Native Windows Server 2025 x64 CI](https://github.com/Hongqiuzi/PortfolioLens/actions/runs/49742437123/job/153234051646) passed the frozen production ZIP: real CMD startup, Chrome rendering, AI chips API budget/source checks, and the simulated cold-to-cached restart. Local Windows 10/11 on the student's device was not tested. Live response is not a measurement of event recall.
