# Google Cloud Text-to-Speech authentication

Production narration uses **Algenib**, US English, voice identifier
`en-US-Chirp3-HD-Algenib`, on **Chirp 3: HD**, selected November 2, 2026.
Daily jobs, `briefing run`, `briefing build` and `briefing listen` use this adapter.
Change `voice` in `config/audio.json` to persist another Chirp 3: HD voice, or use
`briefing listen --voice Kore --no-play` for a one-command override. A full voice
identifier is also accepted. There is no automatic provider/model fallback.

Authentication completed November 2, 2026. The saved ADC file has its quota
project configured and owner-only permissions. A live US English voice-list
request confirmed Algenib; no audio synthesis was performed.

Use [Application Default Credentials (ADC)](https://docs.cloud.google.com/text-to-speech/docs/authentication)
for this local machine. The browser login creates refreshable user credentials
in `~/.config/gcloud/application_default_credentials.json`, outside this repository.
The same Linux user running the existing systemd timers can discover them without
an interactive login for every request. Credentials may eventually need renewed
consent or reauthentication according to Google/account policy.

## Sign in

The official Linux CLI is installed locally at `data/tools/google-cloud-sdk/`,
which is ignored by Git. From the project directory, run:

```bash
data/tools/google-cloud-sdk/bin/gcloud auth application-default login
data/tools/google-cloud-sdk/bin/gcloud auth application-default set-quota-project YOUR_PROJECT_ID
.venv/bin/python -m pip install -r requirements-google-tts.txt
.venv/bin/python scripts/check_google_tts_auth.py
```

Use the Google account with access to the project where Text-to-Speech is enabled.
The quota project is the **project ID**, not its display name or numeric ID. It
selects the project charged for API usage; this does not change an account's IAM
permissions. The project needs billing enabled, the Text-to-Speech API enabled,
and your account needs `serviceusage.services.use` (included in Service Usage
Consumer) on it. Only change IAM if a real permission failure requires it.

The check lists US English voices and verifies Algenib. It does not synthesize
audio or print access/refresh tokens. A Google API key or downloaded service-account
key is unnecessary for this flow. Leave `GOOGLE_APPLICATION_CREDENTIALS` unset
to use the normal ADC file. Keep the credential file private and outside Git;
do not paste credentials, authorization codes or access tokens into chat.

Google synthesis and Luna requests share the local $12 monthly ledger. Each Google
chunk reserves/settles its full list price ($30/million characters), including
spaces and punctuation, without assuming remaining monthly free allowance.
On November 3, the user verified the one-million-character monthly Chirp 3: HD
allowance. `config/google-tts-accounting.json` records that verification. CLI usage
and the browser show a separate invoice estimate applying it to recorded project
usage. Requests are deduplicated by reservation ID; charges from failed audio
validation still consume characters. Other usage sharing the Google allowance is
not visible here. The $12 spending guard retains conservative list-price accounting.
Google's invoice can therefore be lower than the local ledger. Known client
rejections settle zero and stop; ambiguous failures retain their reservation and
block redelivery. Completed chunks are cached by source/profile, preserving earlier
Ash recordings and existing user-edited narration.

## Algenib audition

On November 2, `scripts/trial_google_tts.py` generated a 38.56-second Algenib
sample using the same 564-character passage as the Ash audition, preserving its
punctuation and sign-off. The [comparison player](../audio/voice-trials/2026-11-02-google-algenib/8c415aa6a7211897/index.html)
and [Algenib MP3](../audio/voice-trials/2026-11-02-google-algenib/8c415aa6a7211897/sample.mp3)
are private, local-only artifacts. WAV/MP3, passage, hashes and manifest are retained.
The automatic duration/silence checks passed; pronunciation and wording require
listening review because this API does not return a transcript.

```bash
.venv/bin/python scripts/trial_google_tts.py
```

Repeating this command verifies/reuses the cached MP3. A new request reserves the
full $30/million-character list price in the shared ledger before synthesis;
this sample records a conservative $0.01692 estimate without assuming remaining
Google free allowance. Its actual invoice charge may be zero. Failed/ambiguous
attempts retain reservations and are not automatically resent. This standalone
trial does not change the production voice or generate a full edition.
