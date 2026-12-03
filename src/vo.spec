# What kvitter must do, one requirement per line. New functionality starts here.
# `vo spec status src/main.vo` shows what the vo tests prove (they run without a database);
# `make accept` ends with every requirement's state there and in the acceptance checks against the
# running stack (tests/accept.py), and fails when one is tested nowhere.
accounts Accounts: signing up and signing in.
accounts/names A name is 3 to 15 of a-z, 0-9 and _ (anything else, upper case too, is 422); a taken name is 409.
    pure
accounts/passwords A password is at least 8 characters (else 422) and is kept only as std.crypto.hash_password makes it.
    pure
accounts/tokens POST /api/token gives a token for a name and password that signs in for 24 hours; a wrong password and an unknown name are the same 401. A token stops counting when its account is deleted, its password changes or its user signs out everywhere else.
accounts/guessing After 10 wrong passwords for one account within 15 minutes, signing in to it (POST /sign-in, POST /api/token) fails as a wrong password does, the right one included, until fewer than 10 are that recent; a password reset clears them. Sessions and tokens already given go on working.
accounts/password PUT /api/me/password sets a new password given the current one (403 when that is wrong, 422 for a new one under 8 characters); the caller's other browser sessions end, and every token issued before.
accounts/sessions GET /api/me/sessions lists the caller's browser sessions that have not ended, the newest first, with when each began and ends and which is this one; DELETE /api/me/sessions ends all but this one, and every token issued before.
accounts/delete DELETE /api/me/account with the password (403 when wrong) deletes the account and everything of it: its posts (others' replies and quotes stay, naming none), pictures, likes, reposts, follows both ways, blocks and mutes both ways, messages both ways, notifications for it and of its doings, and sessions; its tokens stop counting, and the name is free again.
accounts/browsers Browsers sign in with the POST /sign-in form and a session cookie kept 30 days; a failed sign-in goes back with ?failed=1; signing out ends the session; a cross-site write with the cookie is 403.
accounts/email A user may give an email address (at sign-up, or PUT /api/me/email with the password, 403 when wrong; 422 for anything but a plain address): a link mailed to it confirms it (POST /api/email/verify with its token, signed in or not), and only then is it the account's; another account's confirmed address is 409. GET /api/me/email gives the confirmed address and the one waiting for its link; DELETE /api/me/email with the password takes it away. Letters are in English or Swedish, as the page asks.
accounts/recovery POST /api/password-reset with a name or a confirmed address answers 204 whatever it names, and mails the account's address a link to choose a new password (none for a suspended account, nor twice in 5 minutes). PUT /api/password-reset with its token and a new password sets it; every session and token of the account ends. A link works once, for an hour, and only while the account's address is the one it went to; else 410.
accounts/notices When an account's password changes (PUT /api/me/password, or a reset), its confirmed address is mailed a notice saying so, with where to choose a new one; when its confirmed address is replaced by another (once that one is confirmed) or removed, the address it had is mailed a notice. A notice is in the language the request names (sv, else English), and one that cannot be sent does not stop the change.
mail Letters go over SMTP to the server of KVITTER_SMTP_URL (smtp://, smtp+starttls:// or smtps://, with a user and password when it asks), from KVITTER_MAIL_FROM, linking to the pages at KVITTER_URL; a server that does not take a letter is 503. The text goes in base64, so nothing in it can end the letter.
accounts/invites kvitter is invite-only: POST /api/users needs the token of an invite (invite), else 403, and takes it only when the account is made (a refused name leaves it open). POST /api/me/invites makes an invite of the caller's: a link to the sign-up page that works once, for 14 days. Each user has 5: those used and those still open count, and one withdrawn (DELETE /api/me/invites/ID, 404 for none open of theirs) or expired comes back; beyond that 409. GET /api/me/invites lists the caller's used and open invites, newest first, each with who used it, and how many are left. Only each token's SHA-256 is kept.
accounts/asking Anyone may ask for an invite (POST /api/invite-requests: an email address, 422 for anything but a plain one, a note of at most 280 characters, else 422, and the letter's language): 204 whether or not the address has asked before; at most 500 wait at once (else 429), and one unanswered for 30 days is deleted. Moderators list them oldest first (GET /api/moderation/invite-requests), send one an invite (POST /api/moderation/invite-requests/ID/invite: an invite of the operator's, its link mailed in the language asked for, and the request deleted) or decline it (DELETE /api/moderation/invite-requests/ID: deleted, nothing sent); 404 for none, 403 for anyone but a moderator.
accounts/me GET /api/me names the signed-in caller and says whether they moderate; without one it is 401.
access Who may call what is one table of rules: a route no rule mentions is refused, and a review finds only the browser sign-in.
posts Posts.
posts/text A kvitter's text is trimmed of surrounding whitespace, then 1 to 280 characters (code points), else 422.
    pure
posts/shape A post shows id, author, author_display (the author's display name, "" when none), text, created_ms, reply_to and reply_to_author, its likes, replies and reposts, liked_by_me, reposted_by_me, bookmarked_by_me, reposted_by, image, quote, preview and question (the daily question it answers as {id, text, text_sv}, null for none).
posts/write A signed-in user posts a kvitter: 201 with the post and its Location.
posts/read Anyone reads a post by its id; an unknown id is 404.
posts/edit PUT /api/posts/ID with a new text: only its author edits a post (403 for others, 404 when there is none), within an hour of posting, at most 5 times (403 after); 200 with the post, whose edited_ms says when its text last changed (null when never). Its hashtags, search, link and preview follow the new text, and users it newly mentions are told. GET /api/posts/ID/edits gives every text it has had, the one it has now first, to anyone who sees the post.
posts/delete Only its author deletes a post (403 for others, 404 when there is none); its likes, reposts and notifications go with it, its replies stay.
problems Each problem kvitter answers of its own has, beside its English detail, a code that does not change between versions (std.web's codes of its input aside, and a refused credential, which std.security answers with none); the pages show their own text for each code, in the page's language.
    pure
pages Every list is a page, newest first: limit 1 to 100 (20 by default, else 422), before an id, and next to pass as before (null on the last page); no item twice or missing.
    pure
timelines Timelines.
timelines/everyone GET /api/posts lists everyone's posts, each once.
timelines/own GET /api/timeline lists the caller's posts and those of everyone the caller follows, with their reposts; it needs a sign-in.
timelines/user GET /api/users/NAME/posts lists a user's posts and reposts; an unknown name is 404.
timelines/live The live stream (GET /api/notifications/live) sends a post event when a kvitter comes in one of the caller's timelines, with following (its author is followed) and everyone (a post, not a repost); never for the caller's own, one hidden from them, nor a repost by one they do not follow.
follows Following and unfollowing are idempotent (204); an unknown name is 404; following yourself is 422.
suggestions GET /api/me/suggestions lists up to 5 users to follow, by name: those followed by more of the users the caller follows first, then those with more followers; never the caller, a user they follow, nor one hidden by a mute or a block; it needs a sign-in.
profiles Profiles.
profiles/show GET /api/users/NAME shows the name, display_name and bio ("" when none), when they joined, counts of posts (not reposts), followers and following, followed_by_me, blocked_by_me, muted_by_me, suspended, avatar (whether they have a picture) and pinned (their pinned post, or null); an unknown name is 404.
profiles/edit PUT /api/me/profile sets the caller's display_name (trimmed, at most 50 characters on one line) and bio (trimmed, at most 160 characters, line breaks kept), else 422; it needs a sign-in.
    pure
profiles/people GET /api/users/NAME/followers and /following list those users newest follow first as a page, each with name, display_name, bio and followed_by_me; an unknown name is 404.
profiles/avatar PUT /api/me/avatar with a JPEG or PNG sets the caller's picture, made anew within 400 pixels a side (415 for another kind, 422 for a damaged or too large one), replacing the one before; DELETE /api/me/avatar takes it away; GET /api/users/NAME/avatar serves it, 204 when there is none or the account is suspended, either kept 5 minutes; a picture outlives the cleaning of unused uploads.
profiles/pinned PUT /api/posts/ID/pin pins one of the caller's own posts to their profile in place of the one before (404 for no post, 403 for another's); DELETE unpins it; a deleted post is pinned no more.
blocks A signed-in user blocks and unblocks another (204, idempotent; 404 for an unknown name, 422 for oneself). Blocking ends their follows both ways; while a block stands, either way, neither may follow, message, like, repost or reply to the other (403), and neither sees the other's posts and reposts in the timeline, everyone's posts, replies, tags and search, nor notifications of the other's doings. GET /api/me/blocks lists the users the caller blocks, by name.
mutes A signed-in user mutes and unmutes another (204, idempotent; 404 for an unknown name, 422 for oneself): the muted user's posts and reposts leave the muter's lists, as for a block, and so do the notifications of their doings; the muted user may still follow and message, and their profile still shows their posts. GET /api/me/mutes lists the users the caller mutes, by name.
likes Liking and unliking are idempotent; a like counts once; liked_by_me is true only for the liker; an unknown post is 404.
bookmarks A signed-in user bookmarks a post and takes it back (204, idempotent; 404 for no post); GET /api/me/bookmarks lists the caller's bookmarks, the newest kept first, as a page, without posts the caller does not see; bookmarked_by_me says it of a post, only to its keeper; a deleted post leaves the bookmarks.
replies A post may reply to another (422 when there is none); a post lists its replies (404 for no post); deleting a post keeps its replies, which then name none.
quotes A post may quote another (quote_of; 422 when there is none, 403 across a block): it shows that post as quote (id, author, author_display, text, created_ms, image); quote is null when the quoted post is deleted or its author is hidden from the viewer; the quoted post's author is told (kind quote), never of their own doing.
previews A post's first https link gets a preview (preview: url, title, description, site), from the page's og: tags, else its title and description, read once per address; the api reads only https on port 443 from a named public host (no address, no single name, no local name), follows at most 3 redirects to such addresses, at most 256 KB in 3 seconds of text/html; a page it cannot read, or without a title, gives none (tried again after a day).
threads GET /api/posts/ID/ancestors lists the posts ID replies to, up the thread: the first of it first, the one ID replies to last, at most the nearest 20 (the first of them then names its reply_to); posts the viewer does not see are left out; a post that replies to none has none; an unknown ID is 404.
mentions An @ that starts a word, followed by a valid name, mentions that user, once per post.
    pure
reposts A user reposts a post once; it comes in followers' timelines and on the reposter's profile when it was made, paged with posts; taking it back removes it; a post's reposts go with it.
hashtags Hashtags.
hashtags/parse A # that starts a word, followed by letters (a-z, A-Z and the Latin-1 letters such as å, ä, ö), digits and _ with at least one letter and at most 50 in all, tags the post with that word in lower case, once.
    pure
hashtags/posts GET /api/tags/TAG lists the posts tagged TAG, in any case, newest first as a page; a TAG that is no hashtag is 422.
hashtags/trending GET /api/tags lists the 10 hashtags of the last 24 hours used by the most people, then in the most posts, with both counts; suspended accounts' posts do not count.
images Images.
images/fit An upload is a JPEG or a PNG (else 415) of at most 4096 pixels a side (else 422); what is kept is made anew from its pixels, at most 1600 a side, without EXIF or other metadata.
    pure
images/posts A signed-in user uploads a picture of at most 5 MB (201 with its id, 413 when larger) and puts it on one new post of their own (422 for another's or one already used); the post's image is that id; GET /api/images/ID answers it (404 for none, or one on no post); it goes with its post.
heads GET /p/ID and GET /u/NAME answer web/post.html and web/profile.html with the post's or profile's title, description, canonical address (KVITTER_URL) and og: and twitter: tags in place of the page's <title>kvitter</title>, every value HTML-escaped; a post or user that is not there, or a suspended account's, is the page with noindex, 404.
sitemap GET /sitemap.xml lists the front page, about, and the profile of every account that has a kvitter and is not suspended, with the day of its latest kvitter; GET /robots.txt lets every page be read and names the sitemap (both at KVITTER_URL).
search Search.
search/query A search is 1 to 200 characters after trimming, else 422.
    pure
search/posts GET /api/search?q=TEXT lists the posts whose words match TEXT (words, "a phrase", or, -word), newest first as a page.
search/users GET /api/search/users?q=TEXT lists up to 20 users whose names start with TEXT, in any case, by name.
notifications Notifications.
notifications/kinds A reply, a mention, a like, a repost, a quote and a follow tell the user concerned once, never of their own doing; a reply that mentions its post's author tells once.
notifications/read Notifications list newest first with an unread count; marking read up to an id never unreads, and newer ones stay unread; they need a sign-in.
notifications/live GET /api/notifications/live is an event stream: an unread event with the caller's unread notifications and messages at first and whenever they change; it needs a sign-in. An open stream takes none of the api's workers: more streams than workers may be open while it answers other requests. Every 5 minutes it asks the page to connect again: a stream of a session that has ended since (signed out, expired) gets nothing more.
messages Direct messages.
messages/send A signed-in user messages another (201 with the message), a text as a kvitter's; only someone who follows them or has messaged them, else 403; an unknown name is 404, oneself 422.
messages/read Only its two users see a conversation: GET /api/conversations lists one per other user with the latest message and how many of theirs are unread, newest first as a page, and the caller's unread total; GET /api/conversations/NAME lists its messages newest first as a page; marking read up to an id reads the other's messages up to it, never one newer, and the sender sees read; they need a sign-in.
web The pages, served by nginx.
web/served /, /u/NAME, /u/NAME/followers, /u/NAME/following, /p/ID, /notifications, /messages, /messages/NAME, /blocked, /bookmarks, /settings, /moderation, /search, /sign-in, /sign-up, /about, /privacy and /terms answer HTML. Every page ends with links to /about, /privacy and /terms. A browser asks again for the pages' files every time (Cache-Control: no-cache), so a page never runs a script of an older version.
web/text Text from the API reaches a page only through textContent, so markup in a kvitter shows as text.
web/languages The pages speak Swedish and English: the language chosen in Settings or the footer (kept in the browser), else Swedish. Every text of the pages, and the API's messages they show, has a translation in each language.
security Running it safely.
security/headers Every API response carries std.security.safe_headers and an X-Request-Id; pages may not be framed and run no inline script; nginx names no version.
security/hosts A request for any host but localhost gets no answer.
security/secrets .env is readable only by its owner.
security/database The api signs in to the database as a role that is no superuser.
security/limits A flood of requests to the password routes is refused with 429, and so is a flood to any other API route from one client: more than 20 a second beyond a burst of 50, or more than 20 at once (clients inside Docker's networks are not counted).
operations Running it.
operations/health /health/live and /health/ready answer 200; ready checks the database.
operations/logs Every request is one std.log line with its X-Request-Id.
operations/restart A restart of the api keeps the posts, and tokens still sign in.
operations/reconnect After the database restarts, the api connects again by itself: no request after the restart fails.
questions The daily question: moderators queue questions (GET, POST /api/moderation/questions: in English, Swedish or both, each at most 280 characters, else 422; DELETE /api/moderation/questions/ID takes out one still waiting, else 404); each day, by Swedish time, the oldest waiting one is the day's. GET /api/question gives a signed-in user the day's question (204 for none; in Swedish for language=sv, else in English, either when it has only that), whether they have answered, and how many have. POST /api/question/answers answers it once (409 after; 404 with no question) with a kvitter ending with #dagensfråga (added unless there; 1 to 280 characters in all, else 422) that names the question: 201 with it. GET /api/question/answers lists the answers newest first as a page, only to those who have answered (403 for others). Suspended, blocked, blocking and muted accounts' answers are left out, and suspended ones uncounted. An answer is a kvitter in all else: deleting it lets one answer again.
questions/hidden A signed-in user hides the day's question from their home page, or shows it again: PUT /api/me/question {shown}, 204; GET /api/me/question gives {shown}, true until hidden. While hidden, GET /api/question is 204 for them. Moderators' statistics count the accounts that have it hidden, by when they hid it.
moderation Moderation: reports, moderators, suspensions and the pace of writing.
moderation/reports POST /api/reports: a signed-in user reports a post (post_id) or an account (user) with a reason (spam, abuse or other) and a note of at most 500 characters (204; 422 for oneself, for neither or a bad reason; 404 for an unknown one); a reporter has one open report of a target, and a post's report keeps its text.
    pure
moderation/review Moderators are the accounts made so with make moderator: GET /api/moderation/reports lists the open reports newest first as a page (403 for others); PUT /api/moderation/reports/ID dismisses the report (with the other open reports of its target), removes the reported post, or suspends the account, closing the open reports of what it acted on (404 for no report, 409 for a closed one); a token's roles are its account's now.
moderation/suspension A suspended account cannot sign in: its sessions end and its tokens stop counting; its posts, reposts, quotes and the notifications of its doings are hidden from everyone, and it is left out of search and people to follow; its profile says so. PUT and DELETE /api/moderation/users/NAME/suspension suspend and lift; a moderator cannot be suspended (422).
moderation/invites Every account records whose invite made it (none: the operator's, made with make invite). GET /api/moderation/users/NAME/invites shows moderators who let the account in, nearest first back to the first, and whom it let in (403 for others, 404 for no user). When an account is deleted, those it let in count as let in by its own inviter, so the chain stays whole.
moderation/stats GET /api/moderation/stats gives moderators counts over all time, the last 30 days and the last 7: accounts made, kvitter written, accounts that wrote one, messages sent, invites used, accounts that hid the daily question and reports made (403 for others).
moderation/pace An account writes at most 30 posts and 30 messages in 10 minutes; beyond that 429.
moderation/flags A direct message is checked as it is sent, and flagged for a shortened link (bit.ly and the like), a link to a bare address, a lookalike link (a name in punycode), a disguised link (a name before an @), more than 2 links, words that scams use, or the same text sent to 3 or more people within an hour. A flagged message is still delivered: its recipient sees its flags, its sender does not; it is an open report for the moderators, by no one, with the message's text and flags, one per message. Dismissing closes it; suspending the sender closes it with the account's other reports.
