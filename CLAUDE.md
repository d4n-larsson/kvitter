## Client (web/)
- Build DOM with el()/textContent only; never innerHTML, eval, inline scripts or inline handlers (the CSP forbids them).
- User text becomes a link only for http/https; external links get rel="noopener noreferrer nofollow ugc".
- Encode every path segment with encodeURIComponent.
- Plain modern JS (async/await, no var) in classic scripts, no build step, no frameworks or new dependencies; vendored code pinned with its hash.
- Keep the CSP in nginx.conf strict; a change that needs loosening it is the wrong change.
