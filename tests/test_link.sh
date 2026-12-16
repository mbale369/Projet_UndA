#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
: "${UGS_ROOT:?Set UGS_ROOT to the UGS Linux x64 directory}"
out=$(mktemp -d)
trap 'rm -f "$out"/LinkTest*.class; rmdir "$out"' EXIT
javac --release 17 -cp unda/unda-link.jar -d "$out" tests/LinkTest.java
cp_ugs=$(find "$UGS_ROOT"/ugsplatform/modules/ext -name '*.jar' | paste -sd:)
"$UGS_ROOT"/jdk/*/bin/java -ea -cp "$out:unda/unda-link.jar:$cp_ugs" LinkTest
