# Legacy cogs

Written by Thea, 2019-2021. Off unless listed in `"cogs"`. `§` numbers are sections of [DESIGN.md](../../DESIGN.md).

| Cog | What it does | Needs |
|---|---|---|
| `roles` | Auto-roles on join (crewmate, updates), reaction roles from the `roles` table, `/maprole`, `/roles`, `/roleall` | `roles`, `crewmate`, `updates`, `rolesMessageID`, `updatesEmojiID`, `welcomeChannel`; "Team Member" role |
| `points` | 1 XP per message per minute, `/exp`, `/award` (role "Admin") | `exp`, `bucks` ledgers |
| `gambling` | `/slots` (feeds a jackpot), `/jackpot`, `/pool`, `/giftbucks` | `bucks`, `jackpot` ledgers |
| `shop` | Premium-role perks on messages (e.g. Forest Nymph flower reactions), `/addpaidrole`, buy by reaction | `botShop`, `workChannel` |
| `pet` | Pokémon-style pet tables only; never finished | pet tables |
| `house` | Fire Emblem house roles: `/assign` (Officer), `/apply`, `/broadcast` via webhooks | `be/bl/gd_webhook` |
| `test` | Helper only, no commands | |

Balances are never stored: they are sums over append-only ledgers.
