<div align="center">

# Big Oh!

**From brute force to the “oh!”: animated explainers for coding problems, drawn from code that actually ran.**

Enter a LeetCode problem number. Big Oh! plans a lesson, tests every solution, records what each one does
step by step, and renders a 2–4 minute video that goes from the slow solution, through the wasted work, to the
optimal trick and its code.

[**Live site:** `https://big-oh.example.com`](https://big-oh.example.com) &nbsp;·&nbsp;
[What you get](#what-you-get) &nbsp;·&nbsp; [A video, chapter by chapter](#a-video-chapter-by-chapter)

<img src="docs/images/two-sum-hash-map.gif" alt="Animation: the one-pass hash map solution to Two Sum, stepping through the array while the code panel highlights each line" width="720">

<sub>A clip from the Two Sum video. Every value on screen comes from recording the real solution as it ran.</sub>

</div>

---

## Contents

- [What you get](#what-you-get)
- [A video, chapter by chapter](#a-video-chapter-by-chapter)

---

## What you get

Type a problem number, say `1`, and press **Explain it**.

<img src="docs/images/site-home.png" alt="The Big Oh! home page: a headline, a problem-number field with a quality picker and an Explain it button, and a gallery of rendered problems" width="900">

A few minutes later you have a page like this: the video with clickable chapters, a short summary in our own
words, a link to the original problem, every approach with its time and space complexity and code, and the
reusable takeaway.

<img src="docs/images/site-problem.png" alt="The Two Sum page: the video paused on the hash map chapter, chapter buttons below it, and a side panel with the summary, approach tabs, O(n) time and space cards, the Python code and the takeaway" width="900">

If the problem has already been rendered, the page opens at once. Popular problems render only once.

---

## A video, chapter by chapter

Every video follows the same arc, and every chapter is a chapter marker you can jump to. These stills are from
the Two Sum video (example: `nums = [4, 9, 2, 7, 5]`, `target = 12`).

| | |
|:--:|:--:|
| <img src="docs/images/01-title.png" alt="Title card: #1 Two Sum, Easy, Array, Hash Table" width="420"><br>**Title.** Number, name, difficulty and topic tags. | <img src="docs/images/02-problem.png" alt="The example input array and target, with the answer [3, 4] boxed in green" width="420"><br>**The problem in pictures.** The example input and the goal, drawn with the same primitives the solutions use. |
| <img src="docs/images/03-brute-force.png" alt="Brute force trace: pointers i and j over the array, the two compared cells highlighted, the code panel highlighting the comparison line" width="420"><br>**Brute force.** The first iterations at normal speed, then a fast-forward with a counter of lines run. | <img src="docs/images/04-bottleneck.png" alt="O(n²) in red with the caption: every pair of positions may be checked" width="420"><br>**The bottleneck.** The exact repeated work the next approach removes. This chapter is never skipped. |
| <img src="docs/images/05-hash-map-miss.png" alt="Hash map trace: i at index 0, partner needed 8, an empty map, caption: 4 needs 8: not seen" width="420"><br>**The better idea, traced.** Each lookup is shown as a hit or a miss, evaluated against the real map. | <img src="docs/images/06-hash-map.png" alt="Later in the trace: the map holds 4, 9, 2 and 7 with their indices; caption: one lookup per number" width="420"><br>**…until the answer appears.** The highlighted code line stays in sync with the recorded step. |
| <img src="docs/images/07-showdown.png" alt="Complexity showdown: growth curves for O(n²) and O(n) on one axis, with a time and space table" width="420"><br>**Complexity showdown.** Every approach's growth curve on one set of axes, plus a time and space table. | <img src="docs/images/08-code.png" alt="The final input and answer [3, 4] shown next to the code" width="420"><br>**The code.** The final solution, revealed in chunks. |
| <img src="docs/images/09-takeaway.png" alt="Takeaway: when you need a partner whose value is fully determined by the current element, store past elements in a hash map" width="420"><br>**Takeaway.** The reusable pattern, and when to reach for it. | |

**Colors mean the same thing in every video:** <code>blue</code> values at rest · <code>yellow</code> what the algorithm
is looking at now · <code>green</code> a match or the answer · <code>red</code> rejected values and costs ·
<code>grey</code> finished · <code>teal</code> insights. The website uses the same palette and fonts.

> **Audio:** videos are silent for now. Each beat already has narration text, which sets how long it stays on
> screen; voice-over and captions are the next milestone.
