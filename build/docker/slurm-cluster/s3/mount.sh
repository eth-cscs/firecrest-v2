#!/bin/bash

source .env

mkdir -p bucket

s3fs fireuser ~/bucket \
  -o url=http://rustfs:9000 \
  -o use_path_request_style \
  -o no_check_certificate \
  -o use_cache=/tmp \
  -o ensure_diskfree=0 \
  -o uid=$(id -u) \
  -o gid=$(id -g)
