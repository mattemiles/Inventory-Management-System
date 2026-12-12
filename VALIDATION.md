# CMT Asset Manager 1.1.6 validation

The event-order regression test reproduced 1.1.5's blank recovery dialog and
passes after the fix. It also checks that a genuinely closed dialog clears
its secret and a subsequent ordinary dialog retains its own content.

61 Python source tests, JavaScript syntax, and adversarial UI string-rendering
checks pass. Native Windows generation/replacement is now part of the desktop
build smoke checks and must run on the publisher's PC. The updated build
retains the security changes documented in SECURITY_REVIEW.md.
