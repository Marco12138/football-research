# Football Interaction Analytics Report

## Dataset

- Match: Home vs Away
- Source: Metrica Sample Game 3 (EPTS FIFA format)
- Provider: Metrica Sports
- Source URL: https://github.com/metrica-sports/sample-data
- License / terms: Repository usage statement; acknowledge Metrica Sports
- Data level: continuous_tracking

## Result

- 已从Metrica Sample Game 3 (EPTS FIFA format)载入12000个连续位置帧；同步映射279条片段事件，其中射门1次。
- Player names are shown only when the provider roster supplies a verified identity mapping.

## Limitations

- Teams, players, competition, and season are anonymized.
- The repository asks users to act responsibly and acknowledge the source.
- Sample Game 3 ships only in the EPTS FIFA format (metadata XML, channel tracking TXT, event JSON); channel slots are resolved through the declared per-frame-range channel mapping.
- Metrica event identities are anonymous provider labels.
- Only events synchronized to tracking frames in the loaded clip are included.
- This revision covers only the loaded tracking clip (0.0-480.0s), not the full match.

The Interaction Field is an experimental scalar football model, not a physical fluid field or a validated player-rating standard.