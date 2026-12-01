# The api, built from src/ by the vo that src/vo.packages names (checked against its release's
# SHA256SUMS), so any host with Docker builds the same: one static executable, and the authorities
# that https certificates are checked against (for link previews), taken from Alpine's bundle.
# Each download is tried up to 5 times: GitHub's release files fail now and then (618 jwt:expired).
FROM alpine:3.24 AS build
WORKDIR /src
COPY src/vo.packages .
RUN set -eu; v=$(awk '$1 == "vo" { print $2 }' vo.packages); a=vo-linux-$(uname -m); \
    cd /tmp; \
    for f in "$a" SHA256SUMS; do \
        for i in 1 2 3 4 5; do \
            wget -q -O "$f" "https://github.com/d4n-larsson/volang/releases/download/v$v/$f" && break; \
            [ "$i" -lt 5 ] || exit 1; sleep 3; \
        done; \
    done; \
    grep " $a\$" SHA256SUMS | sha256sum -c -s; \
    install "$a" /usr/local/bin/vo
COPY src/ .
RUN vo build main.vo -o /kvitter

FROM scratch
COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=build /kvitter /kvitter
ENTRYPOINT ["/kvitter"]
