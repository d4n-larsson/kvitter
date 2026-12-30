// The acceptance tests' second part (voke build accept; the api's own tests are src/tests/, voke build test).
// The stack over HTTP: what only the whole of it shows, and the vo tests cannot (src/tests/*.vo prove
// the api itself): the real pages and what nginx adds and limits, the operator's commands,
// link previews (which need the internet), Mailpit, restarts and the database's roles. It restarts
// the api, the database, nginx and Mailpit. Last, every requirement of src/vo.spec must be proven by
// a vo test or by a test here (the requirements each names). The tests run in order and stop at the
// first that fails.
const { test, expect } = require("@playwright/test");
const { execFileSync, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const net = require("node:net");
const path = require("node:path");
const { URL, MAILPIT, ROOT, SUFFIX, PASSWORD, sleep, png, operator, operatorInvite } = require("./helpers");

test.describe.configure({ mode: "serial" });

const proven = new Set(); // the requirements the tests that passed prove

// A test that proves requirements once it passes.
function proves(requirements, name, fn) {
    test(name, async () => {
        await fn();
        requirements.forEach((r) => proven.add(r));
    });
}

// A request, its redirects not followed: { status, body (parsed JSON, else text), headers }. body is
// JSON, form a form's fields, raw bytes as they are.
function api(method, where, { body, form, raw, token, headers = {} } = {}) {
    const sent = { ...headers };
    let data;
    if (body !== undefined) {
        data = Buffer.from(JSON.stringify(body));
        sent["Content-Type"] = "application/json";
    } else if (form !== undefined) {
        data = Buffer.from(new URLSearchParams(form).toString());
        sent["Content-Type"] = "application/x-www-form-urlencoded";
    } else if (raw !== undefined) {
        data = raw;
    }
    if (token) {
        sent.Authorization = "Bearer " + token;
    }
    if (data) {
        sent["Content-Length"] = data.length;
    }
    return new Promise((done, failed) => {
        const request = http.request(URL + where, { method, headers: sent, agent: false }, (response) => {
            const parts = [];
            response.on("data", (part) => parts.push(part));
            response.on("end", () => {
                const text = Buffer.concat(parts).toString();
                let parsed = text;
                try {
                    parsed = JSON.parse(text);
                } catch {
                    // not JSON: the text
                }
                done({ status: response.statusCode, body: parsed, headers: response.headers });
            });
        });
        request.on("error", failed);
        request.end(data);
    });
}

// Signs name up (password PASSWORD) by an invite of the operator's: a token of theirs.
async function apiUser(name, more = {}) {
    const made = await api("POST", "/api/users", { body: { invite: operatorInvite(), name, password: PASSWORD, ...more } });
    expect(made.status, JSON.stringify(made.body)).toBe(201);
    return (await api("POST", "/api/token", { body: { name, password: PASSWORD } })).body.token;
}

async function apiPost(token, text, more = {}) {
    const made = await api("POST", "/api/posts", { body: { text, ...more }, token });
    expect(made.status, JSON.stringify(made.body)).toBe(201);
    return made.body.id;
}

// docker compose with args in the repository: what it printed.
function compose(...args) {
    return execFileSync("docker", ["compose", ...args], { cwd: ROOT, encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] });
}

// Runs sql in the database as postgres: its rows as text.
function asPostgres(sql) {
    return compose("exec", "-T", "db", "psql", "-U", "postgres", "-d", "kvitter", "-v", "ON_ERROR_STOP=1", "-tAq", "-c", sql).trim();
}

// Waits for the api to answer /health/ready again.
async function ready() {
    for (let i = 0; i < 60; i++) {
        try {
            if ((await fetch(URL + "/health/ready")).status === 200) {
                return;
            }
        } catch {
            // not listening yet
        }
        await sleep(1_000);
    }
    throw new Error("the api is not ready after a minute");
}

// The subjects of the letters to address in Mailpit, newest first.
async function subjectsTo(address) {
    const query = `${MAILPIT}/search?query=${encodeURIComponent("to:" + address)}`;
    return (await (await fetch(query)).json()).messages.map((m) => m.Subject);
}

const owner = "own" + SUFFIX;
let ownerToken, ownerPost;

proves(["heads", "sitemap"], "a post's and a profile's real page, their heads, the sitemap and robots.txt, through nginx", async () => {
    ownerToken = await apiUser(owner);
    ownerPost = await apiPost(ownerToken, "a post whose page these tests open");
    const name = "max" + SUFFIX;
    const token = await apiUser(name);
    const image = (await api("POST", "/api/images", { raw: png(2000, 10), token })).body.id;
    const pic = await apiPost(token, "wide", { image });
    let got = await api("GET", `/p/${pic}`);
    expect(got.status).toBe(200);
    expect(got.headers["content-type"]).toMatch(/^text\/html/);
    expect(got.body).toContain('id="thread"');
    expect(got.body).toContain(`<title>${name}: wide – kvitter</title>`);
    expect(got.body).toContain(`<link rel="canonical" href="${URL}/p/${pic}">`);
    expect(got.body).not.toContain("noindex");
    expect(got.body).toContain('<script src="/app.js"></script>');
    expect(got.headers["content-security-policy"]).toContain("frame-ancestors 'none'");
    got = await api("GET", "/p/999999999");
    expect(got.status).toBe(404);
    expect(got.body).toContain('name="robots" content="noindex"');
    expect(got.body).toContain('id="thread"');
    got = await api("GET", "/u/" + name);
    expect(got.status).toBe(200);
    expect(got.body).toContain(`<title>${name} – kvitter</title>`);
    got = await api("GET", `/u/${name}/followers`);
    expect(got.status).toBe(200);
    expect(got.body).toContain("noindex");
    expect(got.body).not.toContain("og:");
    expect((await api("GET", `/api/posts/${pic}`)).headers["x-robots-tag"]).toBe("noindex");
    got = await api("GET", "/sitemap.xml");
    expect(got.status).toBe(200);
    expect(got.headers["content-type"]).toMatch(/^application\/xml/);
    expect(got.body).toContain(`<loc>${URL}/u/${name}</loc>`);
    got = await api("GET", "/robots.txt");
    expect(got.status).toBe(200);
    expect(got.body).toContain(`Sitemap: ${URL}/sitemap.xml`);
});

// A held live stream of the token's user: its unread events' data as they come.
function stream(token) {
    return new Promise((done, failed) => {
        const request = http.get(URL + "/api/notifications/live", { headers: { Authorization: "Bearer " + token }, agent: false }, (response) => {
            const held = { status: response.statusCode, unread: [], request };
            let buffer = "";
            response.setEncoding("utf8");
            response.on("data", (part) => {
                buffer += part;
                let end;
                while ((end = buffer.indexOf("\n\n")) >= 0) {
                    const event = buffer.slice(0, end).split("\n");
                    buffer = buffer.slice(end + 2);
                    const name = (event.find((l) => l.startsWith("event: ")) || "event: message").slice(7);
                    const data = event.filter((l) => l.startsWith("data: ")).map((l) => l.slice(6)).join("\n");
                    if (name === "unread" && data) {
                        held.unread.push(data);
                    }
                }
            });
            done(held);
        });
        request.on("error", failed);
    });
}

proves(["notifications/live"], "40 live streams at once, more than the api's workers, each told; others answered meanwhile", async () => {
    const dee = await apiUser("dee" + SUFFIX);
    const gus = await apiUser("gus" + SUFFIX);
    const many = [];
    try {
        for (let i = 0; i < 40; i++) {
            many.push(await stream(dee));
        }
        expect(many.map((h) => h.status)).toEqual(Array(40).fill(200));
        expect((await api("GET", "/api/notifications/unread", { token: dee })).status).toBe(200);
        await apiPost(gus, `@dee${SUFFIX} all of them`);
        const count = (await api("GET", "/api/notifications/unread", { token: dee })).body.count;
        const now = JSON.stringify({ notifications: count, messages: 0 });
        await expect.poll(() => many.filter((h) => !h.unread.includes(now)).length, { timeout: 10_000 }).toBe(0);
    } finally {
        many.forEach((h) => h.request.destroy());
    }
});

proves(["web/served"], "every page is HTML, and a browser asks for the pages and their scripts again every time", async () => {
    for (const where of ["/", "/u/" + owner, `/u/${owner}/followers`, `/u/${owner}/following`, "/sign-in", "/sign-up",
        `/p/${ownerPost}`, "/notifications", "/messages", "/messages/per", "/blocked", "/bookmarks",
        "/settings", "/moderation", "/search?q=fika", "/about", "/privacy", "/terms"]) {
        const got = await api("GET", where);
        expect(got.status, where).toBe(200);
        expect(got.headers["content-type"], where).toContain("text/html");
    }
    for (const where of ["/settings", "/app.js", "/languages.js", "/style.css"]) {
        expect((await api("GET", where)).headers["cache-control"], where).toBe("no-cache");
    }
});

proves(["security/headers", "security/hosts"], "nginx's headers, and no answer for another Host", async () => {
    let headers = (await api("GET", "/api/posts")).headers;
    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["x-request-id"]).toBeTruthy();
    headers = (await api("GET", "/u/" + owner)).headers;
    expect(headers["x-frame-options"]).toBe("DENY");
    expect(headers["content-security-policy"]).toContain("default-src 'self'");
    expect(headers.server).toBe("nginx");
    const refused = await api("GET", "/api/posts", { headers: { Host: "evil.example" } }).then((r) => r.status, (e) => e.code);
    expect(refused).toBe("ECONNRESET");
});

proves(["accounts/browsers"], "the form's session cookie through nginx: it signs in, writes only from the site, and signs out", async () => {
    const origin = { Origin: URL };
    let got = await api("POST", "/sign-in", { form: { name: owner, password: "nope", next: "/" }, headers: origin });
    expect(got.status).toBe(303);
    expect(got.headers.location).toContain("failed=1");
    got = await api("POST", "/sign-in", { form: { name: owner, password: PASSWORD, next: "/" }, headers: origin });
    expect(got.status).toBe(303);
    const cookie = (got.headers["set-cookie"] || [""])[0].split(";")[0];
    expect(cookie).toBeTruthy();
    got = await api("GET", "/api/me", { headers: { Cookie: cookie } });
    expect([got.status, got.body]).toEqual([200, { name: owner, moderator: false, second_factor: false, two_factor: false }]);
    got = await api("POST", "/api/posts", { body: { text: "x" }, headers: { Cookie: cookie, Origin: "http://evil.example" } });
    expect(got.status).toBe(403);
    expect((await api("POST", "/sign-out", { headers: { ...origin, Cookie: cookie } })).status).toBe(303);
    expect((await api("GET", "/api/me", { headers: { Cookie: cookie } })).status).toBe(401);
});

proves(["moderation/review", "moderation/invites"], "the operator's commands on the host: kvitter moderator (and says so of no one), and kvitter invite's link lets one in", async () => {
    const name = "mod" + SUFFIX;
    await apiUser(name);
    expect(operator("moderator", name)).toEqual({ status: 0, output: name + ": moderator" });
    expect(operator("moderator", "nobody" + SUFFIX)).toEqual({ status: 1, output: `error: no account nobody${SUFFIX}` });
    const link = operator("invite").output;
    expect(link).toMatch(/^http:\/\/localhost:8080\/sign-up#[0-9a-f]{64}$/);
    const made = await api("POST", "/api/users", { body: { name: "opi" + SUFFIX, password: PASSWORD, invite: link.split("#").pop() } });
    expect(made.status).toBe(201);
});

proves(["previews", "posts/edit"], "a post's first https link gets a preview of the page, which follows an edit (needs the internet)", async () => {
    const token = await apiUser("pre" + SUFFIX);
    const v1 = await apiPost(token, "the example page https://example.com/.");
    expect((await api("GET", `/api/posts/${v1}`)).status).toBe(200);
    // read in the background, within 3 seconds
    await expect.poll(async () => (await api("GET", `/api/posts/${v1}`)).body.preview, { timeout: 5_000 })
        .toMatchObject({ url: "https://example.com/", title: "Example Domain", site: "example.com" });
    for (const text of ["plain http://example.com/", "inside https://localhost/admin", "inside https://db/x", "an address https://169.254.169.254/latest"]) {
        const id = await apiPost(token, text);
        expect((await api("GET", `/api/posts/${id}`)).body.preview, text).toBeNull();
    }
    const e3 = await apiPost(token, "no link yet");
    let got = await api("PUT", `/api/posts/${e3}`, { body: { text: "now with https://example.com/" }, token });
    expect(got.status).toBe(200);
    expect(got.body.preview.url).toBe("https://example.com/");
    got = await api("PUT", `/api/posts/${e3}`, { body: { text: "and no link again" }, token });
    expect(got.status).toBe(200);
    expect(got.body.preview).toBeNull();
});

proves(["accounts/asking"], "nginx lets 6 invite requests through at once from one client, not a seventh", async () => {
    compose("restart", "web"); // a fresh nginx: the pages' tests spent some of its allowance
    await ready();
    const statuses = [];
    for (let i = 0; i < 7; i++) {
        statuses.push((await api("POST", "/api/invite-requests", { body: { email: `ask${i}${SUFFIX}@example.com` } })).status);
    }
    expect(statuses).toEqual([204, 204, 204, 204, 204, 204, 429]);
});

proves(["mail", "jobs"], "a letter does not keep its request waiting for a mail server that is away; it waits as a job through a restart, and goes once the server is back", async () => {
    const name = "vex" + SUFFIX;
    const token = await apiUser(name);
    const address = name + "@example.com";
    compose("stop", "mailpit");
    try {
        expect((await api("PUT", "/api/me/email", { body: { email: address, password: PASSWORD }, token })).status).toBe(204);
        expect(asPostgres("select count(*) from jobs where kind = 'mail'")).toBe("1");
        compose("restart", "api");
        await ready();
        expect(asPostgres("select count(*) from jobs where kind = 'mail'")).toBe("1");
    } finally {
        compose("start", "mailpit");
    }
    await expect.poll(() => subjectsTo(address).catch(() => []), { timeout: 90_000 }).toEqual(["Confirm your email address for kvitter"]);
    await expect.poll(() => asPostgres("select count(*) from jobs")).toBe("0");
});

proves(["security/secrets", "security/database", "operations/secrets"], ".env is its owner's alone, the api's database role is no superuser, and no kept statement holds its password", async () => {
    const env = path.join(ROOT, ".env");
    expect(fs.statSync(env).mode & 0o077).toBe(0);
    expect(asPostgres("select rolsuper from pg_roles where rolname = 'kvitter'")).toBe("f");
    const secret = fs.readFileSync(env, "utf8").split("\n").find((l) => l.startsWith("KVITTER_DB_PASSWORD=")).slice("KVITTER_DB_PASSWORD=".length).trim();
    expect(asPostgres(`select count(*) from pg_stat_statements where query like '%${secret}%'`)).toBe("0");
});

proves(["security/limits"], "floods of sign-ups and reads, and too many requests at once, are 429; sign-ins wait their turn, 5 a second", async () => {
    const flood = await Promise.all(Array.from({ length: 60 }, () =>
        api("POST", "/api/users", { body: { name: "X", password: "x" }, headers: { "X-Forwarded-For": "203.0.113.8" } }).then((r) => r.status)));
    expect(flood).toContain(429);
    await sleep(5_000);
    // a visitor from outside, as production's https names them; the tests' own address is not counted
    const reads = [];
    for (let i = 0; i < 120; i++) {
        reads.push((await api("GET", "/api/posts", { headers: { "X-Forwarded-For": "203.0.113.7" } })).status);
    }
    expect(reads.slice(0, 50)).toEqual(Array(50).fill(200));
    expect(reads).toContain(429);
    // 20 posts being written at once, their texts still on the way (nginx counts a request once its
    // headers are in): the next request from that client is 429
    const held = [];
    for (let i = 0; i < 20; i++) {
        const socket = net.createConnection(8080, "localhost");
        socket.on("error", () => {});
        socket.write("POST /api/posts HTTP/1.1\r\nHost: localhost\r\nX-Forwarded-For: 203.0.113.8\r\n"
            + "Content-Type: application/json\r\nContent-Length: 100\r\n\r\n{");
        held.push(socket);
    }
    await sleep(500);
    const busy = (await api("GET", "/api/posts", { headers: { "X-Forwarded-For": "203.0.113.8" } })).status;
    held.forEach((socket) => socket.destroy());
    await sleep(500);
    const free = (await api("GET", "/api/posts", { headers: { "X-Forwarded-For": "203.0.113.8" } })).status;
    expect([busy, free]).toEqual([429, 200]);
    // 25 sign-ins at once from 25 addresses (each within its own limit) go through 5 a second together
    const started = Date.now();
    const signed = await Promise.all(Array.from({ length: 25 }, (_, i) =>
        api("POST", "/api/token", { body: { name: owner, password: PASSWORD }, headers: { "X-Forwarded-For": `198.51.100.${i + 1}` } }).then((r) => r.status)));
    const took = Date.now() - started;
    expect(signed).toEqual(Array(25).fill(200));
    expect(took).toBeGreaterThanOrEqual(3_500);
    expect((await api("GET", "/api/posts", { headers: { "X-Forwarded-For": "203.0.113.9" } })).status).toBe(200);
    await sleep(3_000);
});

proves(["operations/logs"], "a request is a log line with its X-Request-Id", async () => {
    const id = (await api("GET", "/api/posts")).headers["x-request-id"];
    const lines = compose("logs", "--no-log-prefix", "api").split("\n");
    expect(lines.some((l) => l.includes(`"request_id":"${id}"`) && l.includes('"message":"request"')), id).toBe(true);
});

proves(["operations/restart"], "after the api restarts, the posts are there and a token still signs in", async () => {
    compose("restart", "api");
    await ready();
    expect((await api("GET", `/api/posts/${ownerPost}`)).body.text).toBe("a post whose page these tests open");
    expect((await api("GET", "/api/me", { token: ownerToken })).status).toBe(200);
});

proves(["operations/reconnect"], "after the database restarts, every request is answered as before", async () => {
    compose("restart", "db");
    for (let i = 0; i < 60; i++) {
        if (spawnSync("docker", ["compose", "exec", "-T", "db", "pg_isready", "-h", "127.0.0.1", "-d", "kvitter"], { cwd: ROOT }).status === 0) {
            break;
        }
        await sleep(1_000);
    }
    // 100 in a row, more than the api's 16 workers
    const statuses = [];
    for (let i = 0; i < 100; i++) {
        statuses.push((await api("GET", `/api/posts/${ownerPost}`)).status);
    }
    expect(statuses).toEqual(Array(100).fill(200));
});

// The requirements' states, from voke build test's results when they are of this program (else vo refuses
// them, T0017), or by running every vo test.
function specStatus() {
    const status = (...more) => {
        const out = spawnSync(process.env.VO || "vo", ["spec", "status", "--json", ...more, "src/main.vo"], { cwd: ROOT, encoding: "utf8" });
        const rows = out.stdout.split("\n").filter(Boolean).map((l) => JSON.parse(l));
        return { rows: rows.filter((r) => r.kind === "requirement"), stderr: out.stderr };
    };
    const recorded = path.join(ROOT, "build", "vo-tests.jsonl");
    const fromResults = fs.existsSync(recorded) ? status("--results", recorded) : { rows: [] };
    return fromResults.rows.length ? fromResults : status("--timeout", "60");
}

test("every requirement of src/vo.spec is proven by a vo test or a test here", () => {
    test.setTimeout(600_000); // without voke build test's results, it runs every vo test
    const out = specStatus();
    const requirements = out.rows;
    expect(requirements.length, (out.stderr || "").slice(-500)).toBeGreaterThan(0);
    const parents = new Set(requirements.map((r) => r.parent));
    const nowhere = requirements.filter((r) => !parents.has(r.id) && r.state !== "proven" && !proven.has(r.id)).map((r) => r.id);
    expect(nowhere, "tested nowhere").toEqual([]);
});
