# Portfolio cog

`§` numbers are sections of [DESIGN.md](../../DESIGN.md).

Serves theruvial.com from `0.0.0.0:13384`. Read-only page, no commands, no auth.
- Source of truth: `cv/Thea_Arcadia_CV_full.md` in the public `theruvial/theruvial` repo. Polled every 10 minutes with an unauthenticated GET + ETag.
- A changed CV must pass the publish rules in `portfolio_cv.py`; if not, the page stays as it was and the owner is DMed why. If it passes, the owner gets a DM summary of changed lines with Approve/Reject (`cv_auto_publish` skips this). Owner = `cogs/owner.py` (the app is team-owned, so `application_info().owner` is a placeholder that cannot receive DMs).
- Rendering: `portfolio_render.render_portfolio` builds nav, hero (monogram, role, contact buttons), project cards, skill chips, a timeline, and a closing contact panel inside `portfolio_page.html` (royal purple `#5b21b6`/lavender `#b48cff` and gold `#f4c85a`, works without JS, reduced-motion and print CSS). Projects come first. AI-assisted groups are tinted gold, hand-written ones purple; the footer says AI-built projects were "designed and orchestrated by Thea". All CV text is escaped first (`portfolio_cv.inline`); links limited to http/https/mailto. If rendering throws, it falls back to `render_cv`'s plain layout; before any approval it serves `portfolio.html`.
- The page is rebuilt from the approved CV on every start; live files are `data/portfolio_*`.
