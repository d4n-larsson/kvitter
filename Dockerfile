# The api: one static executable, and the authorities that https certificates are checked against
# (for link previews), taken from Alpine's bundle.
FROM alpine:3.20 AS certificates

FROM scratch
COPY --from=certificates /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY build/kvitter /kvitter
ENTRYPOINT ["/kvitter"]
