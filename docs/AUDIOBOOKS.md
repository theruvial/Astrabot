# Audiobook requests

How the audiobook request feature behaves, for Thea and for anyone using it.
Internals are in [cogs/audiobooks.md](cogs/audiobooks.md), configuration keys in `DESIGN.md` §4.1; the
contract with the Automated Librarian is in [LIBRARIAN_INTAKE.md](LIBRARIAN_INTAKE.md).

## The website (requests.theruvial.com)

- People sign in with an email address (no password), see all requests and add new
  ones by pasting a link from Audible, Amazon, Spotify, Apple Books, Google Books or
  Goodreads. Creating an account needs the invite code.
- Material dark theme. The top bar also links to the Audiobookshelf sign-up
  (audio.theruvial.com/signup, served by absLogin) and sign-in pages.
- A link must point at a book that has an audiobook (a format label, narrator or
  listening length on the page). Audible links are never scraped: the title and
  author come from Audnexus by ASIN, falling back to the URL. Amazon pages are scraped
  and Amazon may refuse the bot.
- Series links (Goodreads) create one request per primary work that has an
  audiobook; collected editions ("Book 1-3") are left out, and books without an
  audiobook are listed back to the user.
- Cancelling from the website deletes the request, deletes its Discord post and
  emails "Your audiobook request for {book} has been cancelled."
- While a downloaded request is held for the librarian's final check, the requests
  page shows "Downloaded, checking files" (yellow) or "File problem, being looked at"
  (red).

## Discord

- Every open request is an embed in the dedicated requests channel. Nothing else
  belongs there: on every cog load the channel is brought in line with the database
  in place (posts of open requests stay and are corrected, missing ones are posted,
  everything else is deleted). Buttons keep working across restarts.
- **Fulfill Request**: status In Progress, requester emailed that Thea has started.
  The button becomes **Request Fulfilled**.
- **Request Fulfilled**: status Fulfilled, requester emailed "The requested book
  {book} has been added to the server", post deleted.
- **Reject Request**: asks for an optional reason, deletes the request, edits the
  embed to Rejected and emails "Request Rejected for {book} Speak to Thea for more
  information" (plus "Reason: ..." if one was given).
- `/email_user` (admin, Thea's guild only) emails one requester a message exactly as
  typed; default subject "A message from Thea". An ambiguous first name is refused.
- Emails and embeds say "Title by Author". If an email cannot be sent, the admin is
  told; the status still changes.

## Admin dashboard (`/admin`)

Only the `admin_email` account, and only from the home network. A 72px icon sidebar
leads to:

- **Users**: create, edit (email changes carry over to their requests and sessions)
  and delete (with all their requests and posts).
- **Requests**: edit title or link, Fulfill, Request Fulfilled, Reject with a reason,
  Delete. Same emails and Discord updates as the buttons; held requests show
  "Checking files" or "File check failed (see bot log)".
- **Email**: the `/email_user` form.

## Automatic progress (each part off by default, with a dry run)

- **Torrent watcher**: a new Transmission torrent that clearly matches a `Requested`
  book moves it to In Progress (with the email). Ambiguous matches are left for
  Thea. Preview: `py -3.14 scripts\check_torrents.py`.
- **Librarian intake**: the Automated Librarian tells the bot which books each
  torrent holds, including every book of a multi-book pack; a book matching exactly
  one `Requested` row moves it to In Progress without an email.
- **Library watcher**: when Audiobookshelf reports a book whose title matches a
  `Requested` or In Progress request exactly, the request is marked Fulfilled (one
  email, post deleted). A finished download never closes a request, and a request
  still held for the final check is skipped. Preview:
  `py -3.14 scripts\check_library.py`.
