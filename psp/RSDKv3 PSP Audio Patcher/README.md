# RSDKv3 PSP Audio Patcher

`rsdk_audio_patch.py` — makes the music in `Data.rsdk` easier for the PSP to handle.

## Setup

You need Python 3 and `ffmpeg` with Vorbis support.

## Commands

**List the music:**

```bash
python rsdk_audio_patch.py list Data.rsdk
```

**Patch the audio:**

```bash
python rsdk_audio_patch.py patch Data.rsdk -o Data.psp.rsdk
```

**Keep stereo:**

```bash
python rsdk_audio_patch.py patch Data.rsdk -o out.rsdk --stereo
```

**Lower the sample rate / quality:**

```bash
python rsdk_audio_patch.py patch Data.rsdk -o out.rsdk --rate 16000 --quality 0
```

**Remove a region's soundtrack:**

```bash
python rsdk_audio_patch.py patch Data.rsdk -o out.rsdk --drop-region JP
```

**Extract the music:**

```bash
python rsdk_audio_patch.py extract Data.rsdk dump/ --music-only
```

**Replace a track:**

```bash
python rsdk_audio_patch.py replace Data.rsdk -o out.rsdk --file Data/Music/US/R1A.ogg=dump/Data/Music/US/R1A.ogg
```

That's it. Run the command you need, then rename the patched `Data.psp.rsdk` back to `Data.rsdk` when putting it on the Memory Stick.