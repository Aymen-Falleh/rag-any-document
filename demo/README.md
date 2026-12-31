# Demo video

`docs-with-proof/docs-with-proof.mp4` is recorded from the running app with real model answers.
Waiting time (indexing, model latency) is shortened, and the speed-up is shown on screen; a 2-second upload pause is cut.

The book is the 1859 first edition of *On the Origin of Species* (public domain),
[scanned by the Internet Archive](https://archive.org/details/onoriginofspec00darw).

## Rebuild

Needs the app on `localhost:3000`, ffmpeg, and the `ndemo` screen recorder in `~/tools/ndemo` (not included here).

```bash
cd demo/docs-with-proof
export NDEMO_ROUTES=$PWD/session.mjs DEMO_BOOK="/path/to/On the Origin of Species (1859).pdf"

# 1. record: the hook signs in a local demo account and answers the file picker
ndemo render $PWD/upload/upload.yaml | tee upload/render.log   # new account, empty session
ndemo render $PWD/ask/ask.yaml | tee ask/render.log            # same account, book ready
ndemo render $PWD/french/french.yaml | tee french/render.log

# 2. edit: captions and shot lengths are in compose.mjs, camera moves in cam.json
node compose.mjs .work --still 12,30   # check single frames
node compose.mjs .work --recut         # full render
```

`DEMO_USER` and `DEMO_PASSWORD` choose the local account.
