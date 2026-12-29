#!/usr/bin/env python3
"""fetch_verified.py URL DEST SHA256 [ERRFILE]: download with retries and check the SHA-256.

DEST is written only when the checksum matches.  Exit status: 0 verified, 3 download failed
(the reason is also written to ERRFILE), 4 checksum mismatch.
"""
import hashlib
import http.client
import sys
import time
import urllib.request


def main(url, dest, want, errfile=None):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                data = response.read()
            break
        except (OSError, ValueError, http.client.HTTPException) as error:
            print("download attempt %d of %s failed: %s" % (attempt + 1, url, error))
            if errfile:
                with open(errfile, "w") as f:
                    f.write(str(error))
            if attempt < 2:
                time.sleep(5)
    else:
        return 3
    got = hashlib.sha256(data).hexdigest()
    if got != want:
        print("SHA-256 mismatch for %s: got %s, want %s" % (url, got, want))
        return 4
    with open(dest, "wb") as f:
        f.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
