# Current browser fixture

`notebook-silence.m4a` is 0.25 seconds of locally generated silence encoded as mono AAC in an MP4 container. It verifies actual local M4A metadata/playback without external audio, API calls or large sample files.

Generation command (not required to run the tests):

```bash
ffmpeg -f lavfi -i anullsrc=r=24000:cl=mono -t 0.25 -c:a aac -b:a 32k notebook-silence.m4a
```
