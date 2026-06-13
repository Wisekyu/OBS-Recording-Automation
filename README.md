# OBS game replay automation

This folder contains a macOS watcher that starts OBS and starts the OBS replay buffer when it sees a game process.

It detects:

- Steam games whose process command contains `steamapps/common`
- macOS app bundles whose `LSApplicationCategoryType` is `public.app-category.games`
- Extra apps or process matches you add in `~/.config/obs-game-replay/config.json`

It excludes GeForceNOW's background container by default, because that process can stay alive even when the visible GeForceNOW app is closed.
When a GeForce NOW process becomes visible, it is treated as an active game/session and will start OBS Replay Buffer.

## Required OBS settings

In OBS:

1. Open **Settings > Output > Replay Buffer**.
2. Enable the replay buffer and choose a length.
3. Open **Tools > WebSocket Server Settings**.
4. Enable the WebSocket server. Port `4455` is fine.

This watcher can set `server_enabled` in OBS's config file, but OBS may need to be restarted afterward:

```sh
python3 /Users/kyuhyunkim/Documents/Codex/2026-06-11/make-it-so-that-whenever-i/obs_game_replay_watcher.py --enable-obs-websocket-config
```

## Status checks

Run:

```sh
python3 /Users/kyuhyunkim/Documents/Codex/2026-06-11/make-it-so-that-whenever-i/obs_game_replay_watcher.py --status
```

You want to see:

- `OBS WebSocket enabled: True`
- `OBS running: True`
- `Replay buffer active: True` while a game is running

## Confirm OBS is really recording the screen

1. In OBS, make sure the preview shows the game or screen you care about.
2. In macOS **System Settings > Privacy & Security**, make sure OBS is allowed under **Screen Recording** or **Screen & System Audio Recording**.
3. Start a game and wait a few seconds.
4. In OBS, confirm the replay buffer indicator is active.
5. Use OBS's **Save Replay Buffer** hotkey or button.
6. Open the saved replay from OBS's recording folder and verify video, game audio, and mic audio.

If the saved replay is black, the automation is working but the OBS capture source or macOS screen-recording permission needs attention.

## Optional config

Create `~/.config/obs-game-replay/config.json` if you want to add non-Steam games:

```json
{
  "extra_game_app_names": ["Some Game"],
  "extra_game_process_matches": ["some-game-binary"],
  "excluded_app_names": ["Steam", "OBS", "GeForceNOW"],
  "excluded_process_matches": ["GeForceNOWContainer"],
  "geforce_now_visible_process_starts_replay": true,
  "stop_replay_buffer_when_games_close": true,
  "quit_obs_when_games_close": true,
  "respect_manual_obs_quit": true
}
```
