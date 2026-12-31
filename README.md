# VST Bench phones

Phone results sent by users of [VST Bench](https://github.com/VST007/vst-bench), a free Android benchmark, and the list of phones the app shows under "From the community".

**Want your phone here?** [Download the app](https://github.com/VST007/vst-bench/releases/latest), run a test and send your result.

## Send your result

Open a result in VST Bench, tap **Send my result**, look at every line and tap **Send**. No GitHub account needed. **The result is public.**

It's posted here by a small helper that VST runs on Cloudflare, so it shows VST007 as the author and has the label "from the app". You can also send it with your own GitHub account: then your GitHub name is public too. [What is sent and how](https://github.com/VST007/vst-bench/blob/main/PRIVACY.md#when-you-send-a-result).

Want a result removed? Use [Report a problem](https://github.com/VST007/vst-bench-phones/issues/new?template=problem.yml) or write in the [VST chat on Telegram](https://t.me/VSTchat), with your app number.

## What gets into the app
- VST checks every result and decides. Not every phone is added.
- A score from one person shows as "not confirmed yet". It is confirmed when two people get similar results: at most 5% apart, with the same test and the same power mode.
- Only finished tests with a known power mode count. Heat tests need the full 20 minutes, a phone on a table and no case. Pictures don't count.
- Results in Light mode show too, but are never ranked.
- These phones stay apart from "Tested by VST".

## What the labels mean

A small automatic check looks at every new result first and adds a label. It decides nothing: VST looks at every result personally.

| Label | Meaning |
|---|---|
| 🟢&nbsp;**looks&nbsp;fine** | Nothing unusual |
| 🟡&nbsp;**look&nbsp;closer** | Something is worth a second look, such as a warm start or a core that was held back. It doesn't mean that the result is wrong |
| 🔵&nbsp;**added** | It's in the app |
| 🟣&nbsp;**waiting** | Reviewed, but the app can't show it yet, such as a heat test with a case |
| ⚪&nbsp;**not&nbsp;added** | It stays here, but doesn't go into the app |

None of the last three yet? Then it's new, and VST hasn't reviewed it.

## For developers: phones.json
The app reads this list once a day, together with its check for updates. A phone looks like this:

```json
{
  "name": "Example Phone", "maker": "example", "model": "EX-1",
  "normal": {
    "one": {"best": 815, "low": 800, "people": 2, "core": 98, "ghz": [4.5, 4.6]},
    "all": {"best": 790, "low": 772, "people": 2},
    "gpu": {"best": 640, "low": 631, "people": 2},
    "cpu_heat": {"peak": 800, "after": 480, "people": 2},
    "gpu_heat": {"peak": 640, "after": 512, "people": 2}
  },
  "high": {},
  "light": {}
}
```
`normal` is the normal power mode, `high` the fastest one where a phone has it, `light` a slower one. Leave out what wasn't tested. `people`: how many people got about the same. When two results are too far apart, `people` stays 1 and `"sent": 2` says how many there are. `core` (in %) and `ghz` (reached, top) belong to `one`.

Version 0.9.9 ignores scores from fewer than two people and everything in `light`.
