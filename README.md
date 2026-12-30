# Voice-to-3D Story Video (cloud-ready starter)

Upload **one voice-over audio file** (`.mp3`, `.wav`, `.m4a`, `.aac`) and the service:
1. transcribes the narration with Whisper,
2. splits it into timed story beats,
3. renders stylized 3D cartoon scenes and simple character animations in Blender,
4. combines the rendered scenes, narration, and subtitles into an MP4.

The sample reference video (`2316.mp4`) is a vertical, colorful 3D cartoon story. This starter uses a similar broad direction: vertical 9:16 framing, bright toy-like characters, simple story locations, expressive gestures, and Hindi subtitles. It does **not** copy the exact characters or scenes.

## Important reality check
A ZIP cannot make a cloud service run merely by being uploaded to arbitrary cloud storage. Deploy this project to a service that can run Docker containers and has enough CPU/RAM (GPU recommended). The first deployment needs setup once. After that, the intended workflow is just uploading the voice-over.

The starter uses local Whisper transcription and procedural Blender scenes. It creates a coherent stylized 3D visual sequence, but it is not a full generative film studio: the scene planner uses simple text cues and a small set of reusable environments/actions. For richer story-specific scenes, connect an LLM scene-planner and a 3D asset library later.

## Deploy
### Docker (recommended)
1. Build: `docker build -t voice-to-3d .`
2. Run: `docker run --rm -p 8000:8000 -v voice_jobs:/app/jobs voice-to-3d`
3. Open `http://localhost:8000`.
4. Upload one voice-over file and wait for the MP4.

For a cloud host, deploy the Dockerfile as a web service with persistent `/app/jobs` storage and allow long-running jobs. Set `WHISPER_MODEL=small` (default) or `base` for faster CPU processing. `medium` may improve Hindi transcription but needs more resources.

## Output
- `final_video.mp4` — vertical 1080x1920 MP4 with voice-over and Hindi subtitles.
- `transcript.json` — transcript and scene timing.
- `scene_plan.json` — automatically selected scene beats.

## Limits
- No extra prompt is required for each video.
- One-time cloud deployment is required.
- Whisper model weights are downloaded on first run.
- Rendering time depends on narration length and cloud CPU/GPU.
- The app currently supports Hindi and multilingual speech through Whisper.
