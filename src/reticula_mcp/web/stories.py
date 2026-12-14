"""Two captioned illustrations for the homepage. No script or user data."""


def _story(
    id: str,
    source: str,
    dest: str,
    center: str,
    label: str,
    lines: list[tuple[str, str, str]],
    subtitles: list[tuple[str, str]],
) -> str:
    def frame(i: int) -> str:
        caption, top, bottom = lines[i]
        return f"""<g class="frame f{i}">
    <text class="tag" x="210" y="46">{caption}</text>
    <text class="quote" x="210" y="86">{top}<tspan x="210" dy="30">{bottom}</tspan></text>
    <text class="subtitle" x="210" y="307">{subtitles[i][0]}<tspan x="210" dy="24">{subtitles[i][1]}</tspan></text>
   </g>"""

    return f'''<svg xmlns="http://www.w3.org/2000/svg" class="movie {id}" viewBox="0 0 420 360" role="img" aria-labelledby="{id}-title {id}-desc">
<title id="{id}-title">{label}</title>
<desc id="{id}-desc">{" ".join(" ".join(t) for t in lines)}</desc>

<rect width="420" height="360" fill="#102e2a"/>
{"".join(frame(i) for i in range(3))}
<path class="wire" d="M70 196H350"/>
<path class="glow" d="M70 196H350"/>
<g fill="#102e2a" stroke="#90cdbc" stroke-width="2">
<circle cx="70" cy="196" r="31"/><circle cx="350" cy="196" r="31"/>
<path d="M57 183h26v19H69l-8 7v-7h-4z M63 190h14m-14 6h9" stroke-linejoin="round"/>
<path d="M337 183h26v19h-4v7l-8-7h-14z M343 190h14m-14 6h9" stroke-linejoin="round"/>
</g>
<circle class="packet" cx="70" cy="196" r="6" fill="#dbf897"/>
<circle cx="210" cy="196" r="41" fill="#183f38" stroke="#dbf897" stroke-width="2"/>
<path d="M196 176h20l8 8v32h-28z" fill="#e1f3df"/>
<path d="M214 176v10h10M202 192h14m-14 7h14m-14 7h7" fill="none" stroke="#106454" stroke-width="2"/>
<g class="stamp"><circle cx="226" cy="211" r="12" fill="#dbf897"/><path d="m220 211 4 4 8-9" stroke="#102e2a" stroke-width="3" fill="none"/></g>
<text x="70" y="261">{source}</text><text x="210" y="261">{center}</text><text x="350" y="261">{dest}</text>
<path d="M10 354H410" stroke="#385851" stroke-width="2"/><path class="time" d="M10 354H410" stroke="#dbf897" stroke-width="2" stroke-dasharray="400"/>
</svg>'''


PERSONAL = _story(
    "personal",
    "Claude",
    "Codex",
    "My notes",
    "Personal memory across two assistants",
    [
        (
            "CLAUDE · MONDAY",
            "“Save this. We picked SQLite",
            "so the app works offline.”",
        ),
        (
            "CODEX · TUESDAY",
            "“Which database did I choose",
            "for the field app, and why?”",
        ),
        (
            "CODEX · FOUND IN MY NOTES",
            "“SQLite. Your app needs to work",
            "without a connection.”",
        ),
    ],
    [
        ("I save the decision and the reason", "in my own Reticule notebook."),
        ("New session. Different assistant.", "Same Reticule account."),
        ("Codex finds the original note.", "I can start coding where I left off."),
    ],
)
TEAM = _story(
    "team",
    "Ana",
    "Ben",
    "Project hub",
    "Team setup concept, coming soon",
    [
        (
            "TEAM SETUP · COMING SOON",
            "“I’ll share our database decision",
            "with the field team.”",
        ),
        (
            "TEAM SETUP · COMING SOON",
            "“I just joined. Why did we pick",
            "SQLite for the field app?”",
        ),
        (
            "TEAM SETUP · COMING SOON",
            "“For offline use. Here’s the",
            "decision Ana shared.”",
        ),
    ],
    [
        ("Ana would choose a project hub.", "Personal notes would stay private."),
        ("Ben could join the team and look up", "the context behind a decision."),
        ("A new teammate could start work", "without waiting for a handover."),
    ],
)

PANEL = f"""
<section class="story" aria-label="Illustrated examples">
<input class="toggle" type="radio" name="story" id="personal" checked>
<input class="toggle" type="radio" name="story" id="team">
<div class="chooser">
<label for="personal">Personal<span>Live now</span></label>
<label for="team">Team setup<span>Coming soon</span></label>
</div>
{PERSONAL}
{TEAM}
<div class="controls">
<span>Illustration · 13s</span>
<label><input type="checkbox"> Pause</label>
<button type="button">↻ Replay</button>
</div>
</section>
"""
