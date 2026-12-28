# VST Bench phones

Results that people sent with [VST Bench](https://www.youtube.com/@velianspeakstech), and the list of phones that the app shows under "From the community".

## Send your result
1. Open a result in VST Bench and tap **Send my result**.
2. The app shows everything that is sent. Nothing in it identifies your phone.
3. Submit the form with a free GitHub account. **Your result and your GitHub name are public.**

## What gets into the app
- VST checks every result and decides. Not every phone is added.
- A score needs at least two people with similar results: at most 5% apart, with the same test and the same power mode.
- Only finished tests with a known power mode count, and only heat tests of 20 minutes. Pictures don't count.
- These phones stay apart from "Tested by VST".

## phones.json
The app reads this list once a day, together with its check for updates. A phone looks like this:

```json
{
  "name": "Example Phone", "maker": "example", "model": "EX-1",
  "normal": {
    "one": {"best": 815, "low": 800, "people": 2},
    "all": {"best": 790, "low": 772, "people": 2},
    "gpu": {"best": 640, "low": 631, "people": 2},
    "cpu_heat": {"peak": 800, "after": 480, "people": 2},
    "gpu_heat": {"peak": 640, "after": 512, "people": 2}
  },
  "high": {}
}
```
`normal` is the normal power mode, `high` the fastest one where a phone has it. Leave out what wasn't tested. The app ignores scores from fewer than two people.
