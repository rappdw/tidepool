#!/bin/bash
# A test installer: records how it was run, prints a line to each stream and
# exits with $FAKE_INSTALLER_EXIT. Not a test module.
{
  echo "argc=$#"
  echo "arg0=$0"
  echo "TIDEPOOL_REF=${TIDEPOOL_REF-}"
  echo "TIDEPOOL_PYTHON=${TIDEPOOL_PYTHON-}"
  echo "TIDEPOOL_INSTALL_DIR=${TIDEPOOL_INSTALL_DIR-}"
  if [ -n "${TIDEPOOL_LOCAL_INSTALL+set}" ]; then echo "TIDEPOOL_LOCAL_INSTALL=set"; else echo "TIDEPOOL_LOCAL_INSTALL=unset"; fi
  echo "EXTRA=${UPGRADE_TEST_EXTRA-}"
  if read -r _l; then echo "stdin=data"; else echo "stdin=empty"; fi
} >> "$FAKE_INSTALLER_LOG"
echo "fake-installer: out"
echo "fake-installer: err" >&2
exit "${FAKE_INSTALLER_EXIT:-0}"
