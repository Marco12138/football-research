# Pitch Control v1/v2 客观一致性检验

- 比赛：`3895158`
- 含位置快照的射门：`30`
- 可评价射门：`1`
- v1 命中率：`0.0%`
- v2 命中率：`0.0%`
- 默认模型：`v1`

## 判定

当前证据不足以启用 v2 为默认模型，项目继续默认使用 v1。

## 口径

射门后 2 秒内的下一名持球事件球员，必须同时以稳定 player_id 出现在射门定格帧中，才进入命中率分母。StatsBomb 360 的普通可见球员多数没有稳定身份，因此不会通过最近距离把匿名点与后续事件球员强行关联。

## 局限

若可评价样本为 0，命中率显示为数据不足，而不是 0%。这说明公开 360 快照不支持该身份级验证，并不代表两个模型均未命中。需要带稳定 player_id 的连续 tracking 数据才能完成该项检验。

```json
{
  "match_id": 3895158,
  "shot_frame_count": 30,
  "eligible_shot_count": 1,
  "v1_hits": 0,
  "v2_hits": 0,
  "v1_hit_rate": 0.0,
  "v2_hit_rate": 0.0,
  "v2_default_gate_passed": false,
  "minimum_eligible_shots_for_default": 10,
  "default_model_version": "v1",
  "evidence_rule": "The next identified on-ball actor within two seconds must also have a stable ID in the shot freeze frame.",
  "rows": [
    {
      "event_id": "f0709dc9-9de8-41c3-a3ed-8c0e6e492ccc",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "dda91cf4-6be6-4337-8263-92989e8e09a3",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "e3498422-e3ce-4ac5-99fc-30aa04d876b4",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "d36d28d3-be36-46b1-bf09-9d3e8b20f3ee",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "df5eca50-7090-494a-8484-64ea250c5cb4",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "897fce1e-00c2-4316-bf86-2ca40d78213e",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "0b35e797-16d2-42bf-a71d-1c5c82158ccd",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "6f32462d-2d1b-43f1-850c-95aeff27ab93",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "e8be723d-1aba-48b9-89e9-9d2531913ae7",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "0823daad-6e31-4eb1-a94b-8b054ac6128e",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "9bd250c7-8d70-4fb5-bb4e-bb63d84cb7ad",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "f05b6edb-4ca7-4cfa-842e-77754f338b1c",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "d34bf01b-114a-4cc1-aa40-aef5fe60a392",
      "eligible": true,
      "next_player_id": "32712",
      "v1_hit": false,
      "v2_hit": false,
      "reason": null
    },
    {
      "event_id": "2860fc95-0c6b-42b9-ad7e-053c421c3068",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "fd3d4479-66f2-4a04-adb0-a9591a33cb5e",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "ebda04cb-5e23-4854-9ea3-067adf0beefb",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "9946d676-624e-4324-bb07-8beedb4efb5f",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "e9af1da7-b7a7-49d9-8efa-27cd0be84aa8",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "e8b4d9d9-3036-4861-bee0-dc695f90af8f",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "214271bb-9b31-4985-8979-4746e5dee9fd",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "a8067e13-b1ae-42cf-88a7-ad5f781aaaf3",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "b9024265-7499-4cb0-9e3f-2ba196c09be1",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "af03f0aa-6b13-49e6-9e02-8ca9a0498761",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "9b5d1c04-bf74-497b-a0da-799bea662d57",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "78722261-ff71-4e47-82e7-70f3ff152946",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "6a8e26a0-c5c2-4c5c-912c-2d314f9b5a39",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "41215e06-a33a-448a-ae67-0526fd1c0848",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "3b9bfdf9-d062-4ed6-a6fd-40eec7c0899d",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "f16d7b24-5b85-4e48-af7a-94c8c6b19934",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    },
    {
      "event_id": "3ab99542-4a00-4625-a7f7-7f6e4a019985",
      "eligible": false,
      "next_player_id": null,
      "v1_hit": null,
      "v2_hit": null,
      "reason": "The next toucher is not identified in the shot freeze frame; anonymous 360 points cannot be linked across events."
    }
  ]
}
```
