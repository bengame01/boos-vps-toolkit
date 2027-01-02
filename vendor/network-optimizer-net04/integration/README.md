# NET-04 / Toolkit v1.0.5 option 18 preview
Source: read-only GitHub main inspection of bengame01/boos-vps-toolkit (VERSION 1.0.5), exact four file digests in stage-preview.py. The historical NET-03 overlay targeted RC1; this preview uses the current menu and helpers instead.

Use a clean local copy of that exact Toolkit snapshot. Do not use an installed production directory for executing the preview. As a normal user in an isolated shell:
```sh
python3 -B integration/stage-preview.py /path/to/toolkit-v1.0.5 ./toolkit-net04-preview
bash ./toolkit-net04-preview/toolkit-menu 18
```
Only 18/network-optimizer can run in the resulting preview; deliberately excludes install.sh, updater, boos launcher, other modules and service operations. All four Python module hashes are pinned into the isolated menu. No modification of the source. Other Toolkit menu entries retained as source text for review, but blocked in preview. For future actual integration use the patch_menu adapter (not the preview guard), re-audit current main, bundle manifest, release scope and full regressions before publishing. Do not copy this preview over /opt or /usr/local. No automatic updater change.
