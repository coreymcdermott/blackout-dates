# Blackout dates

The public date feed for the Blackout iPhone app and widgets.

Blackout is an unofficial, independent app. It is not affiliated with, endorsed by or published by any bank or the Reserve Bank of Australia. Always check your employer's own trading rules; this feed may be wrong or late.

## What's here

- `data/blackout-periods.json`: the blackout periods the app reads from
  `https://raw.githubusercontent.com/coreymcdermott/blackout-dates/main/data/blackout-periods.json`
- `scripts/update_dates.py`: rebuilds the JSON from the RBA's public Board meeting schedule
  (blackout runs from 2:00 pm on the Wednesday before each Monetary Policy Board meeting to 5:00 pm on the meeting Tuesday, Sydney time)
- `.github/workflows/update-dates.yml`: runs the script every Monday and opens a pull request when dates change, so a person checks them before the app sees them

Run it locally:

```bash
python3 scripts/update_dates.py
```
