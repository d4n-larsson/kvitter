// What the browser tests (accept/browser.spec.js) and the stack's checks (accept/stack.spec.js) share.
const { spawnSync } = require("node:child_process");
const crypto = require("node:crypto");
const path = require("node:path");
const zlib = require("node:zlib");

const URL = "http://localhost:8080";
const MAILPIT = "http://localhost:8025/api/v1";
const ROOT = path.join(__dirname, "..");
// The users the tests make have fresh names, so they need no voke build reset.
const SUFFIX = crypto.randomBytes(3).toString("hex");
const PASSWORD = "browser-test-password";

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

// A PNG of one colour.
function png(width, height) {
    const chunk = (kind, data) => {
        const size = Buffer.alloc(4);
        size.writeUInt32BE(data.length);
        const crc = Buffer.alloc(4);
        crc.writeUInt32BE(zlib.crc32(Buffer.concat([Buffer.from(kind), data])));
        return Buffer.concat([size, Buffer.from(kind), data, crc]);
    };
    const row = Buffer.concat([Buffer.from([0]), Buffer.from("\x20\x80\xc0".repeat(width), "latin1")]);
    const raw = Buffer.concat(Array.from({ length: height }, () => row));
    const ihdr = Buffer.alloc(13);
    ihdr.writeUInt32BE(width, 0);
    ihdr.writeUInt32BE(height, 4);
    ihdr.set([8, 2, 0, 0, 0], 8);
    return Buffer.concat([
        Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
        chunk("IHDR", ihdr),
        chunk("IDAT", zlib.deflateSync(raw)),
        chunk("IEND", Buffer.alloc(0)),
    ]);
}

// The api's command for the operator in compose's migrate service, as on the host (docker compose run
// --rm migrate WORDS, src/operator.vo): { status, output: what it printed, trimmed }.
function operator(...words) {
    const done = spawnSync("docker", ["compose", "run", "--rm", "-T", "migrate", ...words], { cwd: ROOT, encoding: "utf8" });
    return { status: done.status, output: (done.stdout + done.stderr.split("\n").filter((l) => l.startsWith("error:")).join("\n")).trim() };
}

// The token of a new invite of the operator's (kvitter is invite-only).
function operatorInvite() {
    const made = operator("invite");
    if (made.status !== 0) {
        throw new Error(`kvitter invite: exit ${made.status}: ${made.output}`);
    }
    return made.output.split("#").pop();
}

// The 6-digit code of an authenticator app for secret (base32) now (RFC 6238).
function totp(secret) {
    const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    let bits = "";
    for (const c of secret.replace(/ /g, "").toUpperCase()) {
        bits += alphabet.indexOf(c).toString(2).padStart(5, "0");
    }
    const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)));
    const step = Buffer.alloc(8);
    step.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
    const digest = crypto.createHmac("sha1", key).update(step).digest();
    const o = digest[19] & 15;
    return String((digest.readUInt32BE(o) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

module.exports = { URL, MAILPIT, ROOT, SUFFIX, PASSWORD, sleep, png, operator, operatorInvite, totp };
