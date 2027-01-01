---
name: research
description: Front door for looking things up. Use when reading web pages, watching or downloading YouTube videos, searching the web, scraping social media including Instagram, TikTok, X and Reddit, finding what people have been saying about a topic, product or game lately, researching a person's public professional background, or reading and writing the user's Obsidian vault notes.
---

# Research

Read only the one that matches: `~/.agents/skills/<name>/SKILL.md`.

| Need | Skill |
|---|---|
| Collect social posts, videos, feeds, comments or engagement data across platforms | `social-scraping` |
| Read a general URL, search the web, crawl pages (default, cheapest) | `rustscrapling` |
| What people think or say about a topic over the last month, ranked by engagement | `last30days` |
| A YouTube video: captions, screenshots, comments, search | `~/.agents/skills/research/references/youtube-video.md` |
| Someone's public professional background | `people-research` |
| The user's Obsidian vault: read, search, write, organize | `obsidian-vault` |

## Rules for `last30days`
- Use it only when recent public opinion is the question. It costs far more tokens than a normal search.
- Pinned at v5.1.2. Start every engine command with `LAST30DAYS_ENGINE=python LAST30DAYS_NO_STAR_PROMPT=1` (stops a binary download and the star prompt) and pass `--no-browser-cookies`. Keep browser cookies, Reddit logins, and paid keys off by default unless the user explicitly asks to enable them.
- Skip its setup wizard, tool installs, updates, star offer and any `--publish` option.
- Never put private project details, names or emails in the topic.
- Say which sources returned nothing. Treat posts as opinions, not facts.
