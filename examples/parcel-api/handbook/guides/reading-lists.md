---
title: Lists
---
# Reading lists

A list returns up to 50 parcels and a `next` value. Send it as `cursor` to get more. Stop when `next` is empty.

```bash
# This comment is not a heading
curl https://api.wrenfold.example/v2/parcels
```

### Filter by state

Use `created`, `moving` or `delivered`.
