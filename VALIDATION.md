# Validation for RatioSync 1.0.0

- 29 automated tests passed on Windows with Python 3.13.
- Device model resolution, missing optional fields and private-identifier exports tested.
- Duplicate camera filenames, worker limits, resume filtering and cancellation cleanup tested.
- Config migration, atomic persistence, installer preservation and updater repository restrictions tested.
- Apple HTTPS allowlist, publisher verification and transient-download retries tested.
- Native Windows signature provider checked with a valid Microsoft-signed file; the
  Apple-only verifier correctly rejected that non-Apple publisher.
- PowerShell build and USB repair scripts parsed successfully.
- Packaged offline self-test passed for GUI, sync, AFC, device details, updater and USB setup modules.
- Native GUI initialized; the empty dashboard and device panel were visually reviewed.

A full official Apple installer download was interrupted by network timeouts.
Interactive Apple installation, physical iPhone transfer, reported model/serial
on hardware, read-aloud playback and a real newer-release replacement have not
been validated end to end. Unit fixtures are synthetic and are not device data.
The Windows executables are not publisher-signed in this first release.
