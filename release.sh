#!/bin/sh
# Production's release of a tag, vX.Y.Z: run on the server by the deploy job of
# .github/workflows/ci.yml over ssh, as the forced command of its key (README, "Deploying from
# GitHub"), with the tag as the only thing the job may choose. It fetches the tag, checks it out and
# runs deploy.sh with BEFORE the commit it started from. Anything but vX.Y.Z is refused.
set -eu
cd "$(dirname "$0")"
tag=${1:-}
refuse() {
    echo "usage: release.sh vX.Y.Z" >&2
    exit 2
}
case $tag in
    '' | *[!v0-9.]*) refuse ;; # only v, digits and dots: no space, newline or option
esac
printf '%s\n' "$tag" | grep -Eqx 'v[0-9]+\.[0-9]+\.[0-9]+' || refuse
before=$(git rev-parse HEAD)
git fetch -q origin "refs/tags/$tag:refs/tags/$tag"
git checkout -q --detach "refs/tags/$tag"
BEFORE=$before exec sh deploy.sh
