# Security

kvitter is run by one person, at https://kvitter.online. If you find a way to get at what is not
yours (someone else's account, messages, email address or password), to act as a moderator, or to
take the site down, please tell me privately before you tell anyone else.

## Reporting

Mail **kontakt@kvitter.online** with "security" in the subject. Please do not open a public issue.

Say what you found, how to see it again (the requests, or the steps in the pages), and what it lets
someone do. Which commit you read, if you found it in the code, helps too.

I answer as soon as I can and fix what is real. Please wait with telling others until the fix is
live; I will tell you when it is. Tell me if you want to be named then.

## What is in scope

- this repository, and https://kvitter.online running it
- [vo](https://github.com/d4n-larsson/volang), the language kvitter is written in, and its packages
  [vo-postgres](https://github.com/d4n-larsson/vo-postgres) and [vo-mail](https://github.com/d4n-larsson/vo-mail):
  report to the same address

Not in scope: Cloudflare, GitHub, Resend and the host's provider (report to them), missing headers
or settings that let nothing happen, and reports from scanners without a way to use what they found.

## While you look

- Use accounts of your own; read, change or delete nothing of anyone else's. If you come across
  someone else's data, stop and tell me.
- No floods, no denial of service, no spam, no tricking people or moderators: a few requests show a
  rate limit missing as well as a million do.
- Run the code yourself (`voke build up`, see the README) for anything heavier; it is the same code.

I will not take action against anyone who looks in good faith within these lines.
