#!/bin/sh
# Writes the S3 identity file from the environment and starts SeaweedFS with the S3 gateway.
set -eu
: "${S3_ACCESS_KEY:?}" "${S3_SECRET_KEY:?}"
cat > /tmp/s3.json <<JSON
{"identities": [{"name": "abt", "credentials": [{"accessKey": "$S3_ACCESS_KEY", "secretKey": "$S3_SECRET_KEY"}], "actions": ["Admin", "Read", "Write", "List", "Tagging"]}]}
JSON
exec weed server -dir=/data -ip=s3 -ip.bind=0.0.0.0 -master.volumeSizeLimitMB=1024 -volume.max=0 -s3 -s3.port=8333 -s3.config=/tmp/s3.json
