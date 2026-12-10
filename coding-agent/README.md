# Coding agent

Omarchy launches Codex by default, with GPT-6.2 Sol, Light reasoning effort, and standard speed.

Set the default agent with `omarchy default agent codex` on Omarchy. This also opens Codex. The saved selection is in `~/.config/omarchy/defaults/agent`.

Merge the top-level keys from [codex.toml](codex.toml) into `~/.codex/config.toml` (or `$CODEX_HOME/config.toml` when set). Replace any existing values for those keys and place new keys before the first TOML table.
