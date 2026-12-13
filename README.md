# PineProof

PineProof turns a return, damaged-item, or missing-parts case into a reviewable
evidence package. It runs on PineaCam and uses the camera, touchscreen, and
MiniCPM-V to guide a seller through four evidence angles, then creates:

- Four timestamped JPEG evidence photos.
- Visible order-ID and SKU text from the shipping label.
- A visual evidence assessment.
- A JSON report and a human-readable Markdown report.
- A platform-ready English reason and claim draft.
- SHA-256 hashes and a human-review warning.

PineProof is intentionally an assistant. It does not decide who is at fault,
does not infer buyer intent, and does not submit a dispute automatically.

## Why PineaCam

A normal web form cannot verify framing while the seller is holding a product.
PineProof uses the physical camera and touchscreen to produce a repeatable
evidence sequence. MiniCPM-V handles visual understanding, while the original
photos stay on the device for manual review.

## Hardware and models

- PineaCam / Sipeed MaixCAM2, Ubuntu 22.04 and MaixPy 4.12.6.
- `MiniCPM-V-4.7-1B` through the MAP OpenAI-compatible chat completions API.
- No additional hardware is required.

The model is configurable in `config.example.json`. Use a MAP personal API key
for this standalone application; the key obtained by scanning the QR code is
reserved for the preinstalled apps and CPM Harness.

## Demo flow

1. Show a package and product with a visible defect, mismatch, or missing part.
2. Select the issue on the PineaCam touchscreen.
3. Capture the shipping label, product overview, issue close-up, and accessories.
4. PineProof closes the camera, analyzes the four photos, and displays an evidence score.
5. Open `/root/pineproof/cases/<case-id>/report.md` to show the evidence pack.

The on-screen flow still creates the local evidence package if the model API is
offline. The report will explicitly mark visual analysis as requiring human review.

## Configure

Copy `app/config.example.json` to `/root/pineproof_config.json` on the board and
replace the case defaults for the demo. Set `api.api_key` locally on the board;
never commit it to the repository.

The app also accepts the environment variable `MAP_API_KEY`. An API key stored in
the config file takes precedence.

## Install on the board

From this directory:

```bash
scp -r app root@<board-IP>:/maixapp/apps/pineproof
ssh root@<board-IP> "python3 /maixapp/apps/gen_app_info.py"
```

Create the user config on the board, edit the key and demo order fields, then
launch **PineProof** from the PineaCam home screen:

```bash
scp app/config.example.json root@<board-IP>:/root/pineproof_config.json
ssh root@<board-IP>
```

Do not place a real key in this repository or in chat.

Retrieve generated cases after a demo:

```bash
scp -r root@<board-IP>:/root/pineproof/cases ./cases
```

## Local verification

The core report pipeline does not require MaixPy:

```bash
python tests/run_all.py
```

The board-specific UI and API adapter require a real PineaCam or a compatible
MaixPy environment.

## Board conventions followed

- The camera is kept open only during the four-shot capture sequence and is
  closed before the model request.
- `/maixapp/modelbest/run/busy` contains the process ID while camera and model
  work is active, and is removed after the case.
- OTA-owned files under `/maixapp/modelbest/` are not modified.
- Every AI finding is marked for human review.

## Current scope

This MVP uses config-file defaults for the rest of the order context and extracts
only legible label text from the photos. The next useful additions are a
WebDAV/email export action, platform-specific dispute templates, and an optional
second-pass photo retake assistant.

