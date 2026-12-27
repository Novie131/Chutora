#!/bin/bash
set -eu
cp -R "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/project/." .
