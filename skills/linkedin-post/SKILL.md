---
name: linkedin-post
description: Write the owner's LinkedIn post (main post + first comment with links) for Plan B Kit or any project, in their established style. Use when asked for a LinkedIn post, launch post, or project write-up for social media.
---

# LinkedIn post writing

Produces the main post and the first comment with links.

## Inputs (pre-filled for Plan B Kit; update before posting)
```
PROJECT_NAME: Plan B Kit
WHAT_IT_DOES: Snap a photo of a home repair; get the tools, the materials, and the cheap backup tool for when the job goes wrong.
PROBLEM_IT_SOLVES: First-time DIYers get stuck halfway (seized cartridge, stripped screw) with the water off and no tool to fix it.
HUMAN_ANGLE: Every guide assumes the job goes right. This one plans for the Saturday when it doesn't.
BUILD_DURATION: 7 days (Merry Shipmas, Dec 12-19 2026)
PLATFORM_USED: Fetch.ai Agentverse + ASI:One, Nebius Token Factory (open models)
PEOPLE_INVOLVED: [names only]
KEY_LEARNINGS: [2-3 max, most surprising]
UNEXPECTED_MOMENTS: [1-2 small surprises]
BLOG_URL: rawweights.com/usecase/plan-b-kit.html
GITHUB_URL: github.com/[you]/plan-b-kit
```

## Post structure
1. **Hook (2–3 lines).** Must work for someone who doesn't know the tech. State the interesting thing, end on tension. Example:
   > Every faucet tutorial assumes the old cartridge comes out.
   > Mine didn't. Neither did my Saturday.
2. **The problem.** Plain English, one short paragraph.
3. **The solution.** What it does and how it fits. Technology helps the person do the job; it never "replaces" anyone (it tells you when to call the plumber).
4. **The build story.** New platform, key moment of access (engineers, mentors), what changed the trajectory.
5. **Two things you didn't expect.** One practical (workflow, tool, technique), one architectural (e.g. curated knowledge + one cheap AI call beats a big model guessing).
6. **Closing line.** The real outcome: a skill gained, a perspective shift, or what's next. No "it was an amazing experience."
7. **Built with line.** Names only, no titles.
8. **Blog teaser.** One sentence; link in comments.

## Hook rules
- The first two lines must stand alone. That's all LinkedIn shows before "see more".
- No acronyms in the hook. Ever.
- Lead with the interesting thing, not the project name.
- A paradox or unexpected constraint works well.
- Avoid "I'm excited to share…", "We built X over the weekend", "Hackathon season is here".

## Tone rules
- Conversational, first person, past tense for the story.
- No marketing language ("powerful", "cutting-edge", "game-changing").
- Name real people.
- Short paragraphs, one idea each. Use `---` between sections.

## First comment format
```
Full writeup — [what the blog covers in one line]:
[blog URL]

Code (MIT):
[github URL]
```

## Image card
1200×628 PNG: project name, tagline, 3–4 stat chips (e.g. "10 jobs with a Plan B", "1 AI call per photo"), flow pills (Photo → Job → Plan B → Shopping list), sample output, GitHub URL, team names.
