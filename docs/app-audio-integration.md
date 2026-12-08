# App audio integration

## APP-05 upload

Configure the App API with `APP_AUDIO_ORIGIN` and set `APP_AUDIO_API_KEY` to
the internal Audio Service key. `APP_AUDIO_TIMEOUT_MS` defaults to 120000
and accepts integers from 1 to 600000. Keep the key in the App server
environment.

The App checks the session and meeting owner before parsing an upload.
It counts multipart bytes and stages the file in a private temporary
directory. The Audio Service still inspects the container, codec and
duration. The App removes the staging directory before finishing the request.

The `MeetingAudio` row reserves the meeting before the App calls Audio.
Its primary key prevents a second concurrent upload. A successful upload
fills in the unique upstream ID and expiration. When App persistence
fails after Audio returns a valid ID, the App checks for a committed row
before attempting to delete the upstream asset.

A crash or lost response can leave a reservation with no upstream ID.
An ambiguous upload is never replayed automatically. An operator must
check the internal Audio inventory before clearing an unresolved
reservation. Unattached upstream media is subject to its original
retention. A failed compensation also retains the reservation.

Apply the App migrations and use the isolated test database setup in
the [repository README](../README.md#run-app-api-http-integration-tests).
The `test:http` command discovers the upload test in the existing CI job.

## APP-06 processing

The `ProcessingJob` table stores the App job ID, Audio job ID, attempt
count, and pending dispatch condition. Start creates one row per meeting.
Repeated starts return that row. Polling reconciles it with Audio, including
after a restart or a lost POST response. An atomic version check wins
each App retry transition and prevents older poll snapshots from
overwriting newer persisted state.

Deploy the Audio version that advertises `process_preconditions` before
enabling App processing. The App sends `X-Audio-Process-If: new` for the
initial job and the observed failed attempt number for a retry. Audio
checks that condition under the same asset lock used to enqueue work.
Existing Audio clients can omit the header and keep their original behavior.

Queued, running and failed Audio jobs map to the equivalent App status.
Audio progress is scaled to 0–59. Provider unavailability and local
processing timeout permit retry while Audio has fewer than three attempts.
Other worker failures are permanent in the App. Audio completion is
persisted with the upstream ID, and App polling returns
`running/transcription` at 59. APP-07 must persist a valid transcript
revision before transitioning to extraction. APP-08 must persist valid
minutes for that revision before returning completion at 100.

After an upstream transport error, poll the existing App job to reconcile.
No long database transaction spans an upstream request.

## APP-09 playback

The media route verifies session, meeting owner, attachment and expiration
before opening the original source. It forwards valid single ranges and
uses the upstream asset size for range errors. It streams the response
with backpressure and a private no-store cache policy. Closing the client
connection cancels the upstream body. A failure after response headers
terminates the stream. The upstream request deadline also bounds the time
allowed for a single media response.
