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
